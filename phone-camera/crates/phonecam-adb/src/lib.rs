//! Модуль захвата и стриминга видео с камеры Android-смартфона по протоколу ADB (USB / Wi-Fi TCP).

pub mod protocol;
pub mod scrcpy_cli;
pub mod session;

pub use protocol::{AdbDeviceInfo, AdbWireClient, encode_adb_command, parse_devices_long};
pub use session::{
    AdbCaptureConfig, AdbCaptureSession, CameraFacing, EncodedVideoChunk, TransportMode,
};
