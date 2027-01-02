// SPDX-License-Identifier: Apache-2.0
//! DXGI Desktop Duplication (Windows 8+) frame source.
//!
//! GDI `BitBlt` from the screen costs ~33 ms per 1920x1080 frame on some
//! machines (the copy runs through the GPU driver's readback path). Desktop
//! Duplication hands us the composed desktop image and a staging copy is
//! usually an order of magnitude faster, which is what lets the persistent
//! capture loop reach 60 fps.
//!
//! The module is deliberately dependency free: the few COM interfaces used
//! are called through hand-written vtables, matching the Windows SDK headers
//! (dxgi.h, dxgi1_2.h, d3d11.h). Every output intersecting the requested
//! rectangle is duplicated and composed into a caller-provided canvas
//! (top-down 32bpp BGRA, the same layout as a GDI DIB section).

use std::ffi::c_void;
use std::ptr;
use std::time::{Duration, Instant};

type Handle = *mut c_void;

#[repr(C)]
#[derive(Clone, Copy)]
struct Guid {
    data1: u32,
    data2: u16,
    data3: u16,
    data4: [u8; 8],
}

const IID_IDXGIFACTORY1: Guid = Guid {
    data1: 0x770AAE78,
    data2: 0xF26F,
    data3: 0x4DBA,
    data4: [0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87],
};
const IID_IDXGIOUTPUT1: Guid = Guid {
    data1: 0x00CDDEA8,
    data2: 0x939B,
    data3: 0x4B83,
    data4: [0xA3, 0x40, 0xA6, 0x85, 0x22, 0x66, 0x66, 0xCC],
};
const IID_ID3D11TEXTURE2D: Guid = Guid {
    data1: 0x6F15AAF2,
    data2: 0xD208,
    data3: 0x4E89,
    data4: [0x9A, 0xB4, 0x48, 0x95, 0x35, 0xD3, 0x4F, 0x9C],
};

const DXGI_ERROR_WAIT_TIMEOUT: i32 = 0x887A0027u32 as i32;
const DXGI_ERROR_ACCESS_LOST: i32 = 0x887A0026u32 as i32;
const DXGI_FORMAT_B8G8R8A8_UNORM: u32 = 87;
const D3D11_SDK_VERSION: u32 = 7;
const D3D11_DRIVER_TYPE_UNKNOWN: u32 = 0;
const D3D11_USAGE_STAGING: u32 = 3;
const D3D11_CPU_ACCESS_READ: u32 = 0x20000;
const D3D11_MAP_READ: u32 = 1;
const DXGI_MODE_ROTATION_IDENTITY: u32 = 1;

#[repr(C)]
#[derive(Clone, Copy, Default, Debug)]
struct Rect {
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
}

