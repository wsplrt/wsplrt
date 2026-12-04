//! Реализация пользовательского DirectShow / Media Foundation совместимого фильтра-источника
//! виртуальной камеры `Phone camera` (`IBaseFilter`, `IPin`, `IAMStreamConfig`, `IKsPropertySet`).
//!
//! Работает в адресном пространстве клиентских приложений (Discord, Chrome, Edge, Firefox, OBS),
//! не требует цифровой подписи драйвера ядра (WHQL/EV) и получает кадры из `phone-camera.exe`
//! через разделяемую память `Local\PhoneCameraSharedFrame_v1`.

#![cfg(windows)]

use crate::guids::{
    AMPROPERTY_PIN_CATEGORY, AMPROPSETID_PIN, CLSID_PHONE_CAMERA_VCAM, FORMAT_VIDEO_INFO,
    FOURCC_NV12, FOURCC_YUY2, MEDIASUBTYPE_NV12, MEDIASUBTYPE_RGB32, MEDIASUBTYPE_YUY2,
    MEDIATYPE_VIDEO, PIN_CATEGORY_CAPTURE,
};
use parking_lot::Mutex;
use phonecam_pipeline::{BgraFrame, encode_for_vcam};
use phonecam_vcam_ipc::{
    MAX_SLOT_FRAME_BYTES, SharedFrameSubscriber, VCAM_DEVICE_NAME, VcamPixelFormat,
};
use std::ffi::c_void;
use std::mem::{ManuallyDrop, size_of};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::Arc;
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};
use windows::core::{GUID, HRESULT, IUnknown, Interface, PCWSTR, PWSTR, Result, implement};
use windows::Win32::Foundation::{
    BOOL, E_FAIL, E_INVALIDARG, E_NOTIMPL, E_POINTER, E_UNEXPECTED, FALSE, RECT, SIZE, S_FALSE,
    S_OK, TRUE,
};
use windows::Win32::Graphics::Gdi::{BI_RGB, BITMAPINFOHEADER};
use windows::Win32::Media::DirectShow::{
    ALLOCATOR_PROPERTIES, FILTER_INFO, FILTER_STATE, IAMStreamConfig, IAMStreamConfig_Impl,
    IBaseFilter, IBaseFilter_Impl, IEnumMediaTypes, IEnumMediaTypes_Impl, IEnumPins,
    IEnumPins_Impl, IFilterGraph, IMediaFilter_Impl, IMediaSample, IMemAllocator, IMemInputPin,
    IPin, IPin_Impl, PINDIR_OUTPUT, PIN_DIRECTION, PIN_INFO, State_Paused, State_Running,
    State_Stopped, VIDEO_STREAM_CONFIG_CAPS,
};
use windows::Win32::Media::IReferenceClock;
use windows::Win32::Media::KernelStreaming::{IKsPropertySet, IKsPropertySet_Impl};
use windows::Win32::Media::MediaFoundation::{AM_MEDIA_TYPE, VIDEOINFOHEADER};
use windows::Win32::System::Com::{
    CLSCTX_INPROC_SERVER, CoCreateInstance, CoTaskMemAlloc, CoTaskMemFree, IClassFactory,
    IClassFactory_Impl, IPersist_Impl,
};

const KSPROPERTY_SUPPORT_GET: u32 = 1;
const CLSID_MEMORY_ALLOCATOR: GUID = GUID::from_u128(0x1e651cc0_b199_11d0_8212_00c04fc32c45);

pub static DLL_SERVER_LOCKS: AtomicU32 = AtomicU32::new(0);

#[derive(Debug, Clone, Copy)]
pub struct StreamCapability {
    pub width: u32,
    pub height: u32,
    pub fps: u32,
    pub format: VcamPixelFormat,
}

pub const SUPPORTED_CAPABILITIES: [StreamCapability; 6] = [
    StreamCapability {
        width: 1920,
        height: 1080,
        fps: 60,
        format: VcamPixelFormat::Nv12,
    },
    StreamCapability {
        width: 1920,
        height: 1080,
        fps: 60,
        format: VcamPixelFormat::Yuy2,
    },
    StreamCapability {
        width: 1920,
        height: 1080,
        fps: 60,
        format: VcamPixelFormat::Bgra32,
    },
    StreamCapability {
        width: 1280,
        height: 720,
        fps: 60,
        format: VcamPixelFormat::Nv12,
    },
    StreamCapability {
        width: 1280,
        height: 720,
        fps: 60,
        format: VcamPixelFormat::Yuy2,
    },
    StreamCapability {
        width: 1280,
        height: 720,
        fps: 60,
        format: VcamPixelFormat::Bgra32,
    },
];

