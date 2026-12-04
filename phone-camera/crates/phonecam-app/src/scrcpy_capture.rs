//! Captures the visible client area of a scrcpy window as BGRA frames.
//! The external scrcpy window must remain visible on the desktop for GDI BitBlt capture.
use phonecam_pipeline::BgraFrame;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::Duration;
use windows::Win32::Foundation::{BOOL, HWND, LPARAM, POINT};
use windows::Win32::Graphics::Gdi::{
    BitBlt, ClientToScreen, CreateCompatibleDC, CreateDIBSection, DeleteDC, DeleteObject, GetDC,
    ReleaseDC, SelectObject, BITMAPINFO, BITMAPINFOHEADER, BI_RGB, DIB_RGB_COLORS, HGDIOBJ, SRCCOPY,
};
use windows::Win32::UI::WindowsAndMessaging::{
    EnumWindows, GetClientRect, GetWindowThreadProcessId, IsWindowVisible,
};

struct FindWindow {
    process_id: u32,
    hwnd: HWND,
}

unsafe extern "system" fn enum_window(hwnd: HWND, lparam: LPARAM) -> BOOL {
    let search = &mut *(lparam.0 as *mut FindWindow);
    if !IsWindowVisible(hwnd).as_bool() {
        return BOOL(1);
    }
    let mut pid = 0;
    GetWindowThreadProcessId(hwnd, Some(&mut pid as *mut u32));
    if pid == search.process_id {
        let mut rect = windows::Win32::Foundation::RECT::default();
        if GetClientRect(hwnd, &mut rect).is_ok() && rect.right - rect.left > 100 && rect.bottom - rect.top > 100 {
            search.hwnd = hwnd;
            return BOOL(0);
        }
    }
    BOOL(1)
}

fn find_process_window(process_id: u32) -> Option<HWND> {
    let mut search = FindWindow { process_id, hwnd: HWND::default() };
    unsafe {
        let _ = EnumWindows(Some(enum_window), LPARAM(&mut search as *mut _ as isize));
    }
    (search.hwnd != HWND::default()).then_some(search.hwnd)
}

fn capture_client(hwnd: HWND) -> Option<BgraFrame> {
    unsafe {
        let mut rect = windows::Win32::Foundation::RECT::default();
        GetClientRect(hwnd, &mut rect).ok()?;
        let width = (rect.right - rect.left).clamp(1, 4096) as u32;
        let height = (rect.bottom - rect.top).clamp(1, 4096) as u32;
        let mut origin = POINT { x: 0, y: 0 };
        if !ClientToScreen(hwnd, &mut origin).as_bool() {
            return None;
        }

        let screen_dc = GetDC(None);
        if screen_dc.is_invalid() { return None; }
        let memory_dc = CreateCompatibleDC(screen_dc);
        if memory_dc.is_invalid() {
            let _ = ReleaseDC(None, screen_dc);
            return None;
        }

        let mut info = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: width as i32,
                biHeight: -(height as i32), // top-down BGRA rows
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                biSizeImage: width.saturating_mul(height).saturating_mul(4),
                ..Default::default()
            },
            ..Default::default()
        };
        let mut bits = std::ptr::null_mut();
        let bitmap = match CreateDIBSection(screen_dc, &info, DIB_RGB_COLORS, &mut bits, None, 0) {
            Ok(bmp) => bmp,
            Err(_) => {
                let _ = DeleteDC(memory_dc);
                let _ = ReleaseDC(None, screen_dc);
                return None;
            }
        };
        let previous = SelectObject(memory_dc, HGDIOBJ(bitmap.0));
        let copied = BitBlt(memory_dc, 0, 0, width as i32, height as i32, screen_dc, origin.x, origin.y, SRCCOPY).is_ok();
        let frame = if copied && !bits.is_null() {
            let len = width as usize * height as usize * 4;
            let mut data = std::slice::from_raw_parts(bits as *const u8, len).to_vec();
            for pixel in data.chunks_exact_mut(4) { pixel[3] = 255; }
            Some(BgraFrame { width, height, data })
        } else {
            None
        };
        let _ = SelectObject(memory_dc, previous);
        let _ = DeleteObject(HGDIOBJ(bitmap.0));
        let _ = DeleteDC(memory_dc);
        let _ = ReleaseDC(None, screen_dc);
        frame
    }
}

pub fn spawn_capture_worker(
    process_id: u32,
    latest_frame: Arc<parking_lot::RwLock<Option<(Arc<BgraFrame>, std::time::Instant)>>>,
    stop: Arc<AtomicBool>,
) -> thread::JoinHandle<()> {
    thread::Builder::new()
        .name("phonecam-scrcpy-window-capture".into())
        .spawn(move || {
            let mut target = None;
            while !stop.load(Ordering::Acquire) {
                if target.is_none() {
                    target = find_process_window(process_id);
                }
                if let Some(hwnd) = target {
                    if let Some(frame) = capture_client(hwnd) {
                        *latest_frame.write() = Some((Arc::new(frame), std::time::Instant::now()));
                    } else {
                        target = None;
                    }
                }
                thread::sleep(Duration::from_millis(33));
            }
        })
        .expect("failed to spawn scrcpy window capture worker")
}
