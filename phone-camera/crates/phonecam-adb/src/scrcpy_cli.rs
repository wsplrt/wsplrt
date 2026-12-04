//! Start scrcpy-server headlessly and expose its raw H.264 stream to the app over ADB forward.
use crate::session::AdbCaptureConfig;
use anyhow::{bail, Context, Result};
use phonecam_diagnostics::{DiagnosticsHub, Subsystem};
use std::io::Read;
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

pub struct ScrcpyServerChild {
    child: Child,
    stdout_worker: Option<JoinHandle<Vec<u8>>>,
    stderr_worker: Option<JoinHandle<Vec<u8>>>,
}

impl ScrcpyServerChild {
    fn spawn(mut command: Command) -> std::io::Result<Self> {
        command.stdout(Stdio::piped()).stderr(Stdio::piped());
        let mut child = command.spawn()?;
        let stdout = child.stdout.take().expect("piped child stdout");
        let stderr = child.stderr.take().expect("piped child stderr");
        let stdout_worker = thread::spawn(move || {
            let mut bytes = Vec::new();
            let mut reader = std::io::BufReader::new(stdout);
            let _ = reader.read_to_end(&mut bytes);
            bytes
        });
        let stderr_worker = thread::spawn(move || {
            let mut bytes = Vec::new();
            let mut reader = std::io::BufReader::new(stderr);
            let _ = reader.read_to_end(&mut bytes);
            bytes
        });
        Ok(Self {
            child,
            stdout_worker: Some(stdout_worker),
            stderr_worker: Some(stderr_worker),
        })
    }

    fn try_wait(&mut self) -> std::io::Result<Option<ExitStatus>> {
        self.child.try_wait()
    }

    pub(crate) fn stop_and_read_stderr(&mut self) -> String {
        let _ = self.child.kill();
        let _ = self.child.wait();
        self.read_output()
    }

    fn read_output(&mut self) -> String {
        let stdout = self
            .stdout_worker
            .take()
            .and_then(|worker| worker.join().ok())
            .map(|bytes| String::from_utf8_lossy(&bytes).trim().to_string())
            .unwrap_or_default();
        let stderr = self
            .stderr_worker
            .take()
            .and_then(|worker| worker.join().ok())
            .map(|bytes| String::from_utf8_lossy(&bytes).trim().to_string())
            .unwrap_or_default();
        let details = [
            (!stdout.is_empty()).then(|| format!("stdout: {stdout}")),
            (!stderr.is_empty()).then(|| format!("stderr: {stderr}")),
        ]
        .into_iter()
        .flatten()
        .collect::<Vec<_>>()
        .join(" | ");
        if details.is_empty() {
            "нет вывода scrcpy-server".to_string()
        } else {
            details
        }
    }
}

impl Drop for ScrcpyServerChild {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
        if let Some(worker) = self.stdout_worker.take() {
            let _ = worker.join();
        }
        if let Some(worker) = self.stderr_worker.take() {
            let _ = worker.join();
        }
    }
}

#[cfg(windows)]
fn hide_console(command: &mut Command) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    command.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(not(windows))]
fn hide_console(_command: &mut Command) {}

fn adb_base(cfg: &AdbCaptureConfig, serial: &str) -> Command {
    let mut cmd = Command::new(&cfg.adb_executable);
    cmd.arg("-s").arg(serial);
    hide_console(&mut cmd);
    cmd
}

fn run_adb(cfg: &AdbCaptureConfig, serial: &str, args: &[&str]) -> Result<std::process::Output> {
    adb_base(cfg, serial)
        .args(args)
        .output()
        .with_context(|| format!("Не удалось запустить ADB '{}'. Укажите верный путь к adb.exe.", cfg.adb_executable))
}

fn server_file(cfg: &AdbCaptureConfig) -> Option<PathBuf> {
    let exe = Path::new(&cfg.scrcpy_executable);
    let dir = exe.parent()?;
    [dir.join("scrcpy-server"), dir.join("scrcpy-server.jar")]
        .into_iter()
        .find(|path| path.is_file())
}

