// SPDX-License-Identifier: Apache-2.0
use std::env;
use std::error::Error;
use std::io::{Read, Write};
use std::net::TcpStream;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn main() -> Result<(), Box<dyn Error>> {
    let command = env::args().nth(1).unwrap_or_default();
    match command.as_str() {
        "capture" => capture(),
        "stream" => stream(),
        _ => Err("usage: dsh-remote-native capture|stream".into()),
    }
}

fn nonce() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos()
}

fn base64(data: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut output = String::with_capacity(data.len().div_ceil(3) * 4);
    for chunk in data.chunks(3) {
        let value = ((chunk[0] as u32) << 16)
            | ((chunk.get(1).copied().unwrap_or(0) as u32) << 8)
            | chunk.get(2).copied().unwrap_or(0) as u32;
        for index in 0..4 {
            let shift = 18 - index * 6;
            let byte = TABLE[((value >> shift) & 63) as usize];
            output.push(byte as char);
        }
    }
    let padding = (3 - data.len() % 3) % 3;
    for _ in 0..padding {
        output.pop();
    }
    output.extend(std::iter::repeat_n('=', padding));
    output
}

struct JsonParser<'a> {
    input: &'a [u8],
    position: usize,
}

impl<'a> JsonParser<'a> {
    fn new(text: &'a str) -> Self {
        Self {
            input: text.as_bytes(),
            position: 0,
        }
    }

    fn skip_whitespace(&mut self) {
        while self
            .input
            .get(self.position)
            .is_some_and(|byte| matches!(byte, b' ' | b'\n' | b'\r' | b'\t'))
        {
            self.position += 1;
        }
    }

    fn consume(&mut self, expected: u8) -> bool {
        if self.input.get(self.position) != Some(&expected) {
            return false;
        }
        self.position += 1;
        true
    }

    fn parse_hex4(&mut self) -> Option<u16> {
        let mut value = 0u16;
        for _ in 0..4 {
            let digit = (*self.input.get(self.position)? as char).to_digit(16)? as u16;
            self.position += 1;
            value = (value << 4) | digit;
        }
        Some(value)
    }

    fn parse_string(&mut self) -> Option<String> {
        if !self.consume(b'"') {
            return None;
        }
        let mut value = String::new();
        let mut start = self.position;
        while self.position < self.input.len() {
            match self.input[self.position] {
                b'"' => {
                    value.push_str(std::str::from_utf8(&self.input[start..self.position]).ok()?);
                    self.position += 1;
                    return Some(value);
                }
                b'\\' => {
                    value.push_str(std::str::from_utf8(&self.input[start..self.position]).ok()?);
                    self.position += 1;
                    let escape = *self.input.get(self.position)?;
                    self.position += 1;
                    match escape {
                        b'"' => value.push('"'),
                        b'\\' => value.push('\\'),
                        b'/' => value.push('/'),
                        b'b' => value.push('\u{0008}'),
                        b'f' => value.push('\u{000c}'),
                        b'n' => value.push('\n'),
                        b'r' => value.push('\r'),
                        b't' => value.push('\t'),
                        b'u' => {
                            let first = self.parse_hex4()?;
                            let scalar = if (0xD800..=0xDBFF).contains(&first) {
                                if !self.consume(b'\\') || !self.consume(b'u') {
                                    return None;
                                }
                                let second = self.parse_hex4()?;
                                if !(0xDC00..=0xDFFF).contains(&second) {
                                    return None;
                                }
                                0x10000
                                    + (((first as u32 - 0xD800) << 10) | (second as u32 - 0xDC00))
                            } else if (0xDC00..=0xDFFF).contains(&first) {
                                return None;
                            } else {
                                first as u32
                            };
                            value.push(char::from_u32(scalar)?);
                        }
                        _ => return None,
                    }
                    start = self.position;
                }
                byte if byte < 0x20 => return None,
                _ => self.position += 1,
            }
        }
        None
    }

