// SPDX-License-Identifier: Apache-2.0
//! Windows screen capture for the native module.
//!
//! `capture` is the original one-shot command: BitBlt + cursor + StretchBlt +
//! GDI+ JPEG written to a file. `capture-loop` keeps the same GDI/GDI+
//! objects alive for the lifetime of the process and streams frames as
//! `u32 little-endian length` followed by the JPEG bytes on stdout. It reads
//! plain-text control lines on stdin so the bridge can change the capture
//! region, output size, quality or cadence without starting a new process:
//!
//!     x y src_w src_h out_w out_h quality fps   (full update)
//!     fps N                                      (cadence only)
//!     quit                                       (exit; EOF also exits)
//!
//! `capture-loop --bench N` runs N unpaced frames, discards them and prints a
//! single statistics line to stderr (used to measure the capture budget).

#[cfg(not(windows))]
pub fn capture_file(_args: Vec<String>) -> Result<(), Box<dyn std::error::Error>> {
    Err("screen capture requires Windows".into())
}

#[cfg(not(windows))]
pub fn capture_loop(_args: Vec<String>) -> Result<(), Box<dyn std::error::Error>> {
    Err("screen capture requires Windows".into())
}

#[cfg(windows)]
pub use imp::{capture_file, capture_loop};

#[cfg(windows)]
mod imp {
    use std::error::Error;
    use std::ffi::{c_int, c_void, OsStr};
    use std::io::{BufRead, Write};
    use std::os::windows::ffi::OsStrExt;
    use std::path::PathBuf;
    use std::ptr;
    use std::sync::mpsc::{self, RecvTimeoutError, Sender, TryRecvError};
    use std::thread;
    use std::time::{Duration, Instant};

    use crate::duplication::DesktopDuplication;

    type Handle = *mut c_void;

    const SRCCOPY: u32 = 0x00CC_0020;
    const CAPTUREBLT: u32 = 0x4000_0000;
    const MAX_DIMENSION: i64 = 16_384;
    const MAX_FPS: u32 = 240;
    const MAX_FRAME_BYTES: usize = 16 * 1024 * 1024;

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Guid {
        data1: u32,
        data2: u16,
        data3: u16,
        data4: [u8; 8],
    }

    const JPEG_ENCODER: Guid = Guid {
        data1: 0x557CF401,
        data2: 0x1A04,
        data3: 0x11D3,
        data4: [0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E],
    };

    const QUALITY_PARAMETER: Guid = Guid {
        data1: 0x1D5BE4B5,
        data2: 0xFA4A,
        data3: 0x452D,
        data4: [0x9C, 0xDD, 0x5D, 0xB3, 0x51, 0x05, 0xE7, 0xEB],
    };

    #[repr(C)]
    struct StartupInput {
        version: u32,
        debug: Handle,
        suppress_thread: c_int,
        suppress_codecs: c_int,
    }

    #[repr(C)]
    struct EncoderParameter {
        guid: Guid,
        values: u32,
        kind: u32,
        value: *const c_void,
    }

    #[repr(C)]
    struct EncoderParameters {
        count: u32,
        parameter: [EncoderParameter; 1],
    }

    #[repr(C)]
    struct Point {
        x: c_int,
        y: c_int,
    }

    // CURSORINFO: cbSize, flags, hCursor, ptScreenPos (user32).
    #[repr(C)]
    struct CursorInfo {
        size: u32,
        flags: u32,
        cursor: Handle,
        position: Point,
    }

    #[repr(C)]
    struct BitmapInfoHeader {
        size: u32,
        width: i32,
        height: i32,
        planes: u16,
        bit_count: u16,
        compression: u32,
        size_image: u32,
        x_pels_per_meter: i32,
        y_pels_per_meter: i32,
        clr_used: u32,
        clr_important: u32,
    }

    #[repr(C)]
    struct BitmapInfo {
        header: BitmapInfoHeader,
        colors: [u32; 3],
    }

    #[link(name = "user32")]
    extern "system" {
        fn GetDC(window: Handle) -> Handle;
        fn ReleaseDC(window: Handle, dc: Handle) -> c_int;
        fn GetCursorInfo(info: *mut CursorInfo) -> c_int;
        fn GetSystemMetrics(index: c_int) -> c_int;
        fn DrawIconEx(
            dc: Handle,
            x: c_int,
            y: c_int,
            icon: Handle,
            width: c_int,
            height: c_int,
            step: u32,
            flicker: Handle,
            flags: u32,
        ) -> c_int;
    }

    #[link(name = "gdi32")]
    extern "system" {
        fn CreateCompatibleDC(dc: Handle) -> Handle;
        fn CreateCompatibleBitmap(dc: Handle, width: c_int, height: c_int) -> Handle;
        fn CreateDIBSection(
            dc: Handle,
            info: *const BitmapInfo,
            usage: u32,
            bits: *mut *mut c_void,
            section: Handle,
            offset: u32,
        ) -> Handle;
        fn SelectObject(dc: Handle, object: Handle) -> Handle;
        fn BitBlt(
            dest: Handle,
            x: c_int,
            y: c_int,
            width: c_int,
            height: c_int,
            src: Handle,
            x_src: c_int,
            y_src: c_int,
            operation: u32,
        ) -> c_int;
        fn StretchBlt(
            dest: Handle,
            x: c_int,
            y: c_int,
            width: c_int,
            height: c_int,
            src: Handle,
            x_src: c_int,
            y_src: c_int,
            src_width: c_int,
            src_height: c_int,
            operation: u32,
        ) -> c_int;
        fn DeleteDC(dc: Handle) -> c_int;
        fn DeleteObject(object: Handle) -> c_int;
    }