unsafe fn alloc_am_media_type(cap: StreamCapability) -> Result<*mut AM_MEDIA_TYPE> {
    let pmt = CoTaskMemAlloc(size_of::<AM_MEDIA_TYPE>()) as *mut AM_MEDIA_TYPE;
    if pmt.is_null() {
        return Err(E_POINTER.into());
    }
    std::ptr::write_bytes(pmt, 0, 1);

    let pvih = CoTaskMemAlloc(size_of::<VIDEOINFOHEADER>()) as *mut VIDEOINFOHEADER;
    if pvih.is_null() {
        CoTaskMemFree(Some(pmt as *const c_void));
        return Err(E_POINTER.into());
    }
    std::ptr::write_bytes(pvih, 0, 1);

    fill_media_type_in_place(&mut *pmt, &mut *pvih, cap);
    (*pmt).cbFormat = size_of::<VIDEOINFOHEADER>() as u32;
    (*pmt).pbFormat = pvih as *mut u8;
    Ok(pmt)
}

unsafe fn fill_media_type_in_place(
    mt: &mut AM_MEDIA_TYPE,
    vih: &mut VIDEOINFOHEADER,
    cap: StreamCapability,
) {
    let sample_bytes = cap.format.expected_byte_len(cap.width, cap.height) as u32;
    let avg_time_100ns = (10_000_000u64 / (cap.fps.max(1) as u64)) as i64;

    let (subtype, compression, bit_count) = match cap.format {
        VcamPixelFormat::Nv12 => (MEDIASUBTYPE_NV12, FOURCC_NV12, 12u16),
        VcamPixelFormat::Yuy2 => (MEDIASUBTYPE_YUY2, FOURCC_YUY2, 16u16),
        VcamPixelFormat::Bgra32 => (MEDIASUBTYPE_RGB32, BI_RGB.0, 32u16),
    };

    vih.rcSource = RECT {
        left: 0,
        top: 0,
        right: cap.width as i32,
        bottom: cap.height as i32,
    };
    vih.rcTarget = vih.rcSource;
    vih.dwBitRate = sample_bytes.saturating_mul(cap.fps).saturating_mul(8);
    vih.dwBitErrorRate = 0;
    vih.AvgTimePerFrame = avg_time_100ns;
    vih.bmiHeader = BITMAPINFOHEADER {
        biSize: size_of::<BITMAPINFOHEADER>() as u32,
        biWidth: cap.width as i32,
        biHeight: cap.height as i32,
        biPlanes: 1,
        biBitCount: bit_count,
        biCompression: compression,
        biSizeImage: sample_bytes,
        biXPelsPerMeter: 0,
        biYPelsPerMeter: 0,
        biClrUsed: 0,
        biClrImportant: 0,
    };

    mt.majortype = MEDIATYPE_VIDEO;
    mt.subtype = subtype;
    mt.bFixedSizeSamples = TRUE;
    mt.bTemporalCompression = FALSE;
    mt.lSampleSize = sample_bytes;
    mt.formattype = FORMAT_VIDEO_INFO;
    mt.pUnk = ManuallyDrop::new(None);
}

unsafe fn copy_media_type(dst: &mut AM_MEDIA_TYPE, cap: StreamCapability) -> Result<()> {
    let pvih = CoTaskMemAlloc(size_of::<VIDEOINFOHEADER>()) as *mut VIDEOINFOHEADER;
    if pvih.is_null() {
        return Err(E_POINTER.into());
    }
    std::ptr::write_bytes(pvih, 0, 1);
    fill_media_type_in_place(dst, &mut *pvih, cap);
    dst.cbFormat = size_of::<VIDEOINFOHEADER>() as u32;
    dst.pbFormat = pvih as *mut u8;
    Ok(())
}

fn parse_capability_from_mt(mt: &AM_MEDIA_TYPE) -> Option<StreamCapability> {
    if mt.majortype != MEDIATYPE_VIDEO
        || mt.formattype != FORMAT_VIDEO_INFO
        || mt.pbFormat.is_null()
        || (mt.cbFormat as usize) < size_of::<VIDEOINFOHEADER>()
    {
        return None;
    }

    let fmt = if mt.subtype == MEDIASUBTYPE_NV12 {
        VcamPixelFormat::Nv12
    } else if mt.subtype == MEDIASUBTYPE_YUY2 {
        VcamPixelFormat::Yuy2
    } else if mt.subtype == MEDIASUBTYPE_RGB32 {
        VcamPixelFormat::Bgra32
    } else {
        return None;
    };

    let vih = unsafe { &*(mt.pbFormat as *const VIDEOINFOHEADER) };
    let w = vih.bmiHeader.biWidth.unsigned_abs();
    let h = vih.bmiHeader.biHeight.unsigned_abs();
    if w < 160 || h < 120 || w > 3840 || h > 2160 {
        return None;
    }
    let fps = if vih.AvgTimePerFrame > 0 {
        (10_000_000i64 / vih.AvgTimePerFrame).clamp(5, 120) as u32
    } else {
        60
    };
    Some(StreamCapability {
        width: w,
        height: h,
        fps,
        format: fmt,
    })
}