    fn skip_literal(&mut self, literal: &[u8]) -> Option<()> {
        if self
            .input
            .get(self.position..self.position + literal.len())?
            != literal
        {
            return None;
        }
        self.position += literal.len();
        Some(())
    }

    fn skip_number(&mut self) -> Option<()> {
        self.consume(b'-');
        match self.input.get(self.position)? {
            b'0' => self.position += 1,
            b'1'..=b'9' => {
                while self
                    .input
                    .get(self.position)
                    .is_some_and(|byte| byte.is_ascii_digit())
                {
                    self.position += 1;
                }
            }
            _ => return None,
        }
        if self.consume(b'.') {
            let start = self.position;
            while self
                .input
                .get(self.position)
                .is_some_and(|byte| byte.is_ascii_digit())
            {
                self.position += 1;
            }
            if self.position == start {
                return None;
            }
        }
        if self
            .input
            .get(self.position)
            .is_some_and(|byte| matches!(byte, b'e' | b'E'))
        {
            self.position += 1;
            if self
                .input
                .get(self.position)
                .is_some_and(|byte| matches!(byte, b'+' | b'-'))
            {
                self.position += 1;
            }
            let start = self.position;
            while self
                .input
                .get(self.position)
                .is_some_and(|byte| byte.is_ascii_digit())
            {
                self.position += 1;
            }
            if self.position == start {
                return None;
            }
        }
        Some(())
    }

    fn skip_value(&mut self, depth: usize) -> Option<()> {
        if depth > 128 {
            return None;
        }
        self.skip_whitespace();
        match *self.input.get(self.position)? {
            b'"' => {
                self.parse_string()?;
                Some(())
            }
            b'{' => {
                self.position += 1;
                self.skip_whitespace();
                if self.consume(b'}') {
                    return Some(());
                }
                loop {
                    self.skip_whitespace();
                    self.parse_string()?;
                    self.skip_whitespace();
                    if !self.consume(b':') {
                        return None;
                    }
                    self.skip_value(depth + 1)?;
                    self.skip_whitespace();
                    if self.consume(b'}') {
                        break;
                    }
                    if !self.consume(b',') {
                        return None;
                    }
                }
                Some(())
            }
            b'[' => {
                self.position += 1;
                self.skip_whitespace();
                if self.consume(b']') {
                    return Some(());
                }
                loop {
                    self.skip_value(depth + 1)?;
                    self.skip_whitespace();
                    if self.consume(b']') {
                        break;
                    }
                    if !self.consume(b',') {
                        return None;
                    }
                }
                Some(())
            }
            b't' => self.skip_literal(b"true"),
            b'f' => self.skip_literal(b"false"),
            b'n' => self.skip_literal(b"null"),
            b'-' | b'0'..=b'9' => self.skip_number(),
            _ => None,
        }
    }
}

fn message_type(text: &str) -> Option<String> {
    let mut parser = JsonParser::new(text);
    parser.skip_whitespace();
    if !parser.consume(b'{') {
        return None;
    }
    let mut result = None;
    parser.skip_whitespace();
    if parser.consume(b'}') {
        return None;
    }
    loop {
        parser.skip_whitespace();
        let key = parser.parse_string()?;
        parser.skip_whitespace();
        if !parser.consume(b':') {
            return None;
        }
        parser.skip_whitespace();
        if key == "type" && parser.input.get(parser.position) == Some(&b'"') {
            result = Some(parser.parse_string()?);
        } else {
            parser.skip_value(0)?;
            if key == "type" {
                result = None;
            }
        }
        parser.skip_whitespace();
        if parser.consume(b'}') {
            break;
        }
        if !parser.consume(b',') {
            return None;
        }
    }
    parser.skip_whitespace();
    if parser.position != parser.input.len() {
        return None;
    }
    result
}