#[repr(C)]
struct OutputDesc {
    device_name: [u16; 32],
    desktop: Rect,
    attached: i32,
    rotation: u32,
    monitor: Handle,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct ModeDesc {
    width: u32,
    height: u32,
    refresh_num: u32,
    refresh_den: u32,
    format: u32,
    scanline_ordering: u32,
    scaling: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct OutputDuplDesc {
    mode: ModeDesc,
    rotation: u32,
    in_system_memory: i32,
}

#[repr(C)]
struct FrameInfo {
    last_present: i64,
    last_mouse: i64,
    accumulated: u32,
    rects_coalesced: i32,
    protected_masked: i32,
    pointer_x: i32,
    pointer_y: i32,
    pointer_visible: i32,
    metadata_size: u32,
    pointer_shape_size: u32,
}

#[repr(C)]
struct Mapped {
    data: *mut c_void,
    row_pitch: u32,
    depth_pitch: u32,
}

#[repr(C)]
struct Texture2dDesc {
    width: u32,
    height: u32,
    mip_levels: u32,
    array_size: u32,
    format: u32,
    sample_count: u32,
    sample_quality: u32,
    usage: u32,
    bind_flags: u32,
    cpu_access: u32,
    misc_flags: u32,
}

#[link(name = "dxgi")]
extern "system" {
    fn CreateDXGIFactory1(riid: *const Guid, factory: *mut *mut c_void) -> i32;
}

#[link(name = "d3d11")]
extern "system" {
    fn D3D11CreateDevice(
        adapter: *mut c_void,
        driver_type: u32,
        software: Handle,
        flags: u32,
        feature_levels: *const u32,
        feature_level_count: u32,
        sdk_version: u32,
        device: *mut *mut c_void,
        feature_level: *mut u32,
        context: *mut *mut c_void,
    ) -> i32;
}

type ReleaseFn = unsafe extern "system" fn(*mut c_void) -> u32;
type QueryInterfaceFn =
    unsafe extern "system" fn(*mut c_void, *const Guid, *mut *mut c_void) -> i32;
type EnumAdapters1Fn = unsafe extern "system" fn(*mut c_void, u32, *mut *mut c_void) -> i32;
type EnumOutputsFn = unsafe extern "system" fn(*mut c_void, u32, *mut *mut c_void) -> i32;
type GetOutputDescFn = unsafe extern "system" fn(*mut c_void, *mut OutputDesc) -> i32;
type DuplicateOutputFn =
    unsafe extern "system" fn(*mut c_void, *mut c_void, *mut *mut c_void) -> i32;
type GetDuplDescFn = unsafe extern "system" fn(*mut c_void, *mut OutputDuplDesc);
type AcquireNextFrameFn = unsafe extern "system" fn(
    *mut c_void,
    u32,
    *mut FrameInfo,
    *mut *mut c_void,
) -> i32;
type ReleaseFrameFn = unsafe extern "system" fn(*mut c_void) -> i32;
type CreateTexture2dFn = unsafe extern "system" fn(
    *mut c_void,
    *const Texture2dDesc,
    *const c_void,
    *mut *mut c_void,
) -> i32;
type CopyResourceFn = unsafe extern "system" fn(*mut c_void, *mut c_void, *mut c_void);
type MapFn = unsafe extern "system" fn(
    *mut c_void,
    *mut c_void,
    u32,
    u32,
    u32,
    *mut Mapped,
) -> i32;
type UnmapFn = unsafe extern "system" fn(*mut c_void, *mut c_void, u32);

macro_rules! call {
    ($object:expr, $index:expr, $signature:ty) => {{
        let table = *($object as *const *const *const c_void);
        let function: $signature = std::mem::transmute(*table.add($index));
        function
    }};
}

unsafe fn release(object: *mut c_void) {
    if !object.is_null() {
        call!(object, 2, ReleaseFn)(object);
    }
}

unsafe fn query_interface(object: *mut c_void, iid: &Guid, output: *mut *mut c_void) -> i32 {
    call!(object, 0, QueryInterfaceFn)(object, iid, output)
}

struct Output {
    duplication: *mut c_void,
    staging: *mut c_void,
    context: *mut c_void,
    device: *mut c_void,
    rect: Rect,
    has_hash: bool,
    hash: u64,
}

/// Result of one poll: `fresh` when the desktop presented a new image,
/// `changed` when the pixels (before the cursor is drawn) actually differ from
/// the previous poll for the same output.
#[derive(Clone, Copy)]
pub struct Poll {
    pub fresh: bool,
    pub changed: bool,
}

pub struct DesktopDuplication {
    outputs: Vec<Output>,
    capture: Rect,
    cursor: usize,
    use_crc: bool,
}

const FNV_OFFSET: u64 = 0xcbf29ce484222325;
const FNV_PRIME: u64 = 0x100000001b3;
const CRC_INIT: u64 = 0xFFFF_FFFF;

/// Hash a rectangular region of BGRA rows. SSE4.2's CRC32 has a 3-cycle
/// latency, so four independent lanes are run in parallel to reach its
/// throughput; the portable fallback is FNV-1a.
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "sse4.2")]
unsafe fn hash_region_crc(
    base: *const u8,
    stride: usize,
    row_start: usize,
    col_offset: usize,
    rows: usize,
    width: usize,
) -> u64 {
    use std::arch::x86_64::{_mm_crc32_u32, _mm_crc32_u64, _mm_crc32_u8};
    let mut a = CRC_INIT;
    let mut b = CRC_INIT;
    let mut c = CRC_INIT;
    let mut d = CRC_INIT;
    for row in 0..rows {
        let row_ptr = base.add((row_start + row) * stride + col_offset);
        let mut offset = 0usize;
        while offset + 32 <= width {
            a = _mm_crc32_u64(a, ptr::read_unaligned(row_ptr.add(offset) as *const u64));
            b = _mm_crc32_u64(b, ptr::read_unaligned(row_ptr.add(offset + 8) as *const u64));
            c = _mm_crc32_u64(c, ptr::read_unaligned(row_ptr.add(offset + 16) as *const u64));
            d = _mm_crc32_u64(d, ptr::read_unaligned(row_ptr.add(offset + 24) as *const u64));
            offset += 32;
        }
        while offset + 8 <= width {
            a = _mm_crc32_u64(a, ptr::read_unaligned(row_ptr.add(offset) as *const u64));
            offset += 8;
        }
        if offset + 4 <= width {
            a = _mm_crc32_u32(a as u32, ptr::read_unaligned(row_ptr.add(offset) as *const u32)) as u64;
            offset += 4;
        }
        while offset < width {
            a = _mm_crc32_u8(a as u32, *row_ptr.add(offset)) as u64;
            offset += 1;
        }
    }
    (a.rotate_left(17) ^ b.rotate_left(9) ^ c.rotate_left(5) ^ d) | 1
}