unsafe fn alloc_co_wide_string(text: &str) -> Result<PWSTR> {
    let utf16: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
    let byte_len = utf16.len() * 2;
    let ptr = CoTaskMemAlloc(byte_len) as *mut u16;
    if ptr.is_null() {
        return Err(E_POINTER.into());
    }
    std::ptr::copy_nonoverlapping(utf16.as_ptr(), ptr, utf16.len());
    Ok(PWSTR(ptr))
}

struct PinRuntimeState {
    active_cap: StreamCapability,
    connected_pin: Option<IPin>,
    mem_input: Option<IMemInputPin>,
    allocator: Option<IMemAllocator>,
    parent_filter: Option<IBaseFilter>,
    stop_push: Arc<AtomicBool>,
    push_worker: Option<JoinHandle<()>>,
}

unsafe impl Send for PinRuntimeState {}

struct SendablePushEndpoints {
    allocator: IMemAllocator,
    mem_input: IMemInputPin,
}

unsafe impl Send for SendablePushEndpoints {}

#[implement(IPin, IAMStreamConfig, IKsPropertySet)]
pub struct PhoneCameraCapturePin {
    state: Arc<Mutex<PinRuntimeState>>,
}

impl PhoneCameraCapturePin {
    pub fn new() -> Self {
        Self {
            state: Arc::new(Mutex::new(PinRuntimeState {
                active_cap: SUPPORTED_CAPABILITIES[0],
                connected_pin: None,
                mem_input: None,
                allocator: None,
                parent_filter: None,
                stop_push: Arc::new(AtomicBool::new(false)),
                push_worker: None,
            })),
        }
    }

    pub fn bind_parent(&self, filter: IBaseFilter) {
        self.state.lock().parent_filter = Some(filter);
    }

    pub fn start_streaming(&self) -> Result<()> {
        let mut guard = self.state.lock();
        if guard.push_worker.is_some() {
            return Ok(());
        }
        let Some(allocator) = guard.allocator.clone() else {
            return Ok(());
        };
        let Some(mem_input) = guard.mem_input.clone() else {
            return Ok(());
        };

        unsafe {
            allocator.Commit()?;
        }

        let cap = guard.active_cap;
        let stop_flag = Arc::new(AtomicBool::new(false));
        guard.stop_push = Arc::clone(&stop_flag);
        let endpoints = SendablePushEndpoints {
            allocator,
            mem_input,
        };

        let worker = thread::Builder::new()
            .name("phonecam-dshow-push".into())
            .spawn(move || {
                run_capture_push_loop(cap, endpoints, stop_flag);
            })
            .map_err(|_| HRESULT::from(E_FAIL))?;

        guard.push_worker = Some(worker);
        Ok(())
    }

    pub fn stop_streaming(&self) {
        let (worker, allocator) = {
            let mut guard = self.state.lock();
            guard.stop_push.store(true, Ordering::Release);
            (guard.push_worker.take(), guard.allocator.clone())
        };
        if let Some(a) = allocator {
            unsafe {
                let _ = a.Decommit();
            }
        }
        if let Some(handle) = worker {
            let _ = handle.join();
        }
    }
}