pub fn open_stream(
    serial: &str,
    cfg: &AdbCaptureConfig,
    diag: &DiagnosticsHub,
) -> Result<(TcpStream, ScrcpyServerChild)> {
    let mut start_command = Command::new(&cfg.adb_executable);
    start_command.arg("start-server");
    hide_console(&mut start_command);
    let start = start_command
        .output()
        .with_context(|| format!("Не удалось запустить ADB '{}'. Укажите верный путь к adb.exe.", cfg.adb_executable))?;
    if !start.status.success() {
        bail!("adb start-server: {}", String::from_utf8_lossy(&start.stderr).trim());
    }

    if let Some(local_server) = server_file(cfg) {
        let push = run_adb(
            cfg,
            serial,
            &["push", local_server.to_string_lossy().as_ref(), "/data/local/tmp/scrcpy-server.jar"],
        )?;
        if !push.status.success() {
            bail!("Не удалось загрузить scrcpy-server на телефон: {}", String::from_utf8_lossy(&push.stderr).trim());
        }
        diag.info(Subsystem::Adb, format!("scrcpy-server скопирован на телефон: {}", local_server.display()));
    } else {
        let remote = run_adb(cfg, serial, &["shell", "test -f /data/local/tmp/scrcpy-server.jar"])?;
        if !remote.status.success() {
            bail!("Не найден scrcpy-server рядом с scrcpy.exe и на телефоне. Выберите папку scrcpy v2.7.");
        }
    }

    // Remove leftover mapping from previous app versions before binding the right socket.
    let local_port = cfg.local_forward_port.to_string();
    let local_endpoint = format!("tcp:{local_port}");
    let _ = run_adb(cfg, serial, &["forward", "--remove", &local_endpoint]);
    let forward = run_adb(cfg, serial, &["forward", &local_endpoint, "localabstract:scrcpy"])?;
    if !forward.status.success() {
        bail!("Не удалось создать ADB forward: {}", String::from_utf8_lossy(&forward.stderr).trim());
    }

    // Mirror the known-working CLI invocation: let Camera2 choose a supported size/FPS.
    // Forcing the app's default 1920x1080@60 here can fail on devices whose camera does
    // not expose that exact stream combination; the app pipeline scales decoded frames.
    let command = format!(
        "CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server 2.7 tunnel_forward=true video_source=camera camera_facing={} video_bit_rate={} audio=false control=false raw_stream=true",
        cfg.camera_facing.as_scrcpy_arg(), cfg.bitrate_bps
    );
    let mut shell = adb_base(cfg, serial);
    shell
        .arg("shell")
        .arg(command)
        .stdin(Stdio::null())
        .stdout(Stdio::null());
    let mut server = ScrcpyServerChild::spawn(shell)
        .with_context(|| format!("Не удалось запустить headless scrcpy-server через '{}'", cfg.adb_executable))?;

    let local_addr: SocketAddr = format!("127.0.0.1:{local_port}").parse().expect("valid ADB forward address");
    let deadline = Instant::now() + Duration::from_secs(8);
    let stream = loop {
        if let Some(status) = server.try_wait()? {
            let server_log = server.read_output();
            bail!("scrcpy-server завершился до запуска видеотуннеля (код {status}): {server_log}");
        }
        match TcpStream::connect_timeout(&local_addr, Duration::from_millis(250)) {
            Ok(stream) => break stream,
            Err(_) if Instant::now() < deadline => thread::sleep(Duration::from_millis(100)),
            Err(err) => {
                let server_log = server.stop_and_read_stderr();
                bail!("scrcpy-server не открыл ADB-туннель за 8 секунд: {err}; вывод сервера: {server_log}");
            }
        }
    };
    let _ = stream.set_nodelay(true);
    let _ = stream.set_read_timeout(Some(Duration::from_secs(1)));
    diag.info(Subsystem::Adb, "Подключён прямой headless scrcpy Camera2 H.264 поток (без окна scrcpy).");
    Ok((stream, server))
}