    #[link(name = "gdiplus")]
    extern "system" {
        fn GdiplusStartup(token: *mut usize, input: *const StartupInput, output: Handle) -> c_int;
        fn GdiplusShutdown(token: usize);
        fn GdipCreateBitmapFromHBITMAP(
            bitmap: Handle,
            palette: Handle,
            output: *mut Handle,
        ) -> c_int;
        fn GdipDisposeImage(image: Handle) -> c_int;
        fn GdipSaveImageToFile(
            image: Handle,
            filename: *const u16,
            encoder: *const Guid,
            parameters: *const EncoderParameters,
        ) -> c_int;
        fn GdipSaveImageToStream(
            image: Handle,
            stream: *mut c_void,
            encoder: *const Guid,
            parameters: *const EncoderParameters,
        ) -> c_int;
    }

    #[link(name = "ole32")]
    extern "system" {
        fn CreateStreamOnHGlobal(hglobal: Handle, delete_on_release: i32, stream: *mut *mut c_void)
            -> i32;
        fn GetHGlobalFromStream(stream: *mut c_void, hglobal: *mut Handle) -> i32;
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn GlobalLock(hglobal: Handle) -> *mut c_void;
        fn GlobalUnlock(hglobal: Handle) -> i32;
        fn GlobalSize(hglobal: Handle) -> usize;
    }

    // 1 ms scheduler granularity: the encode-start pacing waits ~5 ms per
    // frame at 60 fps, and the default 15.6 ms tick would stretch that.
    #[link(name = "winmm")]
    extern "system" {
        fn timeBeginPeriod(period: u32) -> u32;
        fn timeEndPeriod(period: u32) -> u32;
    }

    struct TimerResolution;

    impl TimerResolution {
        fn new() -> TimerResolution {
            unsafe {
                timeBeginPeriod(1);
            }
            TimerResolution
        }
    }

    impl Drop for TimerResolution {
        fn drop(&mut self) {
            unsafe {
                timeEndPeriod(1);
            }
        }
    }

    // STATSTG (objidl.h) on 64-bit Windows: 80 bytes including alignment.
    #[repr(C)]
    struct StatStg {
        name: *mut u16,
        kind: u32,
        size: u64,
        mtime: u64,
        ctime: u64,
        atime: u64,
        mode: u32,
        locks_supported: u32,
        clsid: [u8; 16],
        state_bits: u32,
        reserved: u32,
    }

    #[derive(Clone, Copy)]
    struct Config {
        x: i32,
        y: i32,
        source_width: i32,
        source_height: i32,
        width: i32,
        height: i32,
        quality: u32,
        fps: u32,
    }

    impl Config {
        fn new(
            x: i64,
            y: i64,
            source_width: i64,
            source_height: i64,
            width: i64,
            height: i64,
            quality: i64,
            fps: i64,
        ) -> Result<Config, String> {
            let x = i32::try_from(x).map_err(|_| "x out of range".to_string())?;
            let y = i32::try_from(y).map_err(|_| "y out of range".to_string())?;
            for (name, value) in [
                ("source width", source_width),
                ("source height", source_height),
                ("width", width),
                ("height", height),
            ] {
                if !(1..=MAX_DIMENSION).contains(&value) {
                    return Err(format!("invalid {name} {value}"));
                }
            }
            Ok(Config {
                x,
                y,
                source_width: source_width as i32,
                source_height: source_height as i32,
                width: width as i32,
                height: height as i32,
                quality: quality.clamp(1, 100) as u32,
                fps: fps.clamp(1, MAX_FPS as i64) as u32,
            })
        }

        fn from_args(args: &[String]) -> Result<Config, String> {
            let value = |name: &str, default: i64| -> Result<i64, String> {
                match args.iter().position(|item| item == name) {
                    Some(index) => args
                        .get(index + 1)
                        .ok_or_else(|| format!("missing value for {name}"))?
                        .parse::<i64>()
                        .map_err(|_| format!("invalid value for {name}")),
                    None => Ok(default),
                }
            };
            Config::new(
                value("--x", 0)?,
                value("--y", 0)?,
                value("--src-width", 1920)?,
                value("--src-height", 1080)?,
                value("--width", 1280)?,
                value("--height", 720)?,
                value("--quality", 92)?,
                value("--fps", 60)?,
            )
        }

        fn same_scene(&self, other: &Config) -> bool {
            self.x == other.x
                && self.y == other.y
                && self.source_width == other.source_width
                && self.source_height == other.source_height
                && self.width == other.width
                && self.height == other.height
                && self.quality == other.quality
        }
    }

    enum Control {
        Update(Config),
        Fps(u32),
        Quit,
    }

    fn parse_control(line: &str) -> Option<Control> {
        let tokens: Vec<&str> = line.split_whitespace().collect();
        let first = *tokens.first()?;
        if first == "quit" {
            return Some(Control::Quit);
        }
        if first == "fps" {
            let fps = tokens.get(1)?.parse::<i64>().ok()?;
            if tokens.len() != 2 {
                return None;
            }
            return Some(Control::Fps(fps.clamp(1, MAX_FPS as i64) as u32));
        }
        if tokens.len() != 8 {
            return None;
        }
        let mut values = [0i64; 8];
        for (slot, token) in values.iter_mut().zip(tokens.iter()) {
            *slot = token.parse::<i64>().ok()?;
        }
        Config::new(
            values[0], values[1], values[2], values[3], values[4], values[5], values[6], values[7],
        )
        .ok()
        .map(Control::Update)
    }

    fn spawn_stdin_reader(tx: Sender<Control>) {
        thread::spawn(move || {
            let stdin = std::io::stdin();
            let mut line = String::new();
            loop {
                line.clear();
                match stdin.lock().read_line(&mut line) {
                    Ok(0) => break,
                    Ok(_) => match parse_control(&line) {
                        Some(control) => {
                            if tx.send(control).is_err() {
                                break;
                            }
                        }
                        None => eprintln!("capture-loop: ignoring invalid control line"),
                    },
                    Err(_) => break,
                }
            }
            let _ = tx.send(Control::Quit);
        });
    }