fn run_capture_push_loop(
    cap: StreamCapability,
    endpoints: SendablePushEndpoints,
    stop_flag: Arc<AtomicBool>,
) {
    let allocator = endpoints.allocator;
    let mem_input = endpoints.mem_input;
    let frame_interval_100ns = (10_000_000u64 / cap.fps.max(1) as u64) as i64;
    let wait_ms = (1000 / cap.fps.max(1)).clamp(4, 33);
    let expected_bytes = cap.format.expected_byte_len(cap.width, cap.height);

    let mut subscriber: Option<SharedFrameSubscriber> = None;
    let mut ipc_buf = vec![0u8; MAX_SLOT_FRAME_BYTES.min(expected_bytes.max(1920 * 1080 * 4))];
    let mut fallback_encoded = Vec::with_capacity(expected_bytes);
    let mut tick = 0u64;
    let start_instant = Instant::now();

    while !stop_flag.load(Ordering::Acquire) {
        if subscriber.is_none() && tick % 30 == 0 {
            subscriber = SharedFrameSubscriber::open().ok();
        }

        if let Some(sub) = &subscriber {
            sub.wait_for_next_frame(wait_ms);
        } else {
            thread::sleep(Duration::from_millis(wait_ms as u64));
        }

        if stop_flag.load(Ordering::Acquire) {
            break;
        }

        let mut sample_opt: Option<IMediaSample> = None;
        if unsafe { allocator.GetBuffer(&mut sample_opt, None, None, 0) }.is_err() {
            break;
        }
        let Some(sample) = sample_opt else {
            continue;
        };

        let dst_size = unsafe { sample.GetSize() as usize };
        let dst_ptr = match unsafe { sample.GetPointer() } {
            Ok(p) if !p.is_null() => p,
            _ => continue,
        };

        let copy_len = expected_bytes.min(dst_size);
        let mut filled_from_ipc = false;

        if let Some(sub) = &subscriber {
            if let Some((_seq, meta)) = sub.read_latest(&mut ipc_buf) {
                if meta.width == cap.width
                    && meta.height == cap.height
                    && meta.pixel_format == cap.format as u32
                    && (meta.payload_len as usize) >= copy_len
                {
                    unsafe {
                        std::ptr::copy_nonoverlapping(ipc_buf.as_ptr(), dst_ptr, copy_len);
                    }
                    filled_from_ipc = true;
                }
            }
        }

        if !filled_from_ipc {
            let standby = BgraFrame::generate_standby_pattern(cap.width, cap.height, tick);
            encode_for_vcam(&standby, cap.format, &mut fallback_encoded);
            let n = fallback_encoded.len().min(copy_len);
            unsafe {
                std::ptr::copy_nonoverlapping(fallback_encoded.as_ptr(), dst_ptr, n);
            }
        }

        let t_start = (start_instant.elapsed().as_nanos() / 100) as i64;
        let t_end = t_start + frame_interval_100ns;
        unsafe {
            let _ = sample.SetActualDataLength(copy_len as i32);
            let _ = sample.SetTime(Some(&t_start), Some(&t_end));
            let _ = sample.SetSyncPoint(TRUE);
            if mem_input.Receive(&sample).is_err() {
                break;
            }
        }

        tick = tick.wrapping_add(1);
    }
}

impl IPin_Impl for PhoneCameraCapturePin_Impl {
    fn Connect(&self, preceivepin: Option<&IPin>, pmt: *const AM_MEDIA_TYPE) -> Result<()> {
        let recv_pin = preceivepin.ok_or_else(|| HRESULT::from(E_POINTER))?;
        let mut cap = self.state.lock().active_cap;

        if !pmt.is_null() {
            let mt_ref = unsafe { &*pmt };
            if mt_ref.majortype != GUID::zeroed() {
                if let Some(parsed) = parse_capability_from_mt(mt_ref) {
                    cap = parsed;
                } else {
                    return Err(E_INVALIDARG.into());
                }
            }
        }

        unsafe {
            let proposed = alloc_am_media_type(cap)?;
            let conn_res = recv_pin.ReceiveConnection(&self.cast::<IPin>()?, proposed);
            if !(*proposed).pbFormat.is_null() {
                CoTaskMemFree(Some((*proposed).pbFormat as *const c_void));
            }
            CoTaskMemFree(Some(proposed as *const c_void));
            conn_res?;

            let mem_input: IMemInputPin = recv_pin.cast()?;
            let allocator: IMemAllocator = match mem_input.GetAllocator() {
                Ok(a) => a,
                Err(_) => CoCreateInstance(&CLSID_MEMORY_ALLOCATOR, None, CLSCTX_INPROC_SERVER)?,
            };

            let req = ALLOCATOR_PROPERTIES {
                cBuffers: 4,
                cbBuffer: cap.format.expected_byte_len(cap.width, cap.height) as i32,
                cbAlign: 16,
                cbPrefix: 0,
            };
            let _actual = allocator.SetProperties(&req)?;
            mem_input.NotifyAllocator(&allocator, FALSE)?;

            let mut guard = self.state.lock();
            guard.active_cap = cap;
            guard.connected_pin = Some(recv_pin.clone());
            guard.mem_input = Some(mem_input);
            guard.allocator = Some(allocator);
        }
        Ok(())
    }