unsafe fn hash_region_fnv(
    base: *const u8,
    stride: usize,
    row_start: usize,
    col_offset: usize,
    rows: usize,
    width: usize,
) -> u64 {
    let mut hash = FNV_OFFSET;
    for row in 0..rows {
        let row_ptr = base.add((row_start + row) * stride + col_offset);
        let mut offset = 0usize;
        while offset + 8 <= width {
            let word = ptr::read_unaligned(row_ptr.add(offset) as *const u64);
            hash = (hash ^ word).wrapping_mul(FNV_PRIME);
            offset += 8;
        }
        while offset < width {
            hash = (hash ^ *row_ptr.add(offset) as u64).wrapping_mul(FNV_PRIME);
            offset += 1;
        }
    }
    hash | 1
}

fn intersect(a: Rect, b: Rect) -> Option<Rect> {
    let left = a.left.max(b.left);
    let top = a.top.max(b.top);
    let right = a.right.min(b.right);
    let bottom = a.bottom.min(b.bottom);
    if left < right && top < bottom {
        Some(Rect {
            left,
            top,
            right,
            bottom,
        })
    } else {
        None
    }
}

impl DesktopDuplication {
    /// Duplicate every active output intersecting the capture rectangle.
    pub fn new(x: i32, y: i32, width: i32, height: i32) -> Result<DesktopDuplication, String> {
        if width <= 0 || height <= 0 {
            return Err("invalid duplication rectangle".into());
        }
        let capture = Rect {
            left: x,
            top: y,
            right: x + width,
            bottom: y + height,
        };
        unsafe {
            let mut factory: *mut c_void = ptr::null_mut();
            let status = CreateDXGIFactory1(&IID_IDXGIFACTORY1, &mut factory);
            if status < 0 || factory.is_null() {
                return Err(format!("CreateDXGIFactory1 failed: 0x{:08X}", status as u32));
            }
            let mut outputs: Vec<Output> = Vec::new();
            let mut adapter_index = 0u32;
            loop {
                let mut adapter: *mut c_void = ptr::null_mut();
                let status = call!(factory, 12, EnumAdapters1Fn)(factory, adapter_index, &mut adapter);
                if status < 0 || adapter.is_null() {
                    break;
                }
                adapter_index += 1;
                let mut output_index = 0u32;
                loop {
                    let mut output: *mut c_void = ptr::null_mut();
                    let status = call!(adapter, 7, EnumOutputsFn)(adapter, output_index, &mut output);
                    if status < 0 || output.is_null() {
                        break;
                    }
                    output_index += 1;
                    let mut description: OutputDesc = std::mem::zeroed();
                    if call!(output, 7, GetOutputDescFn)(output, &mut description) < 0
                        || description.attached == 0
                        || intersect(description.desktop, capture).is_none()
                    {
                        release(output);
                        continue;
                    }
                    let mut output1: *mut c_void = ptr::null_mut();
                    let status = query_interface(output, &IID_IDXGIOUTPUT1, &mut output1);
                    release(output);
                    if status < 0 || output1.is_null() {
                        continue;
                    }
                    let mut device: *mut c_void = ptr::null_mut();
                    let mut context: *mut c_void = ptr::null_mut();
                    let mut level: u32 = 0;
                    let status = D3D11CreateDevice(
                        adapter,
                        D3D11_DRIVER_TYPE_UNKNOWN,
                        ptr::null_mut(),
                        0,
                        ptr::null(),
                        0,
                        D3D11_SDK_VERSION,
                        &mut device,
                        &mut level,
                        &mut context,
                    );
                    if status < 0 || device.is_null() || context.is_null() {
                        release(context);
                        release(device);
                        release(output1);
                        continue;
                    }
                    let mut duplication: *mut c_void = ptr::null_mut();
                    let status =
                        call!(output1, 22, DuplicateOutputFn)(output1, device, &mut duplication);
                    release(output1);
                    if status < 0 || duplication.is_null() {
                        release(context);
                        release(device);
                        continue;
                    }
                    let mut dupl_desc: OutputDuplDesc = std::mem::zeroed();
                    call!(duplication, 7, GetDuplDescFn)(duplication, &mut dupl_desc);
                    if dupl_desc.rotation != DXGI_MODE_ROTATION_IDENTITY
                        || dupl_desc.mode.width == 0
                        || dupl_desc.mode.height == 0
                    {
                        release(duplication);
                        release(context);
                        release(device);
                        continue;
                    }
                    let texture_desc = Texture2dDesc {
                        width: dupl_desc.mode.width,
                        height: dupl_desc.mode.height,
                        mip_levels: 1,
                        array_size: 1,
                        format: DXGI_FORMAT_B8G8R8A8_UNORM,
                        sample_count: 1,
                        sample_quality: 0,
                        usage: D3D11_USAGE_STAGING,
                        bind_flags: 0,
                        cpu_access: D3D11_CPU_ACCESS_READ,
                        misc_flags: 0,
                    };
                    let mut staging: *mut c_void = ptr::null_mut();
                    let status = call!(device, 5, CreateTexture2dFn)(
                        device,
                        &texture_desc,
                        ptr::null(),
                        &mut staging,
                    );
                    if status < 0 || staging.is_null() {
                        release(duplication);
                        release(context);
                        release(device);
                        continue;
                    }
                    outputs.push(Output {
                        duplication,
                        staging,
                        context,
                        device,
                        rect: description.desktop,
                        has_hash: false,
                        hash: 0,
                    });
                }
                release(adapter);
            }
            release(factory);
            if outputs.is_empty() {
                return Err("no desktop duplication output for the capture rectangle".into());
            }
            Ok(DesktopDuplication {
                outputs,
                capture,
                cursor: 0,
                use_crc: cfg!(target_arch = "x86_64")
                    && std::is_x86_feature_detected!("sse4.2"),
            })
        }
    }

