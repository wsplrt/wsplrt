//! Start scrcpy-server headlessly and expose its raw H.264 stream to the app over ADB forward.
use crate::session::AdbCaptureConfig;
use anyhow::{bail, Context, Result};
use phonecam_diagnostics::{DiagnosticsHub, Subsystem};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

pub struct ScrcpyServerChild(pub Child);

impl Drop for ScrcpyServerChild {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn adb_base(cfg: &AdbCaptureConfig, serial: &str) -> Command {
    let mut cmd = Command::new(&cfg.adb_executable);
    cmd.arg("-s").arg(serial);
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
    let start = Command::new(&cfg.adb_executable)
        .arg("start-server")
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

    let command = format!(
        "CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server 2.7 tunnel_forward=true video_source=camera camera_facing={} camera_size={}x{} camera_fps={} video_bit_rate={} audio=false control=false send_device_meta=false send_frame_meta=false raw_stream=true",
        cfg.camera_facing.as_scrcpy_arg(), cfg.capture_width, cfg.capture_height, cfg.target_fps, cfg.bitrate_bps
    );
    let server = adb_base(cfg, serial)
        .arg("shell")
        .arg(command)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .with_context(|| format!("Не удалось запустить headless scrcpy-server через '{}'", cfg.adb_executable))?;
    let mut server = ScrcpyServerChild(server);

    let local_addr: SocketAddr = format!("127.0.0.1:{local_port}").parse().expect("valid ADB forward address");
    let deadline = Instant::now() + Duration::from_secs(8);
    let stream = loop {
        if let Some(status) = server.0.try_wait()? {
            bail!("scrcpy-server завершился до запуска видеотуннеля (код {status}); проверьте версию scrcpy-server 2.7 и доступ к Camera2.");
        }
        match TcpStream::connect_timeout(&local_addr, Duration::from_millis(250)) {
            Ok(stream) => break stream,
            Err(_) if Instant::now() < deadline => thread::sleep(Duration::from_millis(100)),
            Err(err) => {
                let _ = server.0.kill();
                let _ = server.0.wait();
                bail!("scrcpy-server не открыл ADB-туннель за 8 секунд: {err}");
            }
        }
    };
    let _ = stream.set_nodelay(true);
    let _ = stream.set_read_timeout(Some(Duration::from_secs(1)));
    diag.info(Subsystem::Adb, "Подключён прямой headless scrcpy Camera2 H.264 поток (без окна scrcpy).");
    Ok((stream, server))
}