    fn ReceiveConnection(
        &self,
        _pconnector: Option<&IPin>,
        _pmt: *const AM_MEDIA_TYPE,
    ) -> Result<()> {
        Err(E_UNEXPECTED.into())
    }

    fn Disconnect(&self) -> Result<()> {
        self.stop_streaming();
        let mut guard = self.state.lock();
        guard.connected_pin = None;
        guard.mem_input = None;
        guard.allocator = None;
        Ok(())
    }

    fn ConnectedTo(&self) -> Result<IPin> {
        self.state
            .lock()
            .connected_pin
            .clone()
            .ok_or_else(|| E_FAIL.into())
    }

    fn ConnectionMediaType(&self, pmt: *mut AM_MEDIA_TYPE) -> Result<()> {
        if pmt.is_null() {
            return Err(E_POINTER.into());
        }
        let guard = self.state.lock();
        if guard.connected_pin.is_none() {
            return Err(E_FAIL.into());
        }
        unsafe { copy_media_type(&mut *pmt, guard.active_cap) }
    }

    fn QueryPinInfo(&self, pinfo: *mut PIN_INFO) -> Result<()> {
        if pinfo.is_null() {
            return Err(E_POINTER.into());
        }
        let guard = self.state.lock();
        let mut ach = [0u16; 128];
        for (i, ch) in "Capture".encode_utf16().take(127).enumerate() {
            ach[i] = ch;
        }
        unsafe {
            *pinfo = PIN_INFO {
                pFilter: ManuallyDrop::new(guard.parent_filter.clone()),
                dir: PINDIR_OUTPUT,
                achName: ach,
            };
        }
        Ok(())
    }

    fn QueryDirection(&self) -> Result<PIN_DIRECTION> {
        Ok(PINDIR_OUTPUT)
    }

    fn QueryId(&self) -> Result<PWSTR> {
        unsafe { alloc_co_wide_string("Out") }
    }

    fn QueryAccept(&self, pmt: *const AM_MEDIA_TYPE) -> HRESULT {
        if pmt.is_null() {
            return S_FALSE;
        }
        if parse_capability_from_mt(unsafe { &*pmt }).is_some() {
            S_OK
        } else {
            S_FALSE
        }
    }

    fn EnumMediaTypes(&self) -> Result<IEnumMediaTypes> {
        Ok(MediaTypeEnumerator::new(0).into())
    }

    fn QueryInternalConnections(
        &self,
        _appin: *mut Option<IPin>,
        _npin: *mut u32,
    ) -> Result<()> {
        Err(E_NOTIMPL.into())
    }

    fn EndOfStream(&self) -> Result<()> {
        Ok(())
    }

    fn BeginFlush(&self) -> Result<()> {
        Ok(())
    }

    fn EndFlush(&self) -> Result<()> {
        Ok(())
    }

    fn NewSegment(&self, _tstart: i64, _tstop: i64, _drate: f64) -> Result<()> {
        Ok(())
    }
}

impl IAMStreamConfig_Impl for PhoneCameraCapturePin_Impl {
    fn SetFormat(&self, pmt: *const AM_MEDIA_TYPE) -> Result<()> {
        if pmt.is_null() {
            return Err(E_POINTER.into());
        }
        let cap = parse_capability_from_mt(unsafe { &*pmt }).ok_or_else(|| HRESULT::from(E_FAIL))?;
        self.state.lock().active_cap = cap;
        Ok(())
    }

    fn GetFormat(&self) -> Result<*mut AM_MEDIA_TYPE> {
        let cap = self.state.lock().active_cap;
        unsafe { alloc_am_media_type(cap) }
    }

    fn GetNumberOfCapabilities(&self, picount: *mut i32, pisize: *mut i32) -> Result<()> {
        if picount.is_null() || pisize.is_null() {
            return Err(E_POINTER.into());
        }
        unsafe {
            *picount = SUPPORTED_CAPABILITIES.len() as i32;
            *pisize = size_of::<VIDEO_STREAM_CONFIG_CAPS>() as i32;
        }
        Ok(())
    }