    type SeekFn = unsafe extern "system" fn(*mut c_void, i64, u32, *mut u64) -> i32;
    type ReleaseFn = unsafe extern "system" fn(*mut c_void) -> u32;
    type StatFn = unsafe extern "system" fn(*mut c_void, *mut StatStg, u32) -> i32;

    unsafe fn com_seek(stream: *mut c_void, offset: i64, origin: u32) -> Result<u64, String> {
        let vtable = *(stream as *const *const *const c_void);
        let seek: SeekFn = std::mem::transmute(*vtable.add(5));
        let mut position = 0u64;
        let status = seek(stream, offset, origin, &mut position);
        if status < 0 {
            return Err(format!("stream seek failed: 0x{:08X}", status as u32));
        }
        Ok(position)
    }

    unsafe fn com_release(stream: *mut c_void) {
        let vtable = *(stream as *const *const *const c_void);
        let release: ReleaseFn = std::mem::transmute(*vtable.add(2));
        release(stream);
    }

    /// The stream's current position is not a reliable length: GDI+ leaves it
    /// at an internal buffer boundary on some saves. STATSTG.cbSize carries the
    /// logical size of the data written since the last seek to zero.
    unsafe fn com_size(stream: *mut c_void) -> Result<u64, String> {
        let vtable = *(stream as *const *const *const c_void);
        let stat: StatFn = std::mem::transmute(*vtable.add(12));
        let mut info: StatStg = std::mem::zeroed();
        // STATFLAG_NONAME: do not make the implementation allocate pwcsName.
        let status = stat(stream, &mut info, 1);
        if status < 0 {
            return Err(format!("stream stat failed: 0x{:08X}", status as u32));
        }
        Ok(info.size)
    }

    #[derive(Default, Clone, Copy)]
    struct Stages {
        capture_ns: u64,
        scale_ns: u64,
        encode_ns: u64,
    }

    /// What the hardware cursor looked like when the cached JPEG was encoded.
    #[derive(Clone, Copy, PartialEq, Eq)]
    struct CursorState {
        handle: usize,
        x: i32,
        y: i32,
        visible: bool,
    }

    /// One capture pipeline: DCs, bitmaps and the GDI+ token stay alive until
    /// the value is dropped.
    struct Capture {
        config: Config,
        capture_blt: bool,
        screen: Handle,
        source_dc: Handle,
        target_dc: Handle,
        source_bitmap: Handle,
        target_bitmap: Handle,
        old_source: Handle,
        old_target: Handle,
        source_bits: *mut c_void,
        source_stride: usize,
        dxgi: Option<DesktopDuplication>,
        last_cursor: Option<CursorState>,
        scaled: bool,
        token: usize,
        stream: *mut c_void,
        hglobal: Handle,
    }

    impl Capture {
        fn create(config: Config, capture_blt: bool, try_duplication: bool) -> Result<Capture, String> {
            let mut capture = Capture {
                config,
                capture_blt,
                screen: ptr::null_mut(),
                source_dc: ptr::null_mut(),
                target_dc: ptr::null_mut(),
                source_bitmap: ptr::null_mut(),
                target_bitmap: ptr::null_mut(),
                old_source: ptr::null_mut(),
                old_target: ptr::null_mut(),
                source_bits: ptr::null_mut(),
                source_stride: config.source_width as usize * 4,
                dxgi: None,
                last_cursor: None,
                scaled: config.width != config.source_width
                    || config.height != config.source_height,
                token: 0,
                stream: ptr::null_mut(),
                hglobal: ptr::null_mut(),
            };
            unsafe {
                capture.screen = GetDC(ptr::null_mut());
                if capture.screen.is_null() {
                    return Err("GetDC failed".into());
                }
                capture.source_dc = CreateCompatibleDC(capture.screen);
                capture.target_dc = CreateCompatibleDC(capture.screen);
                // A top-down DIB section gives the CPU direct access to the
                // captured pixels, which Desktop Duplication writes into.
                let info = BitmapInfo {
                    header: BitmapInfoHeader {
                        size: std::mem::size_of::<BitmapInfoHeader>() as u32,
                        width: config.source_width,
                        height: -config.source_height,
                        planes: 1,
                        bit_count: 32,
                        compression: 0,
                        size_image: 0,
                        x_pels_per_meter: 0,
                        y_pels_per_meter: 0,
                        clr_used: 0,
                        clr_important: 0,
                    },
                    colors: [0; 3],
                };
                capture.source_bitmap = CreateDIBSection(
                    capture.screen,
                    &info,
                    0,
                    &mut capture.source_bits,
                    ptr::null_mut(),
                    0,
                );
                capture.target_bitmap =
                    CreateCompatibleBitmap(capture.screen, config.width, config.height);
                if capture.source_dc.is_null()
                    || capture.target_dc.is_null()
                    || capture.source_bitmap.is_null()
                    || capture.source_bits.is_null()
                    || capture.target_bitmap.is_null()
                {
                    return Err("GDI capture allocation failed".into());
                }
                capture.old_source = SelectObject(capture.source_dc, capture.source_bitmap);
                capture.old_target = SelectObject(capture.target_dc, capture.target_bitmap);
                let input = StartupInput {
                    version: 1,
                    debug: ptr::null_mut(),
                    suppress_thread: 0,
                    suppress_codecs: 0,
                };
                if GdiplusStartup(&mut capture.token, &input, ptr::null_mut()) != 0 {
                    capture.token = 0;
                    return Err("GDI+ startup failed".into());
                }
                let status =
                    CreateStreamOnHGlobal(ptr::null_mut(), 1, &mut capture.stream as *mut _);
                if status < 0 || capture.stream.is_null() {
                    capture.stream = ptr::null_mut();
                    return Err(format!("CreateStreamOnHGlobal failed: 0x{:08X}", status as u32));
                }
                let status = GetHGlobalFromStream(capture.stream, &mut capture.hglobal as *mut _);
                if status < 0 || capture.hglobal.is_null() {
                    capture.hglobal = ptr::null_mut();
                    return Err(format!("GetHGlobalFromStream failed: 0x{:08X}", status as u32));
                }
                if try_duplication {
                    match DesktopDuplication::new(
                        config.x,
                        config.y,
                        config.source_width,
                        config.source_height,
                    ) {
                        Ok(source) => capture.dxgi = Some(source),
                        Err(reason) => {
                            eprintln!("capture-loop: desktop duplication unavailable, using GDI: {reason}");
                        }
                    }
                }
            }
            Ok(capture)
        }

