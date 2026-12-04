//! Межпроцессный zero-copy транспорт кадров между приложением `phone-camera.exe`
//! и COM/DirectShow провайдером виртуальной камеры `Phone camera` (`phone_camera_vcam.dll`).
//!
//! Использует именованную секцию разделяемой памяти (`Local\PhoneCameraSharedFrame_v1`)
//! с двойной буферизацией и атомарным переключением слотов без мьютексов на горячем пути,
//! а также Win32 Event (`Local\PhoneCameraFrameEvent_v1`) для синхронизации темпа кадров.

use serde::{Deserialize, Serialize};
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};

pub const VCAM_DEVICE_NAME: &str = "Phone camera";
pub const VCAM_CLSID_STR: &str = "{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}";
pub const SHARED_MAPPING_NAME: &str = "Local\\PhoneCameraSharedFrame_v1";
pub const SHARED_EVENT_NAME: &str = "Local\\PhoneCameraFrameEvent_v1";

pub const IPC_MAGIC: u64 = 0x5048_4F4E_4543_414D; // "PHONECAM"
pub const IPC_PROTOCOL_VERSION: u32 = 1;

/// Максимальный размер одного кадра в слоте (до 3840x2160 BGRA32 = 33 177 600 байт).
pub const MAX_SLOT_FRAME_BYTES: usize = 3840 * 2160 * 4;
pub const TOTAL_MAPPING_BYTES: usize =
    std::mem::size_of::<SharedStreamHeader>() + (2 * MAX_SLOT_FRAME_BYTES);

#[repr(u32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum VcamPixelFormat {
    /// Полупланарный 4:2:0 (Y + UV) — нативный формат для Discord (WebRTC), Chrome, Edge и MF.
    Nv12 = 1,
    /// Пакетный 4:2:2 (Y0 U0 Y1 V0) — универсальный формат DirectShow / Firefox / Zoom.
    Yuy2 = 2,
    /// 32-битный BGRA8 / RGB32 — резервный несжатый формат DirectShow.
    Bgra32 = 3,
}

impl VcamPixelFormat {
    pub const fn from_u32(v: u32) -> Option<Self> {
        match v {
            1 => Some(Self::Nv12),
            2 => Some(Self::Yuy2),
            3 => Some(Self::Bgra32),
            _ => None,
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            Self::Nv12 => "NV12",
            Self::Yuy2 => "YUY2",
            Self::Bgra32 => "RGB32",
        }
    }

    pub const fn expected_byte_len(self, width: u32, height: u32) -> usize {
        let w = width as usize;
        let h = height as usize;
        match self {
            Self::Nv12 => w * h + (w * h) / 2,
            Self::Yuy2 => w * h * 2,
            Self::Bgra32 => w * h * 4,
        }
    }
}

#[repr(C)]
#[derive(Debug, Clone, Copy, Default)]
pub struct FrameSlotMeta {
    pub width: u32,
    pub height: u32,
    pub stride: u32,
    pub payload_len: u32,
    pub pixel_format: u32,
    pub fps_num: u32,
    pub fps_den: u32,
    pub reserved: u32,
    pub timestamp_100ns: u64,
}

#[repr(C, align(64))]
pub struct SharedStreamHeader {
    pub magic: AtomicU64,
    pub protocol_version: AtomicU32,
    pub stream_running: AtomicU32,
    pub producer_heartbeat_ms: AtomicU64,
    pub active_consumers: AtomicU32,
    pub active_slot: AtomicU32,
    pub frame_seq: AtomicU64,
    pub frames_dropped: AtomicU64,
    pub slots: [FrameSlotMeta; 2],
}

impl SharedStreamHeader {
    pub fn init_in_place(&self) {
        self.protocol_version
            .store(IPC_PROTOCOL_VERSION, Ordering::Relaxed);
        self.stream_running.store(0, Ordering::Relaxed);
        self.active_slot.store(0, Ordering::Relaxed);
        self.frame_seq.store(0, Ordering::Relaxed);
        self.frames_dropped.store(0, Ordering::Relaxed);
        self.magic.store(IPC_MAGIC, Ordering::Release);
    }

    pub fn is_valid(&self) -> bool {
        self.magic.load(Ordering::Acquire) == IPC_MAGIC
            && self.protocol_version.load(Ordering::Relaxed) == IPC_PROTOCOL_VERSION
    }
}