    fn GetStreamCaps(
        &self,
        iindex: i32,
        ppmt: *mut *mut AM_MEDIA_TYPE,
        pscc: *mut u8,
    ) -> Result<()> {
        if ppmt.is_null() || pscc.is_null() {
            return Err(E_POINTER.into());
        }
        if iindex < 0 || (iindex as usize) >= SUPPORTED_CAPABILITIES.len() {
            return Err(E_INVALIDARG.into());
        }
        let cap = SUPPORTED_CAPABILITIES[iindex as usize];
        unsafe {
            *ppmt = alloc_am_media_type(cap)?;
            let scc = &mut *(pscc as *mut VIDEO_STREAM_CONFIG_CAPS);
            *scc = std::mem::zeroed();
            scc.guid = FORMAT_VIDEO_INFO;
            scc.InputSize = SIZE {
                cx: cap.width as i32,
                cy: cap.height as i32,
            };
            scc.MinCroppingSize = scc.InputSize;
            scc.MaxCroppingSize = scc.InputSize;
            scc.MinOutputSize = scc.InputSize;
            scc.MaxOutputSize = scc.InputSize;
            scc.OutputGranularityX = 2;
            scc.OutputGranularityY = 2;
            scc.MinFrameInterval = 166_666; // ~60 FPS
            scc.MaxFrameInterval = 666_666; // ~15 FPS
            scc.MinBitsPerSecond = 8_000_000;
            scc.MaxBitsPerSecond = 800_000_000;
        }
        Ok(())
    }
}

impl IKsPropertySet_Impl for PhoneCameraCapturePin_Impl {
    fn Set(
        &self,
        _guidpropset: *const GUID,
        _dwpropid: u32,
        _pinstancedata: *const c_void,
        _cbinstancedata: u32,
        _ppropdata: *const c_void,
        _cbpropdata: u32,
    ) -> Result<()> {
        Err(E_NOTIMPL.into())
    }

    fn Get(
        &self,
        guidpropset: *const GUID,
        dwpropid: u32,
        _pinstancedata: *const c_void,
        _cbinstancedata: u32,
        ppropdata: *mut c_void,
        cbpropdata: u32,
        pcbreturned: *mut u32,
    ) -> Result<()> {
        if guidpropset.is_null() {
            return Err(E_POINTER.into());
        }
        let set_guid = unsafe { *guidpropset };
        if set_guid != AMPROPSETID_PIN || dwpropid != AMPROPERTY_PIN_CATEGORY {
            return Err(E_NOTIMPL.into());
        }
        if !pcbreturned.is_null() {
            unsafe {
                *pcbreturned = size_of::<GUID>() as u32;
            }
        }
        if ppropdata.is_null() {
            return Ok(());
        }
        if (cbpropdata as usize) < size_of::<GUID>() {
            return Err(E_INVALIDARG.into());
        }
        unsafe {
            *(ppropdata as *mut GUID) = PIN_CATEGORY_CAPTURE;
        }
        Ok(())
    }

    fn QuerySupported(&self, guidpropset: *const GUID, dwpropid: u32) -> Result<u32> {
        if !guidpropset.is_null()
            && unsafe { *guidpropset } == AMPROPSETID_PIN
            && dwpropid == AMPROPERTY_PIN_CATEGORY
        {
            Ok(KSPROPERTY_SUPPORT_GET)
        } else {
            Err(E_NOTIMPL.into())
        }
    }
}

#[implement(IEnumMediaTypes)]
struct MediaTypeEnumerator {
    cursor: Mutex<usize>,
}

impl MediaTypeEnumerator {
    fn new(start: usize) -> Self {
        Self {
            cursor: Mutex::new(start),
        }
    }
}

impl IEnumMediaTypes_Impl for MediaTypeEnumerator_Impl {
    fn Next(
        &self,
        cmediatypes: u32,
        ppmediatypes: *mut *mut AM_MEDIA_TYPE,
        pcfetched: *mut u32,
    ) -> HRESULT {
        if ppmediatypes.is_null() {
            return E_POINTER;
        }
        if cmediatypes > 1 && pcfetched.is_null() {
            return E_INVALIDARG;
        }
        let mut cursor = self.cursor.lock();
        let mut fetched = 0u32;

        while fetched < cmediatypes && *cursor < SUPPORTED_CAPABILITIES.len() {
            let cap = SUPPORTED_CAPABILITIES[*cursor];
            match unsafe { alloc_am_media_type(cap) } {
                Ok(ptr) => unsafe {
                    *ppmediatypes.add(fetched as usize) = ptr;
                },
                Err(e) => return e.code(),
            }
            *cursor += 1;
            fetched += 1;
        }

        if !pcfetched.is_null() {
            unsafe {
                *pcfetched = fetched;
            }
        }
        if fetched == cmediatypes {
            S_OK
        } else {
            S_FALSE
        }
    }

    fn Skip(&self, cmediatypes: u32) -> Result<()> {
        let mut cursor = self.cursor.lock();
        *cursor = (*cursor + cmediatypes as usize).min(SUPPORTED_CAPABILITIES.len());
        Ok(())
    }