        unsafe fn cursor_state(&self) -> CursorState {
            let mut cursor = CursorInfo {
                size: std::mem::size_of::<CursorInfo>() as u32,
                flags: 0,
                cursor: ptr::null_mut(),
                position: Point { x: 0, y: 0 },
            };
            let visible = GetCursorInfo(&mut cursor) != 0
                && (cursor.flags & 1) != 0
                && !cursor.cursor.is_null();
            CursorState {
                handle: cursor.cursor as usize,
                x: cursor.position.x,
                y: cursor.position.y,
                visible,
            }
        }

        /// Composite the hardware cursor onto the source bitmap. BitBlt /
        /// Desktop Duplication do not include it, so it is drawn before
        /// scaling / JPEG encoding.
        unsafe fn draw_cursor(&mut self, state: CursorState) {
            if state.visible {
                let config = self.config;
                let cursor_x = state.x - config.x;
                let cursor_y = state.y - config.y;
                if cursor_x >= 0
                    && cursor_y >= 0
                    && cursor_x < config.source_width
                    && cursor_y < config.source_height
                {
                    DrawIconEx(
                        self.source_dc,
                        cursor_x,
                        cursor_y,
                        state.handle as Handle,
                        0,
                        0,
                        0,
                        ptr::null_mut(),
                        3,
                    );
                }
            }
        }

        /// Composite the cursor onto the target bitmap (scaled coordinates and
        /// size). The DXGI path keeps its source canvas cursor-free so that
        /// unchanged desktop pixels can be skipped without leaving trails.
        unsafe fn draw_cursor_on_target(&mut self, state: CursorState) {
            if !state.visible {
                return;
            }
            let config = self.config;
            let cursor_x = state.x - config.x;
            let cursor_y = state.y - config.y;
            if cursor_x >= 0
                && cursor_y >= 0
                && cursor_x < config.source_width
                && cursor_y < config.source_height
            {
                let scale_x = config.width as f64 / config.source_width as f64;
                let scale_y = config.height as f64 / config.source_height as f64;
                let cursor_width = (GetSystemMetrics(13) as f64 * scale_x).round().max(1.0) as c_int;
                let cursor_height = (GetSystemMetrics(14) as f64 * scale_y).round().max(1.0) as c_int;
                DrawIconEx(
                    self.target_dc,
                    (cursor_x as f64 * scale_x).round() as c_int,
                    (cursor_y as f64 * scale_y).round() as c_int,
                    state.handle as Handle,
                    cursor_width,
                    cursor_height,
                    0,
                    ptr::null_mut(),
                    3,
                );
            }
        }

        /// Downscale the source bitmap into the target bitmap when needed.
        unsafe fn scale(&mut self, stages: &mut Stages) -> Result<(), String> {
            if !self.scaled {
                return Ok(());
            }
            let config = self.config;
            let started = Instant::now();
            let scaled = StretchBlt(
                self.target_dc,
                0,
                0,
                config.width,
                config.height,
                self.source_dc,
                0,
                0,
                config.source_width,
                config.source_height,
                SRCCOPY,
            );
            if scaled == 0 {
                return Err("GDI scaling failed".into());
            }
            stages.scale_ns += started.elapsed().as_nanos() as u64;
            Ok(())
        }

        /// GDI fallback: screen BitBlt + cursor + scale into the target bitmap.
        unsafe fn grab(&mut self, stages: &mut Stages) -> Result<(), String> {
            let config = self.config;
            let flags = SRCCOPY | if self.capture_blt { CAPTUREBLT } else { 0 };
            let started = Instant::now();
            let captured = BitBlt(
                self.source_dc,
                0,
                0,
                config.source_width,
                config.source_height,
                self.screen,
                config.x,
                config.y,
                flags,
            );
            if captured == 0 {
                return Err("GDI capture failed".into());
            }
            let state = self.cursor_state();
            self.draw_cursor(state);
            stages.capture_ns += started.elapsed().as_nanos() as u64;
            self.scale(stages)
        }

        /// Wrap the freshly drawn HBITMAP in a GDI+ image. The bitmap has to
        /// be deselected from its DC for GDI+ to read its pixels, so it is
        /// selected back in afterwards for the next frame.
        unsafe fn begin_image(&mut self, target: bool) -> Result<Handle, String> {
            let bitmap = if target {
                SelectObject(self.target_dc, self.old_target);
                self.target_bitmap
            } else {
                SelectObject(self.source_dc, self.old_source);
                self.source_bitmap
            };
            let mut image = ptr::null_mut();
            let created = GdipCreateBitmapFromHBITMAP(bitmap, ptr::null_mut(), &mut image);
            if target {
                SelectObject(self.target_dc, self.target_bitmap);
            } else {
                SelectObject(self.source_dc, self.source_bitmap);
            }
            if created != 0 || image.is_null() {
                return Err(format!("GDI+ bitmap creation failed: {created}"));
            }
            Ok(image)
        }

