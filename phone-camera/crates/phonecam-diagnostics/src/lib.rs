//! Подсистема диагностики, телеметрии и встроенной консоли событий `Phone camera`.
//!
//! Обеспечивает потокобезопасный сбор метрик в реальном времени от всех модулей:
//! - статус ADB-сервера (`127.0.0.1:5037`), подключённого смартфона, портов проброса и ошибок;
//! - статус COM/DirectShow драйвера виртуальной камеры `Phone camera` и счётчиков кадров;
//! - кольцевой журнал событий с фильтрацией по уровню важности, подсистеме и текстовому поиску.

use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;
use std::sync::Arc;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub enum LogLevel {
    Trace = 0,
    Info = 1,
    Warn = 2,
    Error = 3,
}

impl LogLevel {
    pub const fn tag(self) -> &'static str {
        match self {
            Self::Trace => "TRC",
            Self::Info => "INF",
            Self::Warn => "WRN",
            Self::Error => "ERR",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Subsystem {
    Adb,
    Decoder,
    Pipeline,
    VirtualCam,
    Direct2dUi,
}

impl Subsystem {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Adb => "ADB",
            Self::Decoder => "DEC",
            Self::Pipeline => "OBS",
            Self::VirtualCam => "VCAM",
            Self::Direct2dUi => "D2D",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LogEntry {
    pub seq: u64,
    pub unix_millis: u64,
    pub timestamp_hms: String,
    pub level: LogLevel,
    pub subsystem: Subsystem,
    pub message: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum AdbServerState {
    Disconnected,
    Probing,
    Online,
    Error,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum AdbTransportKind {
    None,
    Usb,
    TcpWifi,
}

impl AdbTransportKind {
    pub const fn label(self) -> &'static str {
        match self {
            Self::None => "—",
            Self::Usb => "USB",
            Self::TcpWifi => "Wi-Fi/TCP",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AdbStatusSnapshot {
    pub server_state: AdbServerState,
    pub server_addr: String,
    pub server_version: Option<u32>,
    pub device_serial: Option<String>,
    pub device_model: Option<String>,
    pub transport: AdbTransportKind,
    pub local_forward_port: u16,
    pub session_active: bool,
    pub stream_resolution: (u32, u32),
    pub measured_fps: f32,
    pub bitrate_kbps: u32,
    pub reconnect_attempts: u32,
    pub last_error: Option<String>,
}

impl Default for AdbStatusSnapshot {
    fn default() -> Self {
        Self {
            server_state: AdbServerState::Disconnected,
            server_addr: "127.0.0.1:5037".to_string(),
            server_version: None,
            device_serial: None,
            device_model: None,
            transport: AdbTransportKind::None,
            local_forward_port: 27183,
            session_active: false,
            stream_resolution: (1920, 1080),
            measured_fps: 0.0,
            bitrate_kbps: 0,
            reconnect_attempts: 0,
            last_error: None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VirtualCamStatusSnapshot {
    pub device_name: String,
    pub clsid: String,
    pub com_registered: bool,
    pub ipc_mapping_open: bool,
    pub stream_running: bool,
    pub active_consumers: u32,
    pub pixel_format: String,
    pub resolution: (u32, u32),
    pub target_fps: u32,
    pub frames_transmitted: u64,
    pub frames_dropped: u64,
    pub last_frame_latency_us: u64,
}

impl Default for VirtualCamStatusSnapshot {
    fn default() -> Self {
        Self {
            device_name: "Phone camera".to_string(),
            clsid: "{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}".to_string(),
            com_registered: false,
            ipc_mapping_open: false,
            stream_running: false,
            active_consumers: 0,
            pixel_format: "NV12".to_string(),
            resolution: (1920, 1080),
            target_fps: 60,
            frames_transmitted: 0,
            frames_dropped: 0,
            last_frame_latency_us: 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConsoleFilter {
    pub min_level: LogLevel,
    pub show_adb: bool,
    pub show_decoder: bool,
    pub show_pipeline: bool,
    pub show_vcam: bool,
    pub show_ui: bool,
    pub search_query: String,
}

impl Default for ConsoleFilter {
    fn default() -> Self {
        Self {
            min_level: LogLevel::Info,
            show_adb: true,
            show_decoder: true,
            show_pipeline: true,
            show_vcam: true,
            show_ui: true,
            search_query: String::new(),
        }
    }
}

impl ConsoleFilter {
    pub fn matches(&self, entry: &LogEntry) -> bool {
        if entry.level < self.min_level {
            return false;
        }
        let sub_ok = match entry.subsystem {
            Subsystem::Adb => self.show_adb,
            Subsystem::Decoder => self.show_decoder,
            Subsystem::Pipeline => self.show_pipeline,
            Subsystem::VirtualCam => self.show_vcam,
            Subsystem::Direct2dUi => self.show_ui,
        };
        if !sub_ok {
            return false;
        }
        if !self.search_query.is_empty() {
            let needle = self.search_query.to_ascii_lowercase();
            if !entry.message.to_ascii_lowercase().contains(&needle)
                && !entry.subsystem.label().to_ascii_lowercase().contains(&needle)
            {
                return false;
            }
        }
        true
    }
}

struct InnerHub {
    started_at: Instant,
    next_seq: u64,
    capacity: usize,
    entries: VecDeque<LogEntry>,
    filter: ConsoleFilter,
    adb: AdbStatusSnapshot,
    vcam: VirtualCamStatusSnapshot,
}

/// Потокобезопасный центр диагностики, разделяемый между ADB, конвейером, VCam и Direct2D UI.
#[derive(Clone)]
pub struct DiagnosticsHub {
    inner: Arc<RwLock<InnerHub>>,
}

impl DiagnosticsHub {
    pub fn new(capacity: usize) -> Self {
        Self {
            inner: Arc::new(RwLock::new(InnerHub {
                started_at: Instant::now(),
                next_seq: 1,
                capacity: capacity.max(64),
                entries: VecDeque::with_capacity(capacity.min(2048)),
                filter: ConsoleFilter::default(),
                adb: AdbStatusSnapshot::default(),
                vcam: VirtualCamStatusSnapshot::default(),
            })),
        }
    }

    pub fn log(&self, level: LogLevel, subsystem: Subsystem, message: impl Into<String>) {
        let unix_millis = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0);
        let secs_day = (unix_millis / 1000) % 86_400;
        let hh = secs_day / 3600;
        let mm = (secs_day % 3600) / 60;
        let ss = secs_day % 60;
        let ms = unix_millis % 1000;
        let timestamp_hms = format!("{hh:02}:{mm:02}:{ss:02}.{ms:03}");

        let mut guard = self.inner.write();
        let seq = guard.next_seq;
        guard.next_seq += 1;
        if guard.entries.len() >= guard.capacity {
            guard.entries.pop_front();
        }
        guard.entries.push_back(LogEntry {
            seq,
            unix_millis,
            timestamp_hms,
            level,
            subsystem,
            message: message.into(),
        });
    }

    pub fn info(&self, subsystem: Subsystem, msg: impl Into<String>) {
        self.log(LogLevel::Info, subsystem, msg);
    }

    pub fn warn(&self, subsystem: Subsystem, msg: impl Into<String>) {
        self.log(LogLevel::Warn, subsystem, msg);
    }

    pub fn error(&self, subsystem: Subsystem, msg: impl Into<String>) {
        self.log(LogLevel::Error, subsystem, msg);
    }

    pub fn clear_logs(&self) {
        let mut guard = self.inner.write();
        guard.entries.clear();
    }

    pub fn update_adb(&self, f: impl FnOnce(&mut AdbStatusSnapshot)) {
        let mut guard = self.inner.write();
        f(&mut guard.adb);
    }

    pub fn update_vcam(&self, f: impl FnOnce(&mut VirtualCamStatusSnapshot)) {
        let mut guard = self.inner.write();
        f(&mut guard.vcam);
    }

    pub fn update_filter(&self, f: impl FnOnce(&mut ConsoleFilter)) {
        let mut guard = self.inner.write();
        f(&mut guard.filter);
    }

    pub fn filter(&self) -> ConsoleFilter {
        self.inner.read().filter.clone()
    }

    pub fn adb_snapshot(&self) -> AdbStatusSnapshot {
        self.inner.read().adb.clone()
    }

    pub fn vcam_snapshot(&self) -> VirtualCamStatusSnapshot {
        self.inner.read().vcam.clone()
    }

    pub fn filtered_entries(&self, max_tail: usize) -> Vec<LogEntry> {
        let guard = self.inner.read();
        let mut out: Vec<LogEntry> = guard
            .entries
            .iter()
            .rev()
            .filter(|e| guard.filter.matches(e))
            .take(max_tail)
            .cloned()
            .collect();
        out.reverse();
        out
    }

    pub fn uptime_secs(&self) -> u64 {
        self.inner.read().started_at.elapsed().as_secs()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ring_buffer_and_filtering_work() {
        let hub = DiagnosticsHub::new(64);
        hub.info(Subsystem::Adb, "ADB server online (v41)");
        hub.warn(Subsystem::VirtualCam, "Consumer Discord detached");
        hub.error(Subsystem::Adb, "USB cable unplugged");

        assert_eq!(hub.filtered_entries(10).len(), 3);

        hub.update_filter(|f| {
            f.min_level = LogLevel::Warn;
            f.show_vcam = false;
        });
        let filtered = hub.filtered_entries(10);
        assert_eq!(filtered.len(), 1);
        assert_eq!(filtered[0].level, LogLevel::Error);
        assert_eq!(filtered[0].subsystem, Subsystem::Adb);

        hub.clear_logs();
        assert!(hub.filtered_entries(10).is_empty());
    }
}