/// Метрики, считываемые приложением из разделяемой памяти для панели диагностики.
#[derive(Debug, Clone, Copy, Default)]
pub struct IpcRuntimeMetrics {
    pub frame_seq: u64,
    pub frames_dropped: u64,
    pub active_consumers: u32,
    pub stream_running: bool,
}

#[cfg(windows)]
mod win_ipc {
    use super::*;
    use anyhow::{bail, Context, Result};
    use std::time::{SystemTime, UNIX_EPOCH};
    use windows::core::{PCWSTR, w};
    use windows::Win32::Foundation::{CloseHandle, HANDLE, INVALID_HANDLE_VALUE};
    use windows::Win32::System::Memory::{
        CreateFileMappingW, FILE_MAP_ALL_ACCESS, FILE_MAP_READ, MEMORY_MAPPED_VIEW_ADDRESS,
        MapViewOfFile, OpenFileMappingW, PAGE_READWRITE, UnmapViewOfFile,
    };
    use windows::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_READ, RegCloseKey, RegOpenKeyExW,
    };
    use windows::Win32::System::Threading::{
        CreateEventW, EVENT_MODIFY_STATE, OpenEventW, SYNCHRONIZATION_SYNCHRONIZE, SetEvent,
        WaitForSingleObject,
    };

    fn wide_null(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(std::iter::once(0)).collect()
    }

    fn now_unix_ms() -> u64 {
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0)
    }

    /// Проверяет, зарегистрирована ли виртуальная камера `Phone camera` в категории DirectShow.
    pub fn check_vcam_com_registered() -> bool {
        let subkey = wide_null(
            "SOFTWARE\\Classes\\CLSID\\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\\Instance\\{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}",
        );
        unsafe {
            for root in [HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER] {
                let mut hkey = HKEY::default();
                if RegOpenKeyExW(root, PCWSTR(subkey.as_ptr()), 0, KEY_READ, &mut hkey).is_ok() {
                    let _ = RegCloseKey(hkey);
                    return true;
                }
            }
        }
        false
    }

    pub struct SharedFramePublisher {
        mapping: HANDLE,
        view: MEMORY_MAPPED_VIEW_ADDRESS,
        frame_event: HANDLE,
    }

    unsafe impl Send for SharedFramePublisher {}
    unsafe impl Sync for SharedFramePublisher {}

    impl SharedFramePublisher {
        pub fn create() -> Result<Self> {
            let mapping_name = wide_null(SHARED_MAPPING_NAME);
            let event_name = wide_null(SHARED_EVENT_NAME);

            unsafe {
                let high = ((TOTAL_MAPPING_BYTES as u64) >> 32) as u32;
                let low = (TOTAL_MAPPING_BYTES as u64 & 0xFFFF_FFFF) as u32;
                let mapping = CreateFileMappingW(
                    INVALID_HANDLE_VALUE,
                    None,
                    PAGE_READWRITE,
                    high,
                    low,
                    PCWSTR(mapping_name.as_ptr()),
                )
                .context("CreateFileMappingW failed for Local\\PhoneCameraSharedFrame_v1")?;

                let view = MapViewOfFile(mapping, FILE_MAP_ALL_ACCESS, 0, 0, TOTAL_MAPPING_BYTES);
                if view.Value.is_null() {
                    let _ = CloseHandle(mapping);
                    bail!("MapViewOfFile returned NULL for SharedFramePublisher");
                }

                let frame_event =
                    CreateEventW(None, false, false, PCWSTR(event_name.as_ptr()))
                        .context("CreateEventW failed for Local\\PhoneCameraFrameEvent_v1")?;

                let header = &*(view.Value as *const SharedStreamHeader);
                if !header.is_valid() {
                    header.init_in_place();
                }
                header
                    .producer_heartbeat_ms
                    .store(now_unix_ms(), Ordering::Release);

                Ok(Self {
                    mapping,
                    view,
                    frame_event,
                })
            }
        }

        fn header(&self) -> &SharedStreamHeader {
            unsafe { &*(self.view.Value as *const SharedStreamHeader) }
        }

        fn slot_ptr_mut(&self, slot_idx: usize) -> *mut u8 {
            let base = self.view.Value as *mut u8;
            let offset =
                std::mem::size_of::<SharedStreamHeader>() + slot_idx * MAX_SLOT_FRAME_BYTES;
            unsafe { base.add(offset) }
        }

        pub fn set_running(&self, running: bool) {
            let h = self.header();
            h.stream_running
                .store(u32::from(running), Ordering::Release);
            h.producer_heartbeat_ms
                .store(now_unix_ms(), Ordering::Release);
        }

        pub fn publish_frame(
            &self,
            format: VcamPixelFormat,
            width: u32,
            height: u32,
            stride: u32,
            fps: u32,
            timestamp_100ns: u64,
            payload: &[u8],
        ) -> Result<u64> {
            let h = self.header();
            if payload.len() > MAX_SLOT_FRAME_BYTES {
                h.frames_dropped.fetch_add(1, Ordering::Relaxed);
                bail!(
                    "Frame payload ({} B) exceeds MAX_SLOT_FRAME_BYTES ({} B)",
                    payload.len(),
                    MAX_SLOT_FRAME_BYTES
                );
            }

            let current_slot = (h.active_slot.load(Ordering::Acquire) & 1) as usize;
            let next_slot = current_slot ^ 1;

            unsafe {
                let dst = self.slot_ptr_mut(next_slot);
                std::ptr::copy_nonoverlapping(payload.as_ptr(), dst, payload.len());

                let header_mut = &mut *(self.view.Value as *mut SharedStreamHeader);
                header_mut.slots[next_slot] = FrameSlotMeta {
                    width,
                    height,
                    stride,
                    payload_len: payload.len() as u32,
                    pixel_format: format as u32,
                    fps_num: fps.max(1),
                    fps_den: 1,
                    reserved: 0,
                    timestamp_100ns,
                };
            }

            h.active_slot.store(next_slot as u32, Ordering::Release);
            let seq = h.frame_seq.fetch_add(1, Ordering::AcqRel) + 1;
            h.stream_running.store(1, Ordering::Release);
            h.producer_heartbeat_ms
                .store(now_unix_ms(), Ordering::Release);

            unsafe {
                let _ = SetEvent(self.frame_event);
            }
            Ok(seq)
        }

        pub fn metrics(&self) -> IpcRuntimeMetrics {
            let h = self.header();
            IpcRuntimeMetrics {
                frame_seq: h.frame_seq.load(Ordering::Acquire),
                frames_dropped: h.frames_dropped.load(Ordering::Relaxed),
                active_consumers: h.active_consumers.load(Ordering::Relaxed),
                stream_running: h.stream_running.load(Ordering::Acquire) != 0,
            }
        }
    }

    impl Drop for SharedFramePublisher {
        fn drop(&mut self) {
            if !self.view.Value.is_null() {
                self.header().stream_running.store(0, Ordering::Release);
                unsafe {
                    let _ = UnmapViewOfFile(self.view);
                }
            }
            unsafe {
                if !self.frame_event.is_invalid() {
                    let _ = CloseHandle(self.frame_event);
                }
                if !self.mapping.is_invalid() {
                    let _ = CloseHandle(self.mapping);
                }
            }
        }
    }

    /// Клиент чтения кадров на стороне `phone_camera_vcam.dll` (внутри Discord / браузеров).
    pub struct SharedFrameSubscriber {
        mapping: HANDLE,
        view: MEMORY_MAPPED_VIEW_ADDRESS,
        frame_event: HANDLE,
    }

    unsafe impl Send for SharedFrameSubscriber {}
    unsafe impl Sync for SharedFrameSubscriber {}

    impl SharedFrameSubscriber {
        pub fn open() -> Result<Self> {
            let mapping_name = wide_null(SHARED_MAPPING_NAME);
            let event_name = wide_null(SHARED_EVENT_NAME);

            unsafe {
                let mapping = OpenFileMappingW(
                    FILE_MAP_ALL_ACCESS.0,
                    false,
                    PCWSTR(mapping_name.as_ptr()),
                )
                .or_else(|_| {
                    OpenFileMappingW(FILE_MAP_READ.0, false, PCWSTR(mapping_name.as_ptr()))
                })
                .context("OpenFileMappingW failed — host app phone-camera.exe is not publishing yet")?;

                let view = MapViewOfFile(mapping, FILE_MAP_ALL_ACCESS, 0, 0, TOTAL_MAPPING_BYTES);
                let view = if view.Value.is_null() {
                    MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, TOTAL_MAPPING_BYTES)
                } else {
                    view
                };
                if view.Value.is_null() {
                    let _ = CloseHandle(mapping);
                    bail!("MapViewOfFile failed in SharedFrameSubscriber");
                }

                let frame_event = OpenEventW(
                    SYNCHRONIZATION_SYNCHRONIZE | EVENT_MODIFY_STATE,
                    false,
                    PCWSTR(event_name.as_ptr()),
                )
                .unwrap_or(HANDLE::default());

                let header = &*(view.Value as *const SharedStreamHeader);
                if !header.is_valid() {
                    let _ = UnmapViewOfFile(view);
                    let _ = CloseHandle(mapping);
                    bail!("SharedStreamHeader magic mismatch");
                }
                header.active_consumers.fetch_add(1, Ordering::AcqRel);

                Ok(Self {
                    mapping,
                    view,
                    frame_event,
                })
            }
        }

        pub fn wait_for_next_frame(&self, timeout_ms: u32) {
            if !self.frame_event.is_invalid() && !self.frame_event.0.is_null() {
                unsafe {
                    let _ = WaitForSingleObject(self.frame_event, timeout_ms);
                }
            } else {
                std::thread::sleep(std::time::Duration::from_millis(timeout_ms as u64));
            }
        }

        pub fn read_latest(&self, dst: &mut [u8]) -> Option<(u64, FrameSlotMeta)> {
            let h = unsafe { &*(self.view.Value as *const SharedStreamHeader) };
            if !h.is_valid() || h.stream_running.load(Ordering::Acquire) == 0 {
                return None;
            }
            let heartbeat = h.producer_heartbeat_ms.load(Ordering::Acquire);
            if now_unix_ms().saturating_sub(heartbeat) > 3_000 {
                return None;
            }

            let seq = h.frame_seq.load(Ordering::Acquire);
            if seq == 0 {
                return None;
            }
            let slot = (h.active_slot.load(Ordering::Acquire) & 1) as usize;
            let meta = h.slots[slot];
            let len = (meta.payload_len as usize).min(MAX_SLOT_FRAME_BYTES);
            if len == 0 || dst.len() < len {
                return None;
            }

            let src = unsafe {
                (self.view.Value as *const u8)
                    .add(std::mem::size_of::<SharedStreamHeader>() + slot * MAX_SLOT_FRAME_BYTES)
            };
            unsafe {
                std::ptr::copy_nonoverlapping(src, dst.as_mut_ptr(), len);
            }
            let _ = w!("Phone camera");
            Some((seq, meta))
        }
    }

    impl Drop for SharedFrameSubscriber {
        fn drop(&mut self) {
            if !self.view.Value.is_null() {
                let h = unsafe { &*(self.view.Value as *const SharedStreamHeader) };
                if h.is_valid() {
                    let _ = h
                        .active_consumers
                        .fetch_update(Ordering::AcqRel, Ordering::Relaxed, |c| {
                            Some(c.saturating_sub(1))
                        });
                }
                unsafe {
                    let _ = UnmapViewOfFile(self.view);
                }
            }
            unsafe {
                if !self.frame_event.is_invalid() && !self.frame_event.0.is_null() {
                    let _ = CloseHandle(self.frame_event);
                }
                if !self.mapping.is_invalid() {
                    let _ = CloseHandle(self.mapping);
                }
            }
        }
    }
}

#[cfg(windows)]
pub use win_ipc::{SharedFramePublisher, SharedFrameSubscriber, check_vcam_com_registered};

#[cfg(not(windows))]
pub fn check_vcam_com_registered() -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pixel_format_sizes_are_exact() {
        assert_eq!(
            VcamPixelFormat::Nv12.expected_byte_len(1920, 1080),
            3_110_400
        );
        assert_eq!(
            VcamPixelFormat::Yuy2.expected_byte_len(1920, 1080),
            4_147_200
        );
        assert_eq!(
            VcamPixelFormat::Bgra32.expected_byte_len(1920, 1080),
            8_294_400
        );
    }
}