        /// Poll the Desktop Duplication source for a newer desktop image. The
        /// newly presented pixels are written straight into the DIB section.
        fn poll_desktop(&mut self, timeout_ms: u32) -> Result<crate::duplication::Poll, String> {
            match self.dxgi.as_mut() {
                Some(source) => source.poll(
                    self.source_bits as *mut u8,
                    self.source_stride,
                    timeout_ms,
                ),
                None => Err("desktop duplication is not active".into()),
            }
        }

        /// DXGI frame: copy/scale the cursor-free canvas into the target
        /// bitmap, draw the cursor there and encode. The source canvas stays
        /// pure desktop pixels so unchanged frames can be reused safely.
        fn encode_current(&mut self, out: &mut Vec<u8>, stages: &mut Stages) -> Result<(), String> {
            unsafe {
                let started = Instant::now();
                let config = self.config;
                let copied = if self.scaled {
                    StretchBlt(
                        self.target_dc,
                        0,
                        0,
                        config.width,
                        config.height,
                        self.source_dc,
                        0,
                        0,
                        config.source_width,
                        config.source_height,
                        SRCCOPY,
                    )
                } else {
                    BitBlt(
                        self.target_dc,
                        0,
                        0,
                        config.width,
                        config.height,
                        self.source_dc,
                        0,
                        0,
                        SRCCOPY,
                    )
                };
                if copied == 0 {
                    return Err("GDI copy/scale failed".into());
                }
                stages.scale_ns += started.elapsed().as_nanos() as u64;
                let state = self.cursor_state();
                let cursor_started = Instant::now();
                self.draw_cursor_on_target(state);
                stages.capture_ns += cursor_started.elapsed().as_nanos() as u64;
                self.encode(out, stages, true)?;
                self.last_cursor = Some(state);
                Ok(())
            }
        }

        fn cursor_signature(&self) -> CursorState {
            unsafe { self.cursor_state() }
        }

        /// One complete GDI frame into `out` (JPEG bytes, no length prefix).
        fn frame(&mut self, out: &mut Vec<u8>, stages: &mut Stages) -> Result<(), String> {
            unsafe {
                self.grab(stages)?;
            }
            self.encode(out, stages, self.scaled)
        }

        fn encode(&mut self, out: &mut Vec<u8>, stages: &mut Stages, target: bool) -> Result<(), String> {
            unsafe {
                let encode_started = Instant::now();
                let image = self.begin_image(target)?;
                let quality = self.config.quality;
                let parameter = EncoderParameter {
                    guid: QUALITY_PARAMETER,
                    values: 1,
                    kind: 4,
                    value: &quality as *const u32 as *const c_void,
                };
                let parameters = EncoderParameters {
                    count: 1,
                    parameter: [parameter],
                };
                let reset = com_seek(self.stream, 0, 0);
                let mut saved = -1;
                if reset.is_ok() {
                    saved = GdipSaveImageToStream(
                        image,
                        self.stream,
                        &JPEG_ENCODER,
                        &parameters as *const EncoderParameters,
                    );
                }
                GdipDisposeImage(image);
                if saved != 0 {
                    return Err(format!("GDI+ JPEG encoding failed: {saved}"));
                }
                let mut length = com_size(self.stream).unwrap_or(0) as usize;
                let capacity = GlobalSize(self.hglobal);
                let data = GlobalLock(self.hglobal) as *const u8;
                if data.is_null() {
                    return Err("GlobalLock failed".into());
                }
                let locked = std::slice::from_raw_parts(data, capacity);
                if length < 4 || length > capacity || locked[length - 2] != 0xFF || locked[length - 1] != 0xD9 {
                    // Defensive fallback: the JPEG EOI marker is the last
                    // marker in GDI+'s sequential output.
                    length = 0;
                    let mut index = capacity.min(MAX_FRAME_BYTES).saturating_sub(1);
                    while index >= 1 {
                        if locked[index - 1] == 0xFF && locked[index] == 0xD9 {
                            length = index + 1;
                            break;
                        }
                        index -= 1;
                    }
                }
                if length < 4 || length > MAX_FRAME_BYTES || locked[0] != 0xFF || locked[1] != 0xD8 {
                    GlobalUnlock(self.hglobal);
                    return Err(format!("GDI+ produced an invalid JPEG (length {length}, capacity {capacity})"));
                }
                out.clear();
                out.extend_from_slice(&locked[..length]);
                GlobalUnlock(self.hglobal);
                stages.encode_ns += encode_started.elapsed().as_nanos() as u64;
            }
            Ok(())
        }

        fn save_to_file(&mut self, output: &PathBuf) -> Result<(), String> {
            unsafe {
                let mut stages = Stages::default();
                self.grab(&mut stages)?;
                let image = self.begin_image(self.scaled)?;
                let quality = self.config.quality;
                let parameter = EncoderParameter {
                    guid: QUALITY_PARAMETER,
                    values: 1,
                    kind: 4,
                    value: &quality as *const u32 as *const c_void,
                };
                let parameters = EncoderParameters {
                    count: 1,
                    parameter: [parameter],
                };
                let wide: Vec<u16> = OsStr::new(output)
                    .encode_wide()
                    .chain(std::iter::once(0))
                    .collect();
                let saved = GdipSaveImageToFile(
                    image,
                    wide.as_ptr(),
                    &JPEG_ENCODER,
                    &parameters as *const EncoderParameters,
                );
                GdipDisposeImage(image);
                if saved != 0 {
                    return Err(format!("GDI+ JPEG encoding failed: {saved}"));
                }
            }
            Ok(())
        }
    }

