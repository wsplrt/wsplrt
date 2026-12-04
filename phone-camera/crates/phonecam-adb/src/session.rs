//! Менеджер сессии ADB-захвата камеры с автообнаружением устройств, переподключением
//! при обрыве связи и выдачей сырых H.264 Annex-B пакетов с минимальной задержкой.

use crate::protocol::{AdbDeviceInfo, AdbWireClient};
use anyhow::{Context, Result, bail};
use crossbeam_channel::{Receiver, Sender, TrySendError};
use parking_lot::RwLock;
use phonecam_diagnostics::{AdbServerState, AdbTransportKind, DiagnosticsHub, Subsystem};
use serde::{Deserialize, Serialize};
use std::io::Read;
use std::net::{SocketAddr, TcpStream};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CameraFacing {
    Back,
    Front,
}

impl CameraFacing {
    pub const fn as_scrcpy_arg(self) -> &'static str {
        match self {
            Self::Back => "back",
            Self::Front => "front",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum TransportMode {
    Auto,
    Usb,
    TcpIp,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AdbCaptureConfig {
    pub adb_server_addr: String,
    pub adb_executable: String,
    /// Путь к scrcpy.exe; если пуст, внешний режим захвата отключён.
    pub scrcpy_executable: String,
    /// Захватывать Camera2 через scrcpy-server по ADB и отдавать raw H.264 напрямую в пайплайн.
    pub use_scrcpy_cli: bool,
    pub preferred_serial: String,
    pub transport_mode: TransportMode,
    pub tcpip_endpoint: String,
    pub local_forward_port: u16,
    pub camera_facing: CameraFacing,
    pub capture_width: u32,
    pub capture_height: u32,
    pub target_fps: u32,
    pub bitrate_bps: u32,
    pub auto_reconnect: bool,
    pub reconnect_initial_ms: u64,
    pub reconnect_max_ms: u64,
}

impl Default for AdbCaptureConfig {
    fn default() -> Self {
        Self {
            adb_server_addr: "127.0.0.1:5037".to_string(),
            adb_executable: "adb".to_string(),
            scrcpy_executable: String::new(),
            use_scrcpy_cli: false,
            preferred_serial: String::new(),
            transport_mode: TransportMode::Auto,
            tcpip_endpoint: "192.168.1.50:5555".to_string(),
            local_forward_port: 27183,
            camera_facing: CameraFacing::Back,
            capture_width: 1920,
            capture_height: 1080,
            target_fps: 60,
            bitrate_bps: 8_000_000,
            auto_reconnect: true,
            reconnect_initial_ms: 500,
            reconnect_max_ms: 5_000,
        }
    }
}

#[derive(Debug, Clone)]
pub struct EncodedVideoChunk {
    pub data: Vec<u8>,
    pub captured_at: Instant,
    pub target_width: u32,
    pub target_height: u32,
    pub target_fps: u32,
}

pub struct AdbCaptureSession {
    config: Arc<RwLock<AdbCaptureConfig>>,
    stop_flag: Arc<AtomicBool>,
    restart_flag: Arc<AtomicBool>,
    worker: Option<JoinHandle<()>>,
}

impl AdbCaptureSession {
    pub fn spawn(
        initial_cfg: AdbCaptureConfig,
        diagnostics: DiagnosticsHub,
    ) -> (Self, Receiver<EncodedVideoChunk>) {
        let (tx, rx) = crossbeam_channel::bounded::<EncodedVideoChunk>(16);
        let config = Arc::new(RwLock::new(initial_cfg));
        let stop_flag = Arc::new(AtomicBool::new(false));
        let restart_flag = Arc::new(AtomicBool::new(false));

        let cfg_clone = Arc::clone(&config);
        let stop_clone = Arc::clone(&stop_flag);
        let restart_clone = Arc::clone(&restart_flag);

        let worker = thread::Builder::new()
            .name("phonecam-adb-worker".into())
            .spawn(move || {
                run_adb_loop(cfg_clone, stop_clone, restart_clone, tx, diagnostics);
            })
            .expect("failed to spawn phonecam-adb-worker");

        (
            Self {
                config,
                stop_flag,
                restart_flag,
                worker: Some(worker),
            },
            rx,
        )
    }

    pub fn update_config(&self, updater: impl FnOnce(&mut AdbCaptureConfig)) {
        {
            let mut guard = self.config.write();
            updater(&mut guard);
        }
        self.restart_flag.store(true, Ordering::Release);
    }

    pub fn config_snapshot(&self) -> AdbCaptureConfig {
        self.config.read().clone()
    }

    pub fn request_reconnect(&self) {
        self.restart_flag.store(true, Ordering::Release);
    }

    pub fn stop(&mut self) {
        self.stop_flag.store(true, Ordering::Release);
        if let Some(handle) = self.worker.take() {
            let _ = handle.join();
        }
    }
}

impl Drop for AdbCaptureSession {
    fn drop(&mut self) {
        self.stop();
    }
}

fn try_bootstrap_adb_daemon(adb_bin: &str, diag: &DiagnosticsHub) {
    diag.info(
        Subsystem::Adb,
        format!("Запуск локального демона '{adb_bin} start-server'..."),
    );
    match Command::new(adb_bin).arg("start-server").output() {
        Ok(out) if out.status.success() => {
            diag.info(Subsystem::Adb, "Демон ADB успешно запущен.");
        }
        Ok(out) => {
            diag.warn(
                Subsystem::Adb,
                format!(
                    "adb start-server завершился со статусом {}: {}",
                    out.status,
                    String::from_utf8_lossy(&out.stderr).trim()
                ),
            );
        }
        Err(err) => {
            diag.warn(
                Subsystem::Adb,
                format!("Исполняемый файл '{adb_bin}' недоступен в PATH: {err}"),
            );
        }
    }
}

fn select_device(devices: &[AdbDeviceInfo], cfg: &AdbCaptureConfig) -> Option<AdbDeviceInfo> {
    let online: Vec<&AdbDeviceInfo> = devices.iter().filter(|d| d.is_online()).collect();
    if online.is_empty() {
        return None;
    }
    if !cfg.preferred_serial.is_empty() {
        if let Some(found) = online.iter().find(|d| d.serial == cfg.preferred_serial) {
            return Some((*found).clone());
        }
    }
    match cfg.transport_mode {
        TransportMode::Usb => online
            .iter()
            .find(|d| d.transport_kind == AdbTransportKind::Usb)
            .cloned()
            .cloned(),
        TransportMode::TcpIp => online
            .iter()
            .find(|d| d.transport_kind == AdbTransportKind::TcpWifi)
            .cloned()
            .cloned(),
        TransportMode::Auto => online.first().cloned().cloned(),
    }
}

#[allow(dead_code)] // Поля удерживают Android shell/server child живым до закрытия видеопотока.
enum ServerGuard {
    AdbShell(TcpStream),
    ScrcpyCli(crate::scrcpy_cli::ScrcpyServerChild),
}

impl ServerGuard {
    fn stop_and_collect(self) -> Option<String> {
        match self {
            Self::AdbShell(stream) => {
                drop(stream);
                None
            }
            Self::ScrcpyCli(mut server) => Some(server.stop_and_read_stderr()),
        }
    }
}

pub(crate) fn connect_until_video_ready(
    local_addr: SocketAddr,
    timeout: Duration,
) -> Result<TcpStream> {
    let deadline = Instant::now() + timeout;
    let mut candidate: Option<TcpStream> = None;
    let mut last_error = "ADB forward ещё не подключён".to_string();
    let mut probe = [0u8; 1];

    while Instant::now() < deadline {
        if candidate.is_none() {
            match TcpStream::connect_timeout(&local_addr, Duration::from_millis(250)) {
                Ok(stream) => {
                    let _ = stream.set_nodelay(true);
                    let _ = stream.set_read_timeout(Some(Duration::from_millis(250)));
                    candidate = Some(stream);
                }
                Err(err) => {
                    last_error = err.to_string();
                    thread::sleep(Duration::from_millis(100));
                    continue;
                }
            }
        }

        let probe_result = candidate.as_ref().expect("candidate was connected").peek(&mut probe);
        match probe_result {
            Ok(n) if n > 0 => {
                let stream = candidate.take().expect("ready candidate exists");
                let _ = stream.set_read_timeout(Some(Duration::from_secs(1)));
                return Ok(stream);
            }
            Ok(0) => {
                candidate = None;
                last_error = "удалённый сокет scrcpy закрыл соединение до первого видеобайта".into();
            }
            Err(err) if matches!(err.kind(), std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => {
                // Соединение живо, но камера может ещё запускаться. Не закрываем его:
                // scrcpy-server принимает только одного клиента за запуск.
                continue;
            }
            Err(err) if err.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(err) => {
                candidate = None;
                last_error = err.to_string();
            }
        }
        thread::sleep(Duration::from_millis(100));
    }

    bail!("Видеопоток через ADB forward не начал отдавать данные за {timeout:?}: {last_error}")
}

fn open_camera_h264_stream(
    client: &AdbWireClient,
    device: &AdbDeviceInfo,
    cfg: &AdbCaptureConfig,
    diag: &DiagnosticsHub,
) -> Result<(TcpStream, Option<ServerGuard>)> {
    if cfg.use_scrcpy_cli {
        let (stream, server) = crate::scrcpy_cli::open_stream(&device.serial, cfg, diag)?;
        return Ok((stream, Some(ServerGuard::ScrcpyCli(server))));
    }

    // 1. Попытка запуска низколатентного Camera2 H.264 потока через scrcpy-server (если jar на устройстве)
    // scrcpy-server v2.7 hardcodes the localabstract socket to "scrcpy"
    // when no scid is provided (see DesktopConnection::SOCKET_NAME_PREFIX).
    // A custom name here makes adb forward accept TCP but the remote socket closes (EOF).
    let abstract_sock = "scrcpy";
    if client
        .setup_forward(device.serial.as_str(), cfg.local_forward_port, abstract_sock)
        .is_ok()
    {
        let scrcpy_cmd = format!(
            "test -f /data/local/tmp/scrcpy-server.jar && \
             CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server 2.7 \
             tunnel_forward=true video_source=camera camera_facing={} camera_size={}x{} \
             camera_fps={} video_bit_rate={} audio=false control=false send_device_meta=false \
             send_frame_meta=false raw_stream=true",
            cfg.camera_facing.as_scrcpy_arg(),
            cfg.capture_width,
            cfg.capture_height,
            cfg.target_fps,
            cfg.bitrate_bps
        );

        if let Ok(server_guard) = client.open_device_shell_stream(&device.serial, &scrcpy_cmd) {
            // Не закрывать shell-туннель: это stdin/stdout-сеанс процесса app_process на Android.
            // Если отбросить его сразу после connect(), Android завершает scrcpy-server и
            // проброшенный Camera2 socket немедленно отдаёт EOF (цикл реконнектов в логе).
            let local_addr: SocketAddr = format!("127.0.0.1:{}", cfg.local_forward_port)
                .parse()
                .unwrap();
            match connect_until_video_ready(local_addr, Duration::from_secs(12)) {
                Ok(forwarded) => {
                    diag.info(
                        Subsystem::Adb,
                        format!(
                            "Получены данные Camera2 H.264 через tcp:{} ({}x{} @ {} FPS, {} Мбит/с).",
                            cfg.local_forward_port,
                            cfg.capture_width,
                            cfg.capture_height,
                            cfg.target_fps,
                            cfg.bitrate_bps / 1_000_000
                        ),
                    );
                    return Ok((forwarded, Some(ServerGuard::AdbShell(server_guard))));
                }
                Err(err) => {
                    drop(server_guard);
                    diag.warn(
                        Subsystem::Adb,
                        format!("Camera2 не выдал видеоданные через ADB forward; пробую резервный захват: {err}"),
                    );
                }
            }
        }
    }

    // 2. Универсальный резервный режим без сторонних бинарников на Android: сырой H.264 через ADB shell
    let shell_stream_cmd = format!(
        "while true; do screenrecord --output-format=h264 --size {}x{} --bit-rate {} - 2>/dev/null; done",
        cfg.capture_width, cfg.capture_height, cfg.bitrate_bps
    );
    diag.info(
        Subsystem::Adb,
        format!(
            "Запуск прямого H.264 потока через ADB-сокет ({}x{}, битрейт {} кбит/с)",
            cfg.capture_width,
            cfg.capture_height,
            cfg.bitrate_bps / 1000
        ),
    );
    let screen_stream = client
        .open_device_shell_stream(&device.serial, &shell_stream_cmd)
        .context("Не удалось открыть потоковый H.264 канал с телефона")?;
    let _ = screen_stream.set_read_timeout(Some(Duration::from_secs(1)));
    diag.warn(
        Subsystem::Adb,
        "Camera2 недоступна; включён резервный screenrecord (захват экрана, не задней камеры).",
    );
    Ok((screen_stream, None))
}

fn run_adb_loop(
    cfg_lock: Arc<RwLock<AdbCaptureConfig>>,
    stop_flag: Arc<AtomicBool>,
    restart_flag: Arc<AtomicBool>,
    tx: Sender<EncodedVideoChunk>,
    diag: DiagnosticsHub,
) {
    let mut backoff_ms = 500u64;
    let mut reconnect_attempts = 0u32;
    let mut tried_daemon_boot = false;

    while !stop_flag.load(Ordering::Acquire) {
        restart_flag.store(false, Ordering::Release);
        let cfg = cfg_lock.read().clone();
        diag.update_adb(|s| {
            s.server_addr.clone_from(&cfg.adb_server_addr);
            s.local_forward_port = cfg.local_forward_port;
            s.stream_resolution = (cfg.capture_width, cfg.capture_height);
            s.server_state = AdbServerState::Probing;
        });

        let server_sock: SocketAddr = match cfg.adb_server_addr.parse() {
            Ok(addr) => addr,
            Err(err) => {
                diag.error(
                    Subsystem::Adb,
                    format!("Некорректный адрес ADB-сервера '{}': {err}", cfg.adb_server_addr),
                );
                sleep_interruptible(&stop_flag, &restart_flag, 2000);
                continue;
            }
        };

        let client = AdbWireClient::new(server_sock, Duration::from_millis(1500));
        let version = match client.host_version() {
            Ok(v) => {
                tried_daemon_boot = false;
                diag.update_adb(|s| {
                    s.server_state = AdbServerState::Online;
                    s.server_version = Some(v);
                    s.last_error = None;
                });
                v
            }
            Err(err) => {
                if !tried_daemon_boot {
                    tried_daemon_boot = true;
                    try_bootstrap_adb_daemon(&cfg.adb_executable, &diag);
                }
                let msg = format!("ADB сервер {} недоступен: {err}", cfg.adb_server_addr);
                diag.update_adb(|s| {
                    s.server_state = AdbServerState::Error;
                    s.session_active = false;
                    s.last_error = Some(msg.clone());
                });
                sleep_interruptible(&stop_flag, &restart_flag, backoff_ms);
                backoff_ms = (backoff_ms * 2).min(cfg.reconnect_max_ms.max(1000));
                continue;
            }
        };

        if cfg.transport_mode == TransportMode::TcpIp && !cfg.tcpip_endpoint.is_empty() {
            if let Ok(reply) = client.connect_tcpip(&cfg.tcpip_endpoint) {
                diag.info(Subsystem::Adb, format!("ADB TCP/IP ({version}): {}", reply.trim()));
            }
        }

        let devices = match client.list_devices() {
            Ok(list) => list,
            Err(err) => {
                diag.warn(Subsystem::Adb, format!("Ошибка опроса списка устройств: {err}"));
                sleep_interruptible(&stop_flag, &restart_flag, backoff_ms);
                continue;
            }
        };

        let Some(device) = select_device(&devices, &cfg) else {
            diag.update_adb(|s| {
                s.device_serial = None;
                s.device_model = None;
                s.transport = AdbTransportKind::None;
                s.session_active = false;
            });
            sleep_interruptible(&stop_flag, &restart_flag, 1200);
            continue;
        };

        diag.info(
            Subsystem::Adb,
            format!(
                "Подключено устройство {} ({}, транспорт: {})",
                device.serial,
                device.model.as_deref().unwrap_or("Android"),
                device.transport_kind.label()
            ),
        );

        diag.update_adb(|s| {
            s.device_serial = Some(device.serial.clone());
            s.device_model.clone_from(&device.model);
            s.transport = device.transport_kind;
        });

        match open_camera_h264_stream(&client, &device, &cfg, &diag) {
            // `server_guard` удерживает серверный shell/процесс на время чтения потока и
            // извлекает серверный stderr при таймауте, чтобы показать причину сбоя.
            Ok((mut stream, mut server_guard)) => {
                diag.update_adb(|s| {
                    s.session_active = false;
                    s.last_error = None;
                });

                let mut read_buf = vec![0u8; 64 * 1024];
                let mut window_bytes = 0usize;
                let mut window_chunks = 0u32;
                let mut meter_ts = Instant::now();
                let mut got_first_data = false;
                let mut last_data_at = Instant::now();

                while !stop_flag.load(Ordering::Acquire) && !restart_flag.load(Ordering::Acquire) {
                    match stream.read(&mut read_buf) {
                        Ok(0) => {
                            let mut msg = format!("Видеопоток устройства {} закрыт (EOF).", device.serial);
                            if let Some(server_guard) = server_guard.take() {
                                if let Some(server_output) = server_guard.stop_and_collect() {
                                    msg.push_str(&format!(" Вывод scrcpy-server: {server_output}"));
                                }
                            }
                            diag.warn(Subsystem::Adb, &msg);
                            diag.update_adb(|s| s.last_error = Some(msg));
                            break;
                        }
                        Ok(n) => {
                            last_data_at = Instant::now();
                            if !got_first_data {
                                got_first_data = true;
                                backoff_ms = cfg.reconnect_initial_ms.max(250);
                                reconnect_attempts = 0;
                                diag.update_adb(|s| {
                                    s.session_active = true;
                                    s.last_error = None;
                                });
                                diag.info(Subsystem::Adb, "Получены первые байты видеопотока с телефона.");
                            }
                            window_bytes += n;
                            window_chunks += 1;

                            let chunk = EncodedVideoChunk {
                                data: read_buf[..n].to_vec(),
                                captured_at: Instant::now(),
                                target_width: cfg.capture_width,
                                target_height: cfg.capture_height,
                                target_fps: cfg.target_fps,
                            };

                            if let Err(TrySendError::Disconnected(_)) = tx.try_send(chunk) {
                                return;
                            }

                            let elapsed = meter_ts.elapsed().as_secs_f32();
                            if elapsed >= 1.0 {
                                let kbps = ((window_bytes as f32 * 8.0) / 1000.0 / elapsed) as u32;
                                let approx_fps = (window_chunks as f32 / elapsed)
                                    .min(cfg.target_fps as f32);
                                diag.update_adb(|s| {
                                    s.bitrate_kbps = kbps;
                                    s.measured_fps = approx_fps;
                                });
                                window_bytes = 0;
                                window_chunks = 0;
                                meter_ts = Instant::now();
                            }
                        }
                        Err(err) if matches!(err.kind(), std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => {
                            // Короткий timeout позволяет мгновенно переключить backend; но в обычном
                            // режиме даём Camera2 до 10 секунд на первый кадр/прогрев сенсора.
                            if stop_flag.load(Ordering::Acquire) || restart_flag.load(Ordering::Acquire) {
                                break;
                            }
                            if last_data_at.elapsed() >= Duration::from_secs(10) {
                                let mut msg = if got_first_data {
                                    format!("Поток {} не выдавал кадры 10 секунд.", device.serial)
                                } else {
                                    format!("От устройства {} не пришёл первый видеокадр за 10 секунд; проверьте scrcpy-server/Camera2.", device.serial)
                                };
                                if let Some(server_guard) = server_guard.take() {
                                    if let Some(server_output) = server_guard.stop_and_collect() {
                                        msg.push_str(&format!(" Вывод scrcpy-server: {server_output}"));
                                    }
                                }
                                diag.warn(Subsystem::Adb, &msg);
                                diag.update_adb(|s| s.last_error = Some(msg));
                                break;
                            }
                            continue;
                        }
                        Err(err) if err.kind() == std::io::ErrorKind::Interrupted => continue,
                        Err(err) => {
                            let msg = format!("Обрыв чтения ADB-видеопотока: {err}");
                            diag.warn(Subsystem::Adb, &msg);
                            diag.update_adb(|s| s.last_error = Some(msg));
                            break;
                        }
                    }
                }

                diag.update_adb(|s| {
                    s.session_active = false;
                    s.bitrate_kbps = 0;
                    s.measured_fps = 0.0;
                });
            }
            Err(err) => {
                let msg = format!("{err:#}");
                diag.error(Subsystem::Adb, &msg);
                diag.update_adb(|s| {
                    s.session_active = false;
                    s.last_error = Some(msg);
                });
            }
        }

        if !cfg.auto_reconnect {
            sleep_interruptible(&stop_flag, &restart_flag, 1500);
            continue;
        }

        reconnect_attempts += 1;
        diag.update_adb(|s| s.reconnect_attempts = reconnect_attempts);
        diag.info(
            Subsystem::Adb,
            format!(
                "Попытка переподключения #{} через {} мс...",
                reconnect_attempts, backoff_ms
            ),
        );
        sleep_interruptible(&stop_flag, &restart_flag, backoff_ms);
        backoff_ms = (backoff_ms * 2).min(cfg.reconnect_max_ms.max(1000));
    }
}

#[cfg(test)]
mod stream_ready_tests {
    use super::connect_until_video_ready;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::thread;
    use std::time::Duration;

    #[test]
    fn retries_forward_socket_that_eofs_before_server_is_ready() {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind test listener");
        let address = listener.local_addr().expect("get test listener address");
        let server = thread::spawn(move || {
            let (early, _) = listener.accept().expect("accept early forward connection");
            drop(early);
            let (mut ready, _) = listener.accept().expect("accept ready forward connection");
            ready.write_all(&[0, 0, 1, 0x65]).expect("write mock H.264 data");
        });

        let mut stream = connect_until_video_ready(address, Duration::from_secs(3))
            .expect("wait through early EOF for first video byte");
        let mut bytes = [0u8; 4];
        stream.read_exact(&mut bytes).expect("read mocked H.264 data");
        assert_eq!(bytes, [0, 0, 1, 0x65]);
        server.join().expect("mock server thread");
    }
}

fn sleep_interruptible(stop: &AtomicBool, restart: &AtomicBool, total_ms: u64) {
    let step = 50u64;
    let mut slept = 0u64;
    while slept < total_ms {
        if stop.load(Ordering::Acquire) || restart.load(Ordering::Acquire) {
            break;
        }
        thread::sleep(Duration::from_millis(step.min(total_ms - slept)));
        slept += step;
    }
}