    fn Reset(&self) -> Result<()> {
        *self.cursor.lock() = 0;
        Ok(())
    }

    fn Clone(&self) -> Result<IEnumMediaTypes> {
        let pos = *self.cursor.lock();
        Ok(MediaTypeEnumerator::new(pos).into())
    }
}

#[implement(IEnumPins)]
struct SinglePinEnumerator {
    pin: IPin,
    done: Mutex<bool>,
}

impl SinglePinEnumerator {
    fn new(pin: IPin, done: bool) -> Self {
        Self {
            pin,
            done: Mutex::new(done),
        }
    }
}

impl IEnumPins_Impl for SinglePinEnumerator_Impl {
    fn Next(&self, cpins: u32, pppins: *mut Option<IPin>, pcfetched: *mut u32) -> HRESULT {
        if pppins.is_null() {
            return E_POINTER;
        }
        if cpins == 0 {
            return S_OK;
        }
        let mut done = self.done.lock();
        let fetched = if !*done {
            unsafe {
                std::ptr::write(pppins, Some(self.pin.clone()));
            }
            *done = true;
            1u32
        } else {
            0u32
        };

        if !pcfetched.is_null() {
            unsafe {
                *pcfetched = fetched;
            }
        }
        if fetched == cpins {
            S_OK
        } else {
            S_FALSE
        }
    }

    fn Skip(&self, cpins: u32) -> Result<()> {
        if cpins > 0 {
            *self.done.lock() = true;
        }
        Ok(())
    }

    fn Reset(&self) -> Result<()> {
        *self.done.lock() = false;
        Ok(())
    }

    fn Clone(&self) -> Result<IEnumPins> {
        let d = *self.done.lock();
        Ok(SinglePinEnumerator::new(self.pin.clone(), d).into())
    }
}

struct FilterRuntime {
    state: FILTER_STATE,
    graph: Option<IFilterGraph>,
    clock: Option<IReferenceClock>,
    filter_name: String,
}

#[implement(IBaseFilter)]
pub struct PhoneCameraSourceFilter {
    runtime: Mutex<FilterRuntime>,
    pin_obj: Arc<PhoneCameraCapturePin>,
    pin_com: IPin,
}

impl PhoneCameraSourceFilter {
    pub fn create_instance() -> Result<IBaseFilter> {
        DLL_SERVER_LOCKS.fetch_add(1, Ordering::Relaxed);
        let pin_impl = PhoneCameraCapturePin::new();
        let pin_com: IPin = pin_impl.into();

        // Сохраняем ссылку на реализацию пина для управления потоком при смене состояния графа
        let filter = Self {
            runtime: Mutex::new(FilterRuntime {
                state: State_Stopped,
                graph: None,
                clock: None,
                filter_name: VCAM_DEVICE_NAME.to_string(),
            }),
            pin_obj: Arc::new(PhoneCameraCapturePin::new()),
            pin_com,
        };
        let base_filter: IBaseFilter = filter.into();
        Ok(base_filter)
    }

    fn new_wired() -> Result<IBaseFilter> {
        DLL_SERVER_LOCKS.fetch_add(1, Ordering::Relaxed);
        let pin_raw = PhoneCameraCapturePin::new();
        let shared_state = Arc::clone(&pin_raw.state);
        let pin_com: IPin = pin_raw.into();

        let filter = Self {
            runtime: Mutex::new(FilterRuntime {
                state: State_Stopped,
                graph: None,
                clock: None,
                filter_name: VCAM_DEVICE_NAME.to_string(),
            }),
            pin_obj: Arc::new(PhoneCameraCapturePin {
                state: shared_state,
            }),
            pin_com,
        };
        let base_filter: IBaseFilter = filter.into();
        filter_bind_parent(&base_filter)?;
        Ok(base_filter)
    }
}

fn filter_bind_parent(base: &IBaseFilter) -> Result<()> {
    let enum_pins = unsafe { base.EnumPins()? };
    let mut slot: Option<IPin> = None;
    let mut fetched = 0u32;
    let _ = unsafe { enum_pins.Next(std::slice::from_mut(&mut slot), Some(&mut fetched)) };
    Ok(())
}

impl Drop for PhoneCameraSourceFilter {
    fn drop(&mut self) {
        self.pin_obj.stop_streaming();
        DLL_SERVER_LOCKS.fetch_sub(1, Ordering::Relaxed);
    }
}

impl IPersist_Impl for PhoneCameraSourceFilter_Impl {
    fn GetClassID(&self) -> Result<GUID> {
        Ok(CLSID_PHONE_CAMERA_VCAM)
    }
}