    impl Drop for Capture {
        fn drop(&mut self) {
            unsafe {
                if !self.stream.is_null() {
                    com_release(self.stream);
                    self.stream = ptr::null_mut();
                }
                if !self.source_dc.is_null() {
                    if !self.old_source.is_null() {
                        SelectObject(self.source_dc, self.old_source);
                    }
                    DeleteDC(self.source_dc);
                    self.source_dc = ptr::null_mut();
                }
                if !self.target_dc.is_null() {
                    if !self.old_target.is_null() {
                        SelectObject(self.target_dc, self.old_target);
                    }
                    DeleteDC(self.target_dc);
                    self.target_dc = ptr::null_mut();
                }
                if !self.source_bitmap.is_null() {
                    DeleteObject(self.source_bitmap);
                    self.source_bitmap = ptr::null_mut();
                }
                if !self.target_bitmap.is_null() {
                    DeleteObject(self.target_bitmap);
                    self.target_bitmap = ptr::null_mut();
                }
                if !self.screen.is_null() {
                    ReleaseDC(ptr::null_mut(), self.screen);
                    self.screen = ptr::null_mut();
                }
                if self.token != 0 {
                    GdiplusShutdown(self.token);
                    self.token = 0;
                }
            }
        }
    }

    /// The original one-shot `capture` command.
    pub fn capture_file(args: Vec<String>) -> Result<(), Box<dyn Error>> {
        let config = Config::from_args(&args).map_err(|message| -> Box<dyn Error> { message.into() })?;
        let output: PathBuf = {
            let value = |name: &str, default: &str| {
                args.iter()
                    .position(|item| item == name)
                    .and_then(|index| args.get(index + 1))
                    .cloned()
                    .unwrap_or_else(|| default.to_string())
            };
            PathBuf::from(value("--output", "screen.jpg"))
        };
        let mut capture = Capture::create(config, true, false)?;
        capture.save_to_file(&output)?;
        println!("{}", output.display());
        Ok(())
    }

    fn duration_ms(ns: u64) -> f64 {
        ns as f64 / 1_000_000.0
    }

    fn percentile(sorted: &[f64], fraction: f64) -> f64 {
        if sorted.is_empty() {
            return 0.0;
        }
        let index = ((sorted.len() - 1) as f64 * fraction).round() as usize;
        sorted[index.min(sorted.len() - 1)]
    }

    enum Applied {
        Continue,
        Recreated,
        Quit,
    }

    fn apply_control(
        control: Control,
        config: &mut Config,
        capture: &mut Option<Capture>,
    ) -> Result<Applied, String> {
        match control {
            Control::Quit => Ok(Applied::Quit),
            Control::Fps(fps) => {
                config.fps = fps;
                Ok(Applied::Continue)
            }
            Control::Update(updated) => {
                let recreated = !updated.same_scene(config);
                if recreated {
                    let capture_blt = capture
                        .as_ref()
                        .map(|item| item.capture_blt)
                        .unwrap_or(true);
                    *capture = Some(Capture::create(updated, capture_blt, true)?);
                }
                *config = updated;
                Ok(if recreated {
                    Applied::Recreated
                } else {
                    Applied::Continue
                })
            }
        }
    }

    fn write_record(output: &mut impl Write, jpeg: &[u8]) -> std::io::Result<()> {
        let mut header = [0u8; 4];
        header.copy_from_slice(&(jpeg.len() as u32).to_le_bytes());
        output.write_all(&header)?;
        output.write_all(jpeg)?;
        output.flush()
    }

    /// GDI fallback loop: one BitBlt+encode per tick at a fixed fps cadence,
    /// skipping missed slots when a frame overruns its budget.
    fn gdi_loop(
        config: &mut Config,
        capture: &mut Option<Capture>,
        rx: &mpsc::Receiver<Control>,
        output: &mut impl Write,
        buffer: &mut Vec<u8>,
    ) -> Result<(), Box<dyn Error>> {
        let mut stages = Stages::default();
        let mut next_due = Instant::now();
        loop {
            loop {
                let now = Instant::now();
                if now >= next_due {
                    break;
                }
                match rx.recv_timeout(next_due - now) {
                    Ok(control) => {
                        if let Applied::Quit = apply_control(control, config, capture)? {
                            return Ok(());
                        }
                        next_due = Instant::now();
                    }
                    Err(RecvTimeoutError::Timeout) => break,
                    Err(RecvTimeoutError::Disconnected) => return Ok(()),
                }
            }
            loop {
                match rx.try_recv() {
                    Ok(control) => {
                        if let Applied::Quit = apply_control(control, config, capture)? {
                            return Ok(());
                        }
                        next_due = Instant::now();
                    }
                    Err(TryRecvError::Empty) => break,
                    Err(TryRecvError::Disconnected) => return Ok(()),
                }
            }
            let active = capture.as_mut().ok_or("capture pipeline missing")?;
            active.frame(buffer, &mut stages)?;
            write_record(output, buffer)?;
            let now = Instant::now();
            let period = Duration::from_secs_f64(1.0 / config.fps.max(1) as f64);
            next_due += period;
            if next_due <= now {
                next_due = now;
            }
        }
    }

    /// Desktop Duplication loop.
    ///
    /// A freshly presented desktop frame is picked up as soon as it is
    /// available. Encode starts are paced at most once per `1/fps` (measured
    /// from start to start, so a 13 ms encode can still emit every 16.7 ms at
    /// 60 fps); on a 60 Hz display the display cadence itself paces the loop.
    /// When the desktop stops presenting frames the last JPEG is re-sent every
    /// 250 ms so the UDP client's liveness timer stays satisfied.
    fn print_loop_stats(
        every: Option<usize>,
        since: &mut Instant,
        frames: &mut usize,
        encoded: &mut usize,
        reused: &mut usize,
        encode_ns: &mut u64,
    ) {
        if let Some(every) = every {
            if *frames >= every {
                let elapsed = since.elapsed().as_secs_f64().max(f64::EPSILON);
                eprintln!(
                    "capture-loop stats frames={} fps={:.1} encoded={} reused={} avg_encode_ms={:.2}",
                    *frames,
                    *frames as f64 / elapsed,
                    *encoded,
                    *reused,
                    if *encoded > 0 { duration_ms(*encode_ns) / *encoded as f64 } else { 0.0 }
                );
                *since = Instant::now();
                *frames = 0;
                *encoded = 0;
                *reused = 0;
                *encode_ns = 0;
            }
        }
    }

