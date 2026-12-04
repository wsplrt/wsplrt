use super::*;

pub(super) fn persist_user_paths(adb_executable: &str, scrcpy_executable: &str, diag: &DiagnosticsHub) {
    let settings = UserAppSettings {
        adb_executable: (!adb_executable.is_empty() && adb_executable != "adb")
            .then(|| adb_executable.to_string()),
        scrcpy_executable: (!scrcpy_executable.is_empty())
            .then(|| scrcpy_executable.to_string()),
    };
    if let Err(err) = save_user_settings(&settings) {
        diag.warn(Subsystem::Adb, format!("Не удалось сохранить пути ADB/scrcpy: {err}"));
    }
}

pub(super) fn start_scrcpy_capture(ctx: &mut WindowSharedContext) {
    let scrcpy_path = PathBuf::from(&ctx.ui_state.scrcpy_executable);
    if !scrcpy_path.is_file() {
        ctx.diagnostics.error(
            Subsystem::Adb,
            "Укажите scrcpy.exe в инспекторе Layers & ADB (рядом должен быть scrcpy-server).",
        );
        return;
    }
    let serial = match ctx.diagnostics.adb_snapshot().device_serial {
        Some(serial) => serial,
        None => {
            ctx.diagnostics.error(Subsystem::Adb, "Нет подключённого ADB-устройства; проверьте USB debugging и нажмите ADB Reconnect.");
            return;
        }
    };
    let scrcpy_dir = scrcpy_path.parent().unwrap_or_else(|| Path::new("."));
    let adb_path = PathBuf::from(&ctx.ui_state.adb_executable);
    let adb_dir = adb_path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(scrcpy_dir);
    let current_path = std::env::var_os("PATH").unwrap_or_default();
    let mut search_paths = vec![adb_dir.to_path_buf(), scrcpy_dir.to_path_buf()];
    search_paths.push(PathBuf::from(current_path));

    let mut cmd = Command::new(&scrcpy_path);
    cmd.args([
        "--video-source=camera",
        "--camera-facing=back",
        "--no-audio",
        "--max-fps=30",
        "--window-title=Phone camera capture source",
    ])
    .arg(format!("--serial={serial}"))
    .current_dir(scrcpy_dir)
    .env("PATH", std::env::join_paths(search_paths).unwrap_or_default())
    .stdin(std::process::Stdio::null())
    .stdout(std::process::Stdio::null())
    .stderr(std::process::Stdio::null());

    match cmd.spawn() {
        Ok(child) => {
            let pid = child.id();
            let stop = Arc::new(AtomicBool::new(false));
            let worker = scrcpy_capture::spawn_capture_worker(
                pid,
                Arc::clone(&ctx.scrcpy_frame),
                Arc::clone(&stop),
            );
            ctx.scrcpy_capture = Some(ScrcpyCapture { child, stop, worker: Some(worker) });
            ctx.adb_session.update_config(|c| c.use_scrcpy_client = true);
            ctx.use_scrcpy_source.store(true, Ordering::Release);
            ctx.ui_state.scrcpy_capture_enabled = true;
            ctx.diagnostics.info(
                Subsystem::Adb,
                format!("Внешний режим: запущен scrcpy.exe --video-source=camera для {serial}. Окно scrcpy должно оставаться видимым на рабочем столе."),
            );
        }
        Err(err) => ctx.diagnostics.error(Subsystem::Adb, format!("Не удалось запустить '{}': {err}", scrcpy_path.display())),
    }
}

pub(super) fn stop_scrcpy_capture(ctx: &mut WindowSharedContext) {
    ctx.use_scrcpy_source.store(false, Ordering::Release);
    ctx.ui_state.scrcpy_capture_enabled = false;
    ctx.scrcpy_frame.write().take();
    if let Some(capture) = ctx.scrcpy_capture.take() {
        drop(capture);
    }
    ctx.adb_session.update_config(|c| c.use_scrcpy_client = false);
    ctx.adb_session.request_reconnect();
    ctx.diagnostics.info(Subsystem::Adb, "Внешний scrcpy закрыт; возвращён стандартный ADB Camera2 режим.");
}
