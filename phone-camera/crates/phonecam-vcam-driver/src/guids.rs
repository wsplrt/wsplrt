//! Идентификаторы GUID для COM-сервера виртуальной камеры `Phone camera` и медиатипов DirectShow.

#[cfg(windows)]
use windows_core::GUID;

/// Уникальный CLSID фильтра виртуальной камеры `Phone camera`: `{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}`
#[cfg(windows)]
pub const CLSID_PHONE_CAMERA_VCAM: GUID = GUID::from_u128(0xe47b9c31_8a4d_4f1e_9b62_7d31c5a80f19);

/// Категория устройств видеозахвата DirectShow (`CLSID_VideoInputDeviceCategory`)
#[cfg(windows)]
pub const CLSID_VIDEO_INPUT_DEVICE_CATEGORY: GUID =
    GUID::from_u128(0x860bb310_5d01_11d0_bd3b_00a0c911ce86);

#[cfg(windows)]
pub const MEDIATYPE_VIDEO: GUID = GUID::from_u128(0x73646976_0000_0010_8000_00aa00389b71);

#[cfg(windows)]
pub const MEDIASUBTYPE_NV12: GUID = GUID::from_u128(0x3231564e_0000_0010_8000_00aa00389b71);

#[cfg(windows)]
pub const MEDIASUBTYPE_YUY2: GUID = GUID::from_u128(0x32595559_0000_0010_8000_00aa00389b71);

#[cfg(windows)]
pub const MEDIASUBTYPE_RGB32: GUID = GUID::from_u128(0xe436eb7e_524f_11ce_9f53_0020af0ba770);

#[cfg(windows)]
pub const FORMAT_VIDEO_INFO: GUID = GUID::from_u128(0x05589f80_c356_11ce_bf01_00aa0055595a);

/// Набор свойств пина `AMPROPSETID_Pin` (обязателен для Chromium WebRTC в Discord / Chrome / Edge)
#[cfg(windows)]
pub const AMPROPSETID_PIN: GUID = GUID::from_u128(0x9b00f101_1567_11d1_b3f1_00aa003761c5);

#[cfg(windows)]
pub const PIN_CATEGORY_CAPTURE: GUID = GUID::from_u128(0xfb6c4281_0353_11d1_905f_0000c0cc16ba);

pub const AMPROPERTY_PIN_CATEGORY: u32 = 0;

pub const FOURCC_NV12: u32 = u32::from_le_bytes(*b"NV12");
pub const FOURCC_YUY2: u32 = u32::from_le_bytes(*b"YUY2");