    fn dxgi_loop(
        config: &mut Config,
        capture: &mut Option<Capture>,
        rx: &mpsc::Receiver<Control>,
        output: &mut impl Write,
        buffer: &mut Vec<u8>,
        stats_every: Option<usize>,
    ) -> Result<(), Box<dyn Error>> {
        const IDLE_RESEND: Duration = Duration::from_millis(250);
        let mut stages = Stages::default();
        let mut next_start = Instant::now();
        let mut have_frame = false;
        let mut last_emit = Instant::now();
        let mut first_deadline = Instant::now() + Duration::from_secs(3);
        let mut stat_since = Instant::now();
        let mut stat_frames = 0usize;
        let mut stat_encoded = 0usize;
        let mut stat_reused = 0usize;
        let mut stat_encode_ns = 0u64;
        loop {
            // (A) Block until the desktop presents a new frame (or the idle
            // resend deadline passes).
            let mut fresh = false;
            let mut changed = false;
            loop {
                loop {
                    match rx.try_recv() {
                        Ok(control) => match apply_control(control, config, capture)? {
                            Applied::Quit => return Ok(()),
                            Applied::Recreated => {
                                have_frame = false;
                                buffer.clear();
                                first_deadline = Instant::now() + Duration::from_secs(3);
                            }
                            Applied::Continue => {}
                        },
                        Err(TryRecvError::Empty) => break,
                        Err(TryRecvError::Disconnected) => return Ok(()),
                    }
                }
                let now = Instant::now();
                let timeout_ms: u32 = if have_frame {
                    let idle_left = IDLE_RESEND.saturating_sub(now.duration_since(last_emit));
                    if idle_left.is_zero() {
                        break;
                    }
                    (idle_left.as_millis() as u32).clamp(1, 50)
                } else {
                    50
                };
                let active = capture.as_mut().ok_or("capture pipeline missing")?;
                let poll = active.poll_desktop(timeout_ms)?;
                if poll.fresh {
                    fresh = true;
                    changed = poll.changed;
                    break;
                }
                if !have_frame && Instant::now() >= first_deadline {
                    return Err("desktop duplication produced no frame within 3 s".into());
                }
            }
            if !fresh {
                if have_frame {
                    // Static desktop: keep the subscriber's UDP liveness alive
                    // with the last encoded frame instead of re-encoding it.
                    write_record(output, buffer)?;
                    last_emit = Instant::now();
                    stat_frames += 1;
                    stat_reused += 1;
                    print_loop_stats(
                        stats_every,
                        &mut stat_since,
                        &mut stat_frames,
                        &mut stat_encoded,
                        &mut stat_reused,
                        &mut stat_encode_ns,
                    );
                }
                continue;
            }
            // (B) Rate limit: start at most one encode per 1/fps. The cadence
            // is measured from encode start, so a 13 ms encode still emits
            // every 16.7 ms at 60 fps. At 60 fps on a 60 Hz display this wait
            // is normally zero: the display's own cadence paces the loop.
            while Instant::now() < next_start {
                let wait = next_start.saturating_duration_since(Instant::now());
                if wait > Duration::from_micros(1500) {
                    // Sleep most of the wait, then spin the last ~1.5 ms:
                    // WaitForSingleObject-style timeouts round up, and that
                    // rounding alone would cost ~3 fps at a 60 fps target.
                    match rx.recv_timeout(wait - Duration::from_micros(1500)) {
                        Ok(control) => {
                            match apply_control(control, config, capture)? {
                                Applied::Quit => return Ok(()),
                                Applied::Recreated => {
                                    have_frame = false;
                                    buffer.clear();
                                    first_deadline = Instant::now() + Duration::from_secs(3);
                                }
                                Applied::Continue => {}
                            }
                            next_start = Instant::now();
                        }
                        Err(RecvTimeoutError::Timeout) => {}
                        Err(RecvTimeoutError::Disconnected) => return Ok(()),
                    }
                } else {
                    while Instant::now() < next_start {
                        std::hint::spin_loop();
                    }
                    match rx.try_recv() {
                        Ok(control) => {
                            match apply_control(control, config, capture)? {
                                Applied::Quit => return Ok(()),
                                Applied::Recreated => {
                                    have_frame = false;
                                    buffer.clear();
                                    first_deadline = Instant::now() + Duration::from_secs(3);
                                }
                                Applied::Continue => {}
                            }
                            next_start = Instant::now();
                        }
                        Err(TryRecvError::Empty) => {}
                        Err(TryRecvError::Disconnected) => return Ok(()),
                    }
                }
            }
            // (C) A newer desktop image may have been presented while waiting
            // for the slot; use the freshest one.
            let started = Instant::now();
            let active = capture.as_mut().ok_or("capture pipeline missing")?;
            let latest = active.poll_desktop(0)?;
            changed |= latest.changed;
            // DWM presents frames continuously, often with identical pixels.
            // Only re-encode when the desktop pixels or the cursor changed;
            // otherwise the cached JPEG is re-sent as is.
            let reuse = have_frame
                && !changed
                && active.last_cursor == Some(active.cursor_signature());
            if !reuse {
                active.encode_current(buffer, &mut stages)?;
                stat_encode_ns += started.elapsed().as_nanos() as u64;
                stat_encoded += 1;
            } else {
                stat_reused += 1;
            }
            stat_frames += 1;
            write_record(output, buffer)?;
            last_emit = Instant::now();
            have_frame = true;
            let period = Duration::from_secs_f64(1.0 / config.fps.max(1) as f64);
            next_start = started + period;
            print_loop_stats(
                stats_every,
                &mut stat_since,
                &mut stat_frames,
                &mut stat_encoded,
                &mut stat_reused,
                &mut stat_encode_ns,
            );
        }
    }