    /// Block up to `timeout_ms` for a new desktop image on any output, copy
    /// the newly presented pixels into `canvas` and return whether anything
    /// was updated. `canvas` is top-down 32bpp BGRA with `stride` bytes/row.
    pub fn poll(
        &mut self,
        canvas: *mut u8,
        stride: usize,
        timeout_ms: u32,
    ) -> Result<Poll, String> {
        unsafe {
            let deadline = Instant::now() + Duration::from_millis(timeout_ms as u64);
            let count = self.outputs.len();
            let mut updated = false;
            let mut changed = false;
            for offset in 0..count {
                let index = (self.cursor + offset) % count;
                let timeout = if updated {
                    0
                } else {
                    let remaining = deadline.saturating_duration_since(Instant::now());
                    remaining.as_millis().min(60) as u32
                };
                let output = &mut self.outputs[index];
                let mut info: FrameInfo = std::mem::zeroed();
                let mut resource: *mut c_void = ptr::null_mut();
                let status = call!(output.duplication, 8, AcquireNextFrameFn)(
                    output.duplication,
                    timeout,
                    &mut info,
                    &mut resource,
                );
                if status == DXGI_ERROR_WAIT_TIMEOUT {
                    continue;
                }
                if status < 0 {
                    release(resource);
                    let code = status as u32;
                    if status == DXGI_ERROR_ACCESS_LOST {
                        return Err("desktop duplication access lost".into());
                    }
                    return Err(format!("AcquireNextFrame failed: 0x{code:08X}"));
                }
                if resource.is_null() {
                    let _ = call!(output.duplication, 14, ReleaseFrameFn)(output.duplication);
                    continue;
                }
                // AcquireNextFrame hands back an IDXGIResource; the D3D11
                // texture interface has to be queried explicitly before the
                // pointer can be used with CopyResource.
                let mut texture: *mut c_void = ptr::null_mut();
                let status = query_interface(resource, &IID_ID3D11TEXTURE2D, &mut texture);
                release(resource);
                if status < 0 || texture.is_null() {
                    let _ = call!(output.duplication, 14, ReleaseFrameFn)(output.duplication);
                    continue;
                }
                call!(output.context, 47, CopyResourceFn)(
                    output.context,
                    output.staging,
                    texture,
                );
                release(texture);
                let mut mapped: Mapped = std::mem::zeroed();
                let map_status = call!(output.context, 14, MapFn)(
                    output.context,
                    output.staging,
                    0,
                    D3D11_MAP_READ,
                    0,
                    &mut mapped,
                );
                if map_status < 0 || mapped.data.is_null() {
                    let _ = call!(output.duplication, 14, ReleaseFrameFn)(output.duplication);
                    return Err(format!("ID3D11DeviceContext::Map failed: 0x{:08X}", map_status as u32));
                }
                if let Some(area) = intersect(output.rect, self.capture) {
                    let width = (area.right - area.left) as usize * 4;
                    let rows = (area.bottom - area.top) as usize;
                    let row_start = (area.top - output.rect.top) as usize;
                    let col_offset = (area.left - output.rect.left) as usize * 4;
                    let staging = mapped.data as *const u8;
                    let pitch = mapped.row_pitch as usize;
                    let hash = if self.use_crc {
                        #[cfg(target_arch = "x86_64")]
                        {
                            hash_region_crc(staging, pitch, row_start, col_offset, rows, width)
                        }
                        #[cfg(not(target_arch = "x86_64"))]
                        {
                            hash_region_fnv(staging, pitch, row_start, col_offset, rows, width)
                        }
                    } else {
                        hash_region_fnv(staging, pitch, row_start, col_offset, rows, width)
                    };
                    // DWM keeps presenting frames even when the desktop is
                    // static. Only refresh the canvas when the pixels really
                    // changed; the caller then reuses its cached JPEG.
                    if !output.has_hash || output.hash != hash {
                        changed = true;
                        for row in area.top..area.bottom {
                            let source_row = (row - output.rect.top) as usize;
                            let source = staging
                                .add(source_row * pitch)
                                .add((area.left - output.rect.left) as usize * 4);
                            let target = canvas
                                .add((row - self.capture.top) as usize * stride)
                                .add((area.left - self.capture.left) as usize * 4);
                            ptr::copy_nonoverlapping(source, target, width);
                        }
                    }
                    output.has_hash = true;
                    output.hash = hash;
                }
                call!(output.context, 15, UnmapFn)(output.context, output.staging, 0);
                let _ = call!(output.duplication, 14, ReleaseFrameFn)(output.duplication);
                updated = true;
            }
            if updated {
                self.cursor = (self.cursor + 1) % count;
            }
            Ok(Poll {
                fresh: updated,
                changed,
            })
        }
    }
}

impl Drop for DesktopDuplication {
    fn drop(&mut self) {
        unsafe {
            for output in self.outputs.drain(..) {
                release(output.staging);
                release(output.duplication);
                release(output.context);
                release(output.device);
            }
        }
    }
}