fn forward_message(output: &mut impl Write, kind: &str, text: &str) -> std::io::Result<bool> {
    let terminal = kind != "kimi" && message_type(text).as_deref() == Some("error");
    writeln!(output, "{}", text)?;
    output.flush()?;
    Ok(!terminal)
}

fn sha1(data: &[u8]) -> [u8; 20] {
    let mut h = [
        0x67452301u32,
        0xEFCDAB89,
        0x98BADCFE,
        0x10325476,
        0xC3D2E1F0,
    ];
    let bit_length = (data.len() as u64) * 8;
    let mut padded = data.to_vec();
    padded.push(0x80);
    while padded.len() % 64 != 56 {
        padded.push(0);
    }
    padded.extend(bit_length.to_be_bytes());
    for chunk in padded.as_chunks::<64>().0 {
        let mut words = [0u32; 80];
        for (index, bytes) in chunk.as_chunks::<4>().0.iter().enumerate() {
            words[index] = u32::from_be_bytes(*bytes);
        }
        for index in 16..80 {
            words[index] =
                (words[index - 3] ^ words[index - 8] ^ words[index - 14] ^ words[index - 16])
                    .rotate_left(1);
        }
        let (mut a, mut b, mut c, mut d, mut e) = (h[0], h[1], h[2], h[3], h[4]);
        for (index, word) in words.iter().enumerate() {
            let (function, constant) = match index {
                0..=19 => ((b & c) | ((!b) & d), 0x5A827999),
                20..=39 => (b ^ c ^ d, 0x6ED9EBA1),
                40..=59 => ((b & c) | (b & d) | (c & d), 0x8F1BBCDC),
                _ => (b ^ c ^ d, 0xCA62C1D6),
            };
            let temporary = a
                .rotate_left(5)
                .wrapping_add(function)
                .wrapping_add(e)
                .wrapping_add(constant)
                .wrapping_add(*word);
            e = d;
            d = c;
            c = b.rotate_left(30);
            b = a;
            a = temporary;
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
    }
    let mut output = [0u8; 20];
    for (index, value) in h.iter().enumerate() {
        output[index * 4..index * 4 + 4].copy_from_slice(&value.to_be_bytes());
    }
    output
}

fn read_exact_buffered(
    stream: &mut TcpStream,
    carry: &mut Vec<u8>,
    buffer: &mut [u8],
) -> Result<(), Box<dyn Error>> {
    let mut filled = 0;
    while filled < buffer.len() {
        if !carry.is_empty() {
            let take = carry.len().min(buffer.len() - filled);
            buffer[filled..filled + take].copy_from_slice(&carry[..take]);
            carry.drain(..take);
            filled += take;
            continue;
        }
        stream.read_exact(&mut buffer[filled..])?;
        filled = buffer.len();
    }
    Ok(())
}

fn read_frame(stream: &mut TcpStream, carry: &mut Vec<u8>) -> Result<Option<Vec<u8>>, Box<dyn Error>> {
    const MAX_MESSAGE: usize = 16 * 1024 * 1024;
    let mut message = Vec::new();
    let mut message_opcode = 0;
    loop {
        let mut header = [0u8; 2];
        read_exact_buffered(stream, carry, &mut header)?;
        let final_frame = header[0] & 0x80 != 0;
        let opcode = header[0] & 0x0f;
        let masked = header[1] & 0x80 != 0;
        if masked {
            return Err("server WebSocket frames must not be masked".into());
        }
        let mut length = (header[1] & 0x7f) as usize;
        if length == 126 {
            let mut bytes = [0u8; 2];
            read_exact_buffered(stream, carry, &mut bytes)?;
            length = u16::from_be_bytes(bytes) as usize;
        } else if length == 127 {
            let mut bytes = [0u8; 8];
            read_exact_buffered(stream, carry, &mut bytes)?;
            let wide = u64::from_be_bytes(bytes);
            if wide > 1_048_576 {
                return Err("WebSocket frame exceeds 1 MiB".into());
            }
            length = wide as usize;
        }
        if length > 1_048_576 {
            return Err("WebSocket frame exceeds 1 MiB".into());
        }
        // RFC 6455 §5.5: control frames must not be fragmented and their
        // payload is limited to 125 bytes.  Reject before reading the payload.
        let is_control = matches!(opcode, 0x8 | 0x9 | 0xA);
        if is_control && (!final_frame || length > 125) {
            return Err("invalid WebSocket control frame".into());
        }
        let mut mask = [0u8; 4];
        if masked {
            read_exact_buffered(stream, carry, &mut mask)?;
        }
        let mut payload = vec![0u8; length];
        read_exact_buffered(stream, carry, &mut payload)?;
        if masked {
            for (index, byte) in payload.iter_mut().enumerate() {
                *byte ^= mask[index % 4];
            }
        }
        match opcode {
            0x8 => return Ok(None),
            0x9 => {
                write_frame(stream, 0xA, &payload)?;
                continue;
            }
            0xA => continue,
            0x1 | 0x2 => {
                // A new data frame must not start while a fragmented message
                // is still open; otherwise old and new payloads would be
                // concatenated into one corrupted message.
                if message_opcode != 0 {
                    return Err("WebSocket data frame during an unfinished fragmented message".into());
                }
                message_opcode = opcode;
                if message.len() + payload.len() > MAX_MESSAGE {
                    return Err("WebSocket message exceeds 16 MiB".into());
                }
                message.extend(payload);
            }
            0x0 if message_opcode != 0 => {
                if message.len() + payload.len() > MAX_MESSAGE {
                    return Err("WebSocket message exceeds 16 MiB".into());
                }
                message.extend(payload);
            }
            _ => return Err("unsupported WebSocket frame".into()),
        }
        if final_frame {
            return Ok(Some(message));
        }
    }
}

fn write_frame(stream: &mut TcpStream, opcode: u8, payload: &[u8]) -> Result<(), Box<dyn Error>> {
    let mask = (nonce() as u32).to_be_bytes();
    let mut frame = vec![0x80 | opcode];
    match payload.len() {
        length @ 0..=125 => frame.push(0x80 | length as u8),
        length @ 126..=65535 => {
            frame.push(0x80 | 126);
            frame.extend((length as u16).to_be_bytes());
        }
        length => {
            frame.push(0x80 | 127);
            frame.extend((length as u64).to_be_bytes());
        }
    }
    frame.extend(mask);
    frame.extend(
        payload
            .iter()
            .enumerate()
            .map(|(index, byte)| byte ^ mask[index % 4]),
    );
    stream.write_all(&frame)?;
    stream.flush()?;
    Ok(())
}

fn stream() -> Result<(), Box<dyn Error>> {
    let kind = env::var("DSH_NATIVE_KIND")?;
    let sid = env::var("DSH_NATIVE_SID")?;
    let origin = env::var("DSH_NATIVE_ORIGIN")?;
    let cookie = env::var("DSH_NATIVE_COOKIE")?;
    let authority = origin
        .trim_start_matches("http://")
        .trim_start_matches("https://");
    let (host, port) = authority
        .rsplit_once(':')
        .ok_or("origin must include a port")?;
    let path = if kind == "kimi" {
        "/api/v1/ws"
    } else {
        "/api/remote.mux"
    };
    let mut socket = TcpStream::connect((host, port.parse::<u16>()?))?;
    socket.set_read_timeout(Some(Duration::from_secs(90)))?;
    socket.set_write_timeout(Some(Duration::from_secs(10)))?;
    let key = base64(&nonce().to_be_bytes());
    let handshake = format!(
        "GET {path} HTTP/1.1\r\nHost: {authority}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: {origin}\r\nCookie: {cookie}\r\nAuthorization: Bearer {cookie}\r\n\r\n"
    );
    socket.write_all(handshake.as_bytes())?;
    let mut response = Vec::new();
    let mut buffer = [0u8; 4096];
    while !response.windows(4).any(|window| window == b"\r\n\r\n") {
        let count = socket.read(&mut buffer)?;
        if count == 0 || response.len() > 16_384 {
            return Err("invalid WebSocket handshake".into());
        }
        response.extend(&buffer[..count]);
    }
    // Frames sent by the server right after the handshake may share the last
    // read(): keep the bytes after \r\n\r\n instead of dropping them.
    let header_end = response
        .windows(4)
        .position(|window| window == b"\r\n\r\n")
        .ok_or("invalid WebSocket handshake")?
        + 4;
    let mut carry: Vec<u8> = response[header_end..].to_vec();
    let status = String::from_utf8_lossy(&response[..header_end]);
    if !status.starts_with("HTTP/1.1 101") {
        return Err(format!(
            "WebSocket handshake failed: {}",
            status.lines().next().unwrap_or("unknown")
        )
        .into());
    }
    let expected_accept = base64(&sha1(
        format!("{key}258EAFA5-E914-47DA-95CA-C5AB0DC85B11").as_bytes(),
    ));
    let valid_accept = status.lines().any(|line| {
        line.split_once(':').is_some_and(|(name, value)| {
            name.trim().eq_ignore_ascii_case("Sec-WebSocket-Accept")
                && value.trim() == expected_accept
        })
    });
    if !valid_accept {
        return Err("WebSocket handshake has an invalid Sec-WebSocket-Accept".into());
    }
    let stream_id = format!("{:032x}", nonce());
    let opening = if kind == "kimi" {
        format!("{{\"type\":\"subscribe\",\"request_id\":\"{stream_id}\",\"session_id\":\"{sid}\",\"agent_ids\":[\"main\"]}}")
    } else {
        format!("{{\"type\":\"open\",\"streamId\":\"{stream_id}\",\"endpoint\":\"session/follow\",\"payload\":{{\"args\":{{\"request\":{{\"address\":{{\"kind\":\"session\",\"sessionId\":\"{sid}\"}},\"assistantStream\":true,\"maxMessages\":20}}}}}}}}")
    };
    write_frame(&mut socket, 0x1, opening.as_bytes())?;
    let stdout = std::io::stdout();
    let mut output = stdout.lock();
    loop {
        let Some(payload) = read_frame(&mut socket, &mut carry)? else {
            break;
        };
        let text = String::from_utf8(payload)?;
        if !forward_message(&mut output, &kind, &text)? {
            break;
        }
    }
    Ok(())
}

#[cfg(windows)]
fn capture() -> Result<(), Box<dyn Error>> {
    use std::ffi::{c_int, c_void, OsStr};
    use std::os::windows::ffi::OsStrExt;
    use std::path::PathBuf;
    use std::ptr;

    type Handle = *mut c_void;
    #[repr(C)]
    struct Guid {
        data1: u32,
        data2: u16,
        data3: u16,
        data4: [u8; 8],
    }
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
    #[link(name = "user32")]
    extern "system" {
        fn GetDC(window: Handle) -> Handle;
        fn ReleaseDC(window: Handle, dc: Handle) -> c_int;
        fn GetCursorInfo(info: *mut CursorInfo) -> c_int;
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
    }

    let args: Vec<String> = env::args().skip(2).collect();
    let value = |name: &str, default: &str| {
        args.iter()
            .position(|item| item == name)
            .and_then(|index| args.get(index + 1))
            .cloned()
            .unwrap_or_else(|| default.to_string())
    };
    let x = value("--x", "0").parse::<c_int>()?;
    let y = value("--y", "0").parse::<c_int>()?;
    let source_width = value("--src-width", "1920").parse::<c_int>()?;
    let source_height = value("--src-height", "1080").parse::<c_int>()?;
    let width = value("--width", "1280").parse::<c_int>()?;
    let height = value("--height", "720").parse::<c_int>()?;
    let output = PathBuf::from(value("--output", "screen.jpg"));
    if width <= 0 || height <= 0 || source_width <= 0 || source_height <= 0 {
        return Err("invalid capture dimensions".into());
    }
    unsafe {
        let screen = GetDC(ptr::null_mut());
        if screen.is_null() {
            return Err("GetDC failed".into());
        }
        let source_dc = CreateCompatibleDC(screen);
        let target_dc = CreateCompatibleDC(screen);
        let source_bitmap = CreateCompatibleBitmap(screen, source_width, source_height);
        let target_bitmap = CreateCompatibleBitmap(screen, width, height);
        if source_dc.is_null()
            || target_dc.is_null()
            || source_bitmap.is_null()
            || target_bitmap.is_null()
        {
            if !source_bitmap.is_null() {
                DeleteObject(source_bitmap);
            }
            if !target_bitmap.is_null() {
                DeleteObject(target_bitmap);
            }
            if !source_dc.is_null() {
                DeleteDC(source_dc);
            }
            if !target_dc.is_null() {
                DeleteDC(target_dc);
            }
            ReleaseDC(ptr::null_mut(), screen);
            return Err("GDI capture allocation failed".into());
        }
        let old_source = SelectObject(source_dc, source_bitmap);
        let old_target = SelectObject(target_dc, target_bitmap);
        let captured = BitBlt(
            source_dc,
            0,
            0,
            source_width,
            source_height,
            screen,
            x,
            y,
            0x00CC0020 | 0x40000000,
        );
        // BitBlt does not include the hardware cursor, so composite it onto the
        // captured bitmap before scaling / JPEG encoding. CURSOR_SHOWING is 1
        // and DI_NORMAL is 3; ptScreenPos is in virtual-desktop coordinates,
        // the same space as the --x/--y capture origin.
        let mut cursor = CursorInfo {
            size: std::mem::size_of::<CursorInfo>() as u32,
            flags: 0,
            cursor: ptr::null_mut(),
            position: Point { x: 0, y: 0 },
        };
        let cursor_visible = GetCursorInfo(&mut cursor) != 0
            && (cursor.flags & 1) != 0
            && !cursor.cursor.is_null();
        if cursor_visible {
            let cursor_x = cursor.position.x - x;
            let cursor_y = cursor.position.y - y;
            if cursor_x >= 0
                && cursor_y >= 0
                && cursor_x < source_width
                && cursor_y < source_height
            {
                DrawIconEx(
                    source_dc,
                    cursor_x,
                    cursor_y,
                    cursor.cursor,
                    0,
                    0,
                    0,
                    ptr::null_mut(),
                    3,
                );
            }
        }
        let scaled = StretchBlt(
            target_dc,
            0,
            0,
            width,
            height,
            source_dc,
            0,
            0,
            source_width,
            source_height,
            0x00CC0020,
        );
        SelectObject(source_dc, old_source);
        SelectObject(target_dc, old_target);
        DeleteDC(source_dc);
        DeleteDC(target_dc);
        ReleaseDC(ptr::null_mut(), screen);
        if captured == 0 || scaled == 0 {
            DeleteObject(source_bitmap);
            DeleteObject(target_bitmap);
            return Err("GDI capture failed".into());
        }
        let mut token = 0usize;
        let input = StartupInput {
            version: 1,
            debug: ptr::null_mut(),
            suppress_thread: 0,
            suppress_codecs: 0,
        };
        if GdiplusStartup(&mut token, &input, ptr::null_mut()) != 0 {
            DeleteObject(source_bitmap);
            DeleteObject(target_bitmap);
            return Err("GDI+ startup failed".into());
        }
        let mut image = ptr::null_mut();
        let created = GdipCreateBitmapFromHBITMAP(target_bitmap, ptr::null_mut(), &mut image);
        let jpeg = Guid {
            data1: 0x557CF401,
            data2: 0x1A04,
            data3: 0x11D3,
            data4: [0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E],
        };
        let quality_guid = Guid {
            data1: 0x1D5BE4B5,
            data2: 0xFA4A,
            data3: 0x452D,
            data4: [0x9C, 0xDD, 0x5D, 0xB3, 0x51, 0x05, 0xE7, 0xEB],
        };
        let quality = 92u32;
        let parameter = EncoderParameter {
            guid: quality_guid,
            values: 1,
            kind: 4,
            value: &quality as *const u32 as *const c_void,
        };
        let parameters = EncoderParameters {
            count: 1,
            parameter: [parameter],
        };
        let wide: Vec<u16> = OsStr::new(&output)
            .encode_wide()
            .chain(std::iter::once(0))
            .collect();
        let saved = if created == 0 {
            GdipSaveImageToFile(image, wide.as_ptr(), &jpeg, &parameters)
        } else {
            -1
        };
        GdipDisposeImage(image);
        GdiplusShutdown(token);
        DeleteObject(source_bitmap);
        DeleteObject(target_bitmap);
        if created != 0 || saved != 0 {
            return Err(format!("GDI+ JPEG encoding failed: {created}/{saved}").into());
        }
    }
    println!("{}", output.display());
    Ok(())
}

#[cfg(not(windows))]
fn capture() -> Result<(), Box<dyn Error>> {
    Err("screen capture requires Windows".into())
}

#[cfg(test)]
mod tests {
    use super::{base64, forward_message, message_type, read_frame, sha1};
    use std::io::Write;
    use std::net::{TcpListener, TcpStream};

    fn raw_frame(final_frame: bool, opcode: u8, payload: &[u8]) -> Vec<u8> {
        let mut frame = vec![(if final_frame { 0x80 } else { 0 }) | opcode];
        let length = payload.len();
        if length <= 125 {
            frame.push(length as u8);
        } else if length <= 65_535 {
            frame.push(126);
            frame.extend((length as u16).to_be_bytes());
        } else {
            frame.push(127);
            frame.extend((length as u64).to_be_bytes());
        }
        frame.extend_from_slice(payload);
        frame
    }

    fn socket_pair() -> (TcpStream, TcpStream) {
        // (client writer, read_frame side reader)
        let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback listener");
        let address = listener.local_addr().expect("listener address");
        let client = TcpStream::connect(address).expect("connect loopback");
        let (server, _) = listener.accept().expect("accept loopback");
        (client, server)
    }

    #[test]
    fn base64_vectors() {
        assert_eq!(base64(b""), "");
        assert_eq!(base64(b"f"), "Zg==");
        assert_eq!(base64(b"fo"), "Zm8=");
        assert_eq!(base64(b"foo"), "Zm9v");
        assert_eq!(base64(b"foobar"), "Zm9vYmFy");
    }

    #[test]
    fn sha1_vector() {
        assert_eq!(base64(&sha1(b"abc")), "qZk+NkcGgWq6PiVxeFDCbJzQ2J0=");
    }

    #[test]
    fn json_type_reads_only_top_level_strings() {
        assert_eq!(
            message_type("{\"type\" : \"error\"}").as_deref(),
            Some("error")
        );
        assert_eq!(message_type("{\"type\":\"item\"}").as_deref(), Some("item"));
        assert_eq!(
            message_type(r#"{"\u0074ype":"err\u006fr"}"#).as_deref(),
            Some("error")
        );
        assert_eq!(message_type(r#"{"type":{"type":"error"}}"#), None);
    }

    #[test]
    fn dsh_transport_error_is_preserved_and_ends_stream() {
        let text = r#"{"streamId":"s","type":"error","error":{"error":"upstream failed","code":"session_expired"}}"#;
        let mut output = Vec::new();
        assert!(!forward_message(&mut output, "dsh", text).unwrap());
        assert_eq!(output, format!("{text}\n").into_bytes());
    }

    #[test]
    fn nested_error_and_error_like_string_do_not_end_dsh_stream() {
        let text = r#"{"streamId":"s","value":[{"type":"error","error":{"code":"item_failed","message":"recoverable"}},{"type":"text","text":"literal \"type\":\"error\", with } and ]"}],"type":"item"}"#;
        let mut output = Vec::new();
        assert!(forward_message(&mut output, "dsh", text).unwrap());
        assert_eq!(output, format!("{text}\n").into_bytes());
    }

    #[test]
    fn kimi_top_level_error_remains_a_normal_frame() {
        let text = r#"{"type":"error","error":{"code":"item_failed","message":"recoverable"}}"#;
        let mut output = Vec::new();
        assert!(forward_message(&mut output, "kimi", text).unwrap());
        assert_eq!(output, format!("{text}\n").into_bytes());
    }

    #[test]
    fn fragmented_text_message_is_reassembled() {
        let (mut writer, mut reader) = socket_pair();
        let mut bytes = Vec::new();
        bytes.extend(raw_frame(false, 0x1, b"hel"));
        bytes.extend(raw_frame(false, 0x0, b"lo "));
        bytes.extend(raw_frame(true, 0x0, b"world"));
        writer.write_all(&bytes).unwrap();
        let mut carry = Vec::new();
        let message = read_frame(&mut reader, &mut carry).unwrap();
        assert_eq!(message, Some(b"hello world".to_vec()));
    }

    #[test]
    fn new_data_frame_during_fragmented_message_is_rejected() {
        let (mut writer, mut reader) = socket_pair();
        let mut bytes = Vec::new();
        bytes.extend(raw_frame(false, 0x1, b"old-fragment"));
        bytes.extend(raw_frame(true, 0x1, b"new-message"));
        writer.write_all(&bytes).unwrap();
        let mut carry = Vec::new();
        let error = read_frame(&mut reader, &mut carry).unwrap_err();
        assert!(error.to_string().contains("fragmented"), "{error}");
    }

    #[test]
    fn fragmented_control_frames_and_oversize_control_payloads_are_rejected() {
        for (final_frame, opcode, payload) in [
            (false, 0x9u8, &b"ping"[..]),
            (false, 0x8u8, &b""[..]),
            (true, 0x9u8, &[b'x'; 126][..]),
            (true, 0xAu8, &[b'x'; 126][..]),
        ] {
            let (mut writer, mut reader) = socket_pair();
            writer
                .write_all(&raw_frame(final_frame, opcode, payload))
                .unwrap();
            let mut carry = Vec::new();
            let error = read_frame(&mut reader, &mut carry).unwrap_err();
            assert!(error.to_string().contains("control frame"), "{error}");
        }
    }

    #[test]
    fn short_final_ping_is_answered_with_pong() {
        use std::io::Read;
        let (mut writer, mut reader) = socket_pair();
        writer
            .set_read_timeout(Some(std::time::Duration::from_secs(3)))
            .unwrap();
        writer.write_all(&raw_frame(true, 0x9, b"hi")).unwrap();
        let handle = std::thread::spawn(move || {
            let mut carry = Vec::new();
            matches!(read_frame(&mut reader, &mut carry), Ok(None))
        });
        let mut pong = [0u8; 8];
        writer.read_exact(&mut pong).unwrap();
        // write_frame masks client frames: FIN|0xA, masked length 2, 4-byte
        // mask, then the masked "hi" payload.
        assert_eq!(&pong[..2], &[0x8A, 0x82]);
        assert_eq!(
            [pong[6] ^ pong[2], pong[7] ^ pong[3]],
            [b'h', b'i']
        );
        // The stream is still open: a close frame ends read_frame cleanly.
        writer.write_all(&raw_frame(true, 0x8, &[])).unwrap();
        assert!(handle.join().unwrap());
    }
}