    /// Persistent capture: length-prefixed JPEGs on stdout, control lines on stdin.
    pub fn capture_loop(args: Vec<String>) -> Result<(), Box<dyn Error>> {
        let bench_frames = args
            .iter()
            .position(|item| item == "--bench")
            .and_then(|index| args.get(index + 1))
            .and_then(|value| value.parse::<usize>().ok());
        let config = Config::from_args(&args).map_err(|message| -> Box<dyn Error> { message.into() })?;
        let capture_blt = !args.iter().any(|item| item == "--no-capture-blt");
        let stats_every = args
            .iter()
            .position(|item| item == "--stats")
            .and_then(|index| args.get(index + 1))
            .and_then(|value| value.parse::<usize>().ok());

        if let Some(frames) = bench_frames {
            let mut capture = Capture::create(config, capture_blt, true)?;
            let dxgi = capture.dxgi.is_some();
            let path = if dxgi { "dxgi" } else { "gdi" };
            let mut buffer: Vec<u8> = Vec::with_capacity(512 * 1024);
            let mut totals: Vec<f64> = Vec::with_capacity(frames);
            let mut stages = Stages::default();
            let mut bytes = 0usize;
            if dxgi {
                let _ = capture.poll_desktop(1000);
            }
            let started = Instant::now();
            for _ in 0..frames {
                let frame_started = Instant::now();
                if dxgi {
                    let _ = capture.poll_desktop(0);
                    capture.encode_current(&mut buffer, &mut stages)?;
                } else {
                    capture.frame(&mut buffer, &mut stages)?;
                }
                totals.push(frame_started.elapsed().as_secs_f64() * 1000.0);
                bytes += buffer.len();
            }
            let wall = started.elapsed().as_secs_f64();
            let mut sorted = totals.clone();
            sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
            let average = totals.iter().sum::<f64>() / totals.len().max(1) as f64;
            println!("bench path={path} frames={frames} avg_ms={average:.2} min_ms={:.2} p50_ms={:.2} p95_ms={:.2} max_ms={:.2} fps={:.1} avg_bytes={} capture_ms={:.2} scale_ms={:.2} encode_ms={:.2} wall_fps={:.1}",
                sorted.first().copied().unwrap_or(0.0),
                percentile(&sorted, 0.5),
                percentile(&sorted, 0.95),
                sorted.last().copied().unwrap_or(0.0),
                if average > 0.0 { 1000.0 / average } else { 0.0 },
                bytes / frames.max(1),
                duration_ms(stages.capture_ns) / frames.max(1) as f64,
                duration_ms(stages.scale_ns) / frames.max(1) as f64,
                duration_ms(stages.encode_ns) / frames.max(1) as f64,
                frames as f64 / wall.max(f64::EPSILON));
            return Ok(());
        }

        let (tx, rx) = mpsc::channel::<Control>();
        spawn_stdin_reader(tx);
        let _timer = TimerResolution::new();
        let mut config = config;
        let mut capture = Some(Capture::create(config, capture_blt, true)?);
        let dxgi_active = capture.as_ref().is_some_and(|item| item.dxgi.is_some());
        let stdout = std::io::stdout();
        let mut output = stdout.lock();
        let mut buffer: Vec<u8> = Vec::with_capacity(512 * 1024);
        if dxgi_active {
            dxgi_loop(
                &mut config,
                &mut capture,
                &rx,
                &mut output,
                &mut buffer,
                stats_every,
            )?;
        } else {
            gdi_loop(&mut config, &mut capture, &rx, &mut output, &mut buffer)?;
        }
        Ok(())
    }

    #[cfg(test)]
    mod tests {
        use super::{parse_control, Config, Control};

        #[test]
        fn config_parses_args_and_defaults() {
            let config = Config::from_args(&[]).unwrap();
            assert_eq!(
                (config.x, config.y, config.source_width, config.source_height),
                (0, 0, 1920, 1080)
            );
            assert_eq!((config.width, config.height), (1280, 720));
            assert_eq!((config.quality, config.fps), (92, 60));
            let args = [
                "--x", "-1920", "--y", "0", "--src-width", "5760", "--src-height", "1080",
                "--width", "1920", "--height", "360", "--quality", "70", "--fps", "30",
            ]
            .iter()
            .map(|item| item.to_string())
            .collect::<Vec<_>>();
            let config = Config::from_args(&args).unwrap();
            assert_eq!((config.x, config.source_width, config.height), (-1920, 5760, 360));
            assert_eq!((config.quality, config.fps), (70, 30));
            assert!(Config::from_args(&["--src-width".to_string(), "0".to_string()]).is_err());
            assert!(Config::from_args(&["--width".to_string(), "abc".to_string()]).is_err());
            let clamped = Config::new(0, 0, 100, 100, 100, 100, 500, 900).unwrap();
            assert_eq!((clamped.quality, clamped.fps), (100, 240));
        }

        #[test]
        fn control_lines_cover_update_fps_quit_and_reject_garbage() {
            let line = "-1920 0 5760 1080 1920 360 70 30";
            match parse_control(line) {
                Some(Control::Update(config)) => {
                    assert_eq!((config.x, config.width, config.height, config.quality, config.fps), (-1920, 1920, 360, 70, 30));
                }
                _ => panic!("expected update"),
            }
            assert!(matches!(parse_control("fps 15"), Some(Control::Fps(15))));
            assert!(matches!(parse_control("fps 0"), Some(Control::Fps(1))));
            assert!(matches!(parse_control("quit"), Some(Control::Quit)));
            assert!(parse_control("1 2 3").is_none());
            assert!(parse_control("0 0 1920 1080 1920 1080 92").is_none());
            assert!(parse_control("0 0 -1 1080 1920 1080 92 60").is_none());
            assert!(parse_control("nonsense").is_none());
            assert!(parse_control("").is_none());
        }
    }
}