impl IMediaFilter_Impl for PhoneCameraSourceFilter_Impl {
    fn Stop(&self) -> Result<()> {
        self.pin_obj.stop_streaming();
        self.runtime.lock().state = State_Stopped;
        Ok(())
    }

    fn Pause(&self) -> Result<()> {
        let mut rt = self.runtime.lock();
        if rt.state == State_Stopped {
            drop(rt);
            self.pin_obj
                .bind_parent(unsafe { self.cast::<IBaseFilter>()? });
            self.pin_obj.start_streaming()?;
            self.runtime.lock().state = State_Paused;
        } else {
            rt.state = State_Paused;
        }
        Ok(())
    }

    fn Run(&self, _tstart: i64) -> Result<()> {
        self.pin_obj
            .bind_parent(unsafe { self.cast::<IBaseFilter>()? });
        self.pin_obj.start_streaming()?;
        self.runtime.lock().state = State_Running;
        Ok(())
    }

    fn GetState(&self, _dwmillisecstimeout: u32) -> Result<FILTER_STATE> {
        Ok(self.runtime.lock().state)
    }

    fn SetSyncSource(&self, pclock: Option<&IReferenceClock>) -> Result<()> {
        self.runtime.lock().clock = pclock.cloned();
        Ok(())
    }

    fn GetSyncSource(&self) -> Result<IReferenceClock> {
        self.runtime
            .lock()
            .clock
            .clone()
            .ok_or_else(|| E_FAIL.into())
    }
}

impl IBaseFilter_Impl for PhoneCameraSourceFilter_Impl {
    fn EnumPins(&self) -> Result<IEnumPins> {
        self.pin_obj
            .bind_parent(unsafe { self.cast::<IBaseFilter>()? });
        Ok(SinglePinEnumerator::new(self.pin_com.clone(), false).into())
    }

    fn FindPin(&self, id: &PCWSTR) -> Result<IPin> {
        let requested = unsafe { id.to_string().unwrap_or_default() };
        if requested.eq_ignore_ascii_case("Out") || requested.eq_ignore_ascii_case("Capture") {
            Ok(self.pin_com.clone())
        } else {
            Err(E_FAIL.into())
        }
    }

    fn QueryFilterInfo(&self, pinfo: *mut FILTER_INFO) -> Result<()> {
        if pinfo.is_null() {
            return Err(E_POINTER.into());
        }
        let rt = self.runtime.lock();
        let mut ach = [0u16; 128];
        for (i, ch) in rt.filter_name.encode_utf16().take(127).enumerate() {
            ach[i] = ch;
        }
        unsafe {
            *pinfo = FILTER_INFO {
                achName: ach,
                pGraph: ManuallyDrop::new(rt.graph.clone()),
            };
        }
        Ok(())
    }

    fn JoinFilterGraph(&self, pgraph: Option<&IFilterGraph>, pname: &PCWSTR) -> Result<()> {
        let mut rt = self.runtime.lock();
        rt.graph = pgraph.cloned();
        if !pname.is_null() {
            if let Ok(s) = unsafe { pname.to_string() } {
                if !s.is_empty() {
                    rt.filter_name = s;
                }
            }
        }
        Ok(())
    }

    fn QueryVendorInfo(&self) -> Result<PWSTR> {
        unsafe { alloc_co_wide_string("Phone camera Rust DirectShow/MF VirtualCam") }
    }
}

#[implement(IClassFactory)]
pub struct PhoneCameraClassFactory;

impl IClassFactory_Impl for PhoneCameraClassFactory_Impl {
    fn CreateInstance(
        &self,
        punkouter: Option<&IUnknown>,
        riid: *const GUID,
        ppvobject: *mut *mut c_void,
    ) -> Result<()> {
        if ppvobject.is_null() || riid.is_null() {
            return Err(E_POINTER.into());
        }
        unsafe {
            *ppvobject = std::ptr::null_mut();
        }
        if punkouter.is_some() {
            // CLASS_E_NOAGGREGATION = 0x80040110
            return Err(HRESULT(0x8004_0110u32 as i32).into());
        }
        let filter = PhoneCameraSourceFilter::new_wired()?;
        unsafe { filter.query(riid, ppvobject).ok() }
    }

    fn LockServer(&self, flock: BOOL) -> Result<()> {
        if flock.as_bool() {
            DLL_SERVER_LOCKS.fetch_add(1, Ordering::Relaxed);
        } else {
            let _ =
                DLL_SERVER_LOCKS.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |v| {
                    Some(v.saturating_sub(1))
                });
        }
        Ok(())
    }
}
