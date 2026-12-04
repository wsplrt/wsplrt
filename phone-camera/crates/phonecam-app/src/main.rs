//! Главный исполняемый модуль десктопного приложения `Phone camera` (`phone-camera.exe`).
//!
//! Координирует:
//! 1. Сессию захвата камеры смартфона по ADB (`phonecam-adb`, USB / Wi-Fi TCP, авто-реконнект);
//! 2. Высокопроизводительный конвейер декодирования и OBS-обработки кадров (`phonecam-pipeline`);
//! 3. Публикацию обработанных кадров (`NV12` / `YUY2` / `RGB32`) в разделяемую память
//!    драйвера виртуальной камеры `Phone camera` (`phonecam-vcam-ipc` -> `phone_camera_vcam.dll`);
//! 4. Аппаратный интерфейс студии на Direct2D из открытых текстурных паков (`phonecam-ui-d2d`)
//!    со встроенной диагностической консолью реального времени (`phonecam-diagnostics`).

#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]

use anyhow::Result;

#[cfg(not(windows))]
fn main() -> Result<()> {
    eprintln!(
        "Phone camera Studio предназначено для ОС Windows 10/11 x64 (Direct2D + DirectShow/MF).\n\
         Сборка под Windows: cargo build --release --target x86_64-pc-windows-msvc"
    );
    Ok(())
}

#[cfg(windows)]
fn main() -> Result<()> {
    win_app::run()
}

#[cfg(windows)]
mod win_app {
    #[path = "../scrcpy_capture.rs"]
    mod scrcpy_capture;
    #[path = "../path_dialog.rs"]
    mod path_dialog;
    #[path = "../scrcpy_actions.rs"]
    mod scrcpy_actions;

    use scrcpy_actions::{persist_user_paths, start_scrcpy_capture, stop_scrcpy_capture};
    use anyhow::{Context, Result};
    use crossbeam_channel::Receiver;
    use path_dialog::choose_executable;
    use parking_lot::RwLock;
    use phonecam_adb::{AdbCaptureConfig, AdbCaptureSession, CameraFacing, EncodedVideoChunk, TransportMode};
    use phonecam_diagnostics::{DiagnosticsHub, Subsystem};
    use phonecam_pipeline::{BgraFrame, H264StreamDecoder, PipelineSettings, VideoProcessor};
    use phonecam_ui_d2d::{
        CAPTURE_PRESETS, Direct2dStudioRenderer, StudioUiState, UiAction,
    };
    use phonecam_vcam_ipc::{
        SharedFramePublisher, VCAM_CLSID_STR, VCAM_DEVICE_NAME, check_vcam_com_registered,
    };
    use serde::{Deserialize, Serialize};
    use std::path::{Path, PathBuf};
    use std::process::{Child, Command};
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::Arc;
    use std::thread::{self, JoinHandle};
    use std::time::{Duration, Instant};
    use windows::core::w;
    use windows::Win32::Foundation::{HWND, LPARAM, LRESULT, RECT, WPARAM};
    use windows::Win32::System::Com::{COINIT_APARTMENTTHREADED, CoInitializeEx, CoUninitialize};
    use windows::Win32::System::LibraryLoader::GetModuleHandleW;
    use windows::Win32::UI::HiDpi::{
        DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext,
    };
    use windows::Win32::UI::Input::KeyboardAndMouse::{ReleaseCapture, SetCapture};
    use windows::Win32::UI::WindowsAndMessaging::{
        CS_HREDRAW, CS_VREDRAW, CW_USEDEFAULT, CreateWindowExW, DefWindowProcW,
        DispatchMessageW, GetClientRect, GetWindowLongPtrW, GWLP_USERDATA, IDC_ARROW, LoadCursorW,
        LoadIconW, MSG, PM_REMOVE, PeekMessageW, PostQuitMessage, RegisterClassExW,
        SetWindowLongPtrW, ShowWindow, SW_SHOW, TranslateMessage, WINDOW_EX_STYLE, WM_DESTROY,
        WM_ERASEBKGND, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE, WM_MOUSEWHEEL, WM_PAINT,
        WM_SIZE, WNDCLASSEXW, WS_OVERLAPPEDWINDOW,
    };

    struct WindowSharedContext {
        hwnd: HWND,
        renderer: Option<Direct2dStudioRenderer>,
        ui_state: StudioUiState,
        pipeline_settings: Arc<RwLock<PipelineSettings>>,
        vcam_enabled: Arc<AtomicBool>,
        use_scrcpy_source: Arc<AtomicBool>,
        scrcpy_frame: Arc<RwLock<Option<(Arc<BgraFrame>, Instant)>>>,
        scrcpy_capture: Option<ScrcpyCapture>,
        adb_session: AdbCaptureSession,
        diagnostics: DiagnosticsHub,
        client_w: u32,
        client_h: u32,
    }

    struct ScrcpyCapture {
        child: Child,
        stop: Arc<AtomicBool>,
        worker: Option<JoinHandle<()>>,
    }

    impl Drop for ScrcpyCapture {
        fn drop(&mut self) {
            self.stop.store(true, Ordering::Release);
            let _ = self.child.kill();
            if let Some(worker) = self.worker.take() {
                let _ = worker.join();
            }
            let _ = self.child.wait();
        }
    }

    #[derive(Debug, Default, Serialize, Deserialize)]
    struct UserAppSettings {
        adb_executable: Option<String>,
        scrcpy_executable: Option<String>,
    }

    fn user_settings_path() -> Option<PathBuf> {
        std::env::var_os("APPDATA")
            .map(PathBuf::from)
            .map(|p| p.join("PhoneCamera").join("settings.toml"))
    }

    fn load_user_settings() -> UserAppSettings {
        user_settings_path()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|s| toml::from_str(&s).ok())
            .unwrap_or_default()
    }

    fn save_user_settings(settings: &UserAppSettings) -> Result<()> {
        let path = user_settings_path().context("APPDATA is not defined")?;
        let parent = path.parent().context("settings path has no parent")?;
        std::fs::create_dir_all(parent)?;
        std::fs::write(path, toml::to_string_pretty(settings)?)?;
        Ok(())
    }

    fn locate_assets_dir() -> PathBuf {
        let candidates = [
            PathBuf::from("assets"),
            PathBuf::from("phone-camera/assets"),
        ];
        for c in candidates {
            if c.exists() {
                return c;
            }
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(dir) = exe.parent() {
                for rel in ["assets", "../assets", "../../assets"] {
                    let p = dir.join(rel);
                    if p.exists() {
                        return p;
                    }
                }
            }
        }
        PathBuf::from("assets")
    }

    pub fn run() -> Result<()> {
        unsafe {
            let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        }

        let diagnostics = DiagnosticsHub::new(2500);
        diagnostics.info(
            Subsystem::Direct2dUi,
            "Инициализация студии 'Phone camera' (Rust + Direct2D + DirectShow/MF)...",
        );

        let assets_root = locate_assets_dir();
        diagnostics.info(
            Subsystem::Direct2dUi,
            format!(
                "Загрузка открытых текстурных паков TGUI Black (Zlib) и Kenney UI/Icons (CC0) из '{}'",
                assets_root.display()
            ),
        );

        let com_ok = check_vcam_com_registered();
        diagnostics.update_vcam(|v| {
            v.device_name = VCAM_DEVICE_NAME.to_string();
            v.clsid = VCAM_CLSID_STR.to_string();
            v.com_registered = com_ok;
        });
        if com_ok {
            diagnostics.info(
                Subsystem::VirtualCam,
                "COM-провайдер виртуальной камеры 'Phone camera' зарегистрирован в реестре Windows.",
            );
        } else {
            diagnostics.warn(
                Subsystem::VirtualCam,
                "Камера 'Phone camera' ещё не зарегистрирована в реестре. Нажмите 'Reg VCam' или запустите scripts/register-vcam.ps1.",
            );
        }

        let publisher = match SharedFramePublisher::create() {
            Ok(p) => {
                diagnostics.update_vcam(|v| v.ipc_mapping_open = true);
                diagnostics.info(
                    Subsystem::VirtualCam,
                    "Открыта zero-copy секция разделяемой памяти Local\\PhoneCameraSharedFrame_v1.",
                );
                Some(Arc::new(p))
            }
            Err(err) => {
                diagnostics.error(
                    Subsystem::VirtualCam,
                    format!("Не удалось создать IPC-буфер виртуальной камеры: {err:#}"),
                );
                None
            }
        };

        let pipeline_settings = Arc::new(RwLock::new(PipelineSettings::default()));
        let vcam_enabled = Arc::new(AtomicBool::new(true));
        let latest_preview: Arc<RwLock<Option<BgraFrame>>> = Arc::new(RwLock::new(None));
        let stop_pipeline = Arc::new(AtomicBool::new(false));

        let user_settings = load_user_settings();
        let mut adb_cfg = AdbCaptureConfig::default();
        if let Some(path) = &user_settings.adb_executable {
            adb_cfg.adb_executable = path.clone();
        }
        if let Some(path) = &user_settings.scrcpy_executable {
            adb_cfg.scrcpy_executable = path.clone();
        }
        let adb_executable = adb_cfg.adb_executable.clone();
        let scrcpy_executable = adb_cfg.scrcpy_executable.clone();
        let (adb_session, encoded_rx) = AdbCaptureSession::spawn(adb_cfg, diagnostics.clone());

        let use_scrcpy_source = Arc::new(AtomicBool::new(false));
        let scrcpy_frame: Arc<RwLock<Option<(Arc<BgraFrame>, Instant)>>> =
            Arc::new(RwLock::new(None));
        let pipeline_worker = spawn_pipeline_worker(
            encoded_rx,
            Arc::clone(&pipeline_settings),
            Arc::clone(&vcam_enabled),
            Arc::clone(&latest_preview),
            Arc::clone(&use_scrcpy_source),
            Arc::clone(&scrcpy_frame),
            publisher,
            diagnostics.clone(),
            Arc::clone(&stop_pipeline),
            &assets_root,
        );

        let res = run_win32_event_loop(
            &assets_root,
            pipeline_settings,
            vcam_enabled,
            latest_preview,
            use_scrcpy_source,
            scrcpy_frame,
            adb_session,
            adb_executable,
            scrcpy_executable,
            diagnostics,
        );

        stop_pipeline.store(true, Ordering::Release);
        let _ = pipeline_worker.join();
        unsafe {
            CoUninitialize();
        }
        res
    }

    #[allow(clippy::too_many_arguments)]
    fn spawn_pipeline_worker(
        encoded_rx: Receiver<EncodedVideoChunk>,
        settings_lock: Arc<RwLock<PipelineSettings>>,
        vcam_enabled: Arc<AtomicBool>,
        latest_preview: Arc<RwLock<Option<BgraFrame>>>,
        use_scrcpy_source: Arc<AtomicBool>,
        scrcpy_frame: Arc<RwLock<Option<(Arc<BgraFrame>, Instant)>>>,
        publisher: Option<Arc<SharedFramePublisher>>,
        diag: DiagnosticsHub,
        stop_flag: Arc<AtomicBool>,
        assets_root: &Path,
    ) -> thread::JoinHandle<()> {
        let border_png = assets_root.join("ui/kenney_ui/blue_panel.png");
        let watermark_png = assets_root.join("ui/kenney_icons/phone.png");

        thread::Builder::new()
            .name("phonecam-obs-pipeline".into())
            .spawn(move || {
                let mut h264 = H264StreamDecoder::new().ok();
                if h264.is_none() {
                    diag.warn(
                        Subsystem::Decoder,
                        "OpenH264 недоступен, активен синтетический генератор кадров.",
                    );
                }
                let mut processor = VideoProcessor::new(
                    Some(border_png.as_path()),
                    Some(watermark_png.as_path()),
                );

                let mut last_live_frame: Option<(Arc<BgraFrame>, Instant)> = None;
                let mut tick = 0u64;
                let start_ts = Instant::now();
                let mut reg_probe_timer = Instant::now();

                while !stop_flag.load(Ordering::Acquire) {
                    let frame_start = Instant::now();
                    let cfg = settings_lock.read().clone();

                    // Вычитываем все накопившиеся H.264 пакеты из обычного ADB режима.
                    while let Ok(chunk) = encoded_rx.try_recv() {
                        if let Some(dec) = &mut h264 {
                            let frames = dec.push_bytes(&chunk.data);
                            if let Some(newest) = frames.into_iter().last() {
                                last_live_frame = Some((Arc::new(newest), Instant::now()));
                            }
                        }
                    }

                    let external_frame = if use_scrcpy_source.load(Ordering::Acquire) {
                        scrcpy_frame
                            .read()
                            .as_ref()
                            .filter(|(_, ts)| ts.elapsed() < Duration::from_millis(1200))
                            .map(|(frame, _)| Arc::clone(frame))
                    } else {
                        None
                    };
                    let adb_frame = last_live_frame
                        .as_ref()
                        .filter(|(_, ts)| ts.elapsed() < Duration::from_millis(1200))
                        .map(|(frame, _)| Arc::clone(frame));
                    let live_frame = external_frame.or(adb_frame);
                    let live_source = live_frame.is_some();

                    // Пока ждём телефон, не прожигаем CPU генерацией тестовой таблицы на 60 FPS.
                    let effective_fps = if live_source { cfg.output_fps.max(15) } else { 10 };
                    let frame_budget = Duration::from_micros(1_000_000 / effective_fps as u64);
                    let standby_frame = if live_source {
                        None
                    } else {
                        Some(Arc::new(BgraFrame::generate_standby_pattern(
                            cfg.output_width,
                            cfg.output_height,
                            tick,
                        )))
                    };
                    let source_frame = live_frame
                        .or(standby_frame)
                        .expect("live or standby frame must be available");

                    let (preview_bgra, vcam_bytes, stride) =
                        processor.process_frame(&source_frame, &cfg);

                    let stream_on = vcam_enabled.load(Ordering::Acquire);
                    if let Some(pub_ipc) = &publisher {
                        if stream_on {
                            let pts_100ns = (start_ts.elapsed().as_nanos() / 100) as u64;
                            let _ = pub_ipc.publish_frame(
                                cfg.vcam_format,
                                cfg.output_width,
                                cfg.output_height,
                                stride,
                                cfg.output_fps,
                                pts_100ns,
                                vcam_bytes,
                            );
                        } else {
                            pub_ipc.set_running(false);
                        }

                        let m = pub_ipc.metrics();
                        let latency_us = frame_start.elapsed().as_micros() as u64;
                        let reg_now = if reg_probe_timer.elapsed() >= Duration::from_secs(2) {
                            reg_probe_timer = Instant::now();
                            Some(check_vcam_com_registered())
                        } else {
                            None
                        };

                        diag.update_vcam(|v| {
                            if let Some(r) = reg_now {
                                v.com_registered = r;
                            }
                            v.stream_running = m.stream_running;
                            v.active_consumers = m.active_consumers;
                            v.pixel_format = cfg.vcam_format.label().to_string();
                            v.resolution = (cfg.output_width, cfg.output_height);
                            v.target_fps = cfg.output_fps;
                            v.frames_transmitted = m.frame_seq;
                            v.frames_dropped = m.frames_dropped;
                            v.last_frame_latency_us = latency_us;
                        });
                    }

                    *latest_preview.write() = Some(preview_bgra);
                    tick = tick.wrapping_add(1);

                    let elapsed = frame_start.elapsed();
                    if elapsed < frame_budget {
                        thread::sleep(frame_budget - elapsed);
                    }
                }
            })
            .expect("failed to spawn phonecam-obs-pipeline")
    }

    fn run_win32_event_loop(
        assets_root: &Path,
        pipeline_settings: Arc<RwLock<PipelineSettings>>,
        vcam_enabled: Arc<AtomicBool>,
        latest_preview: Arc<RwLock<Option<BgraFrame>>>,
        use_scrcpy_source: Arc<AtomicBool>,
        scrcpy_frame: Arc<RwLock<Option<(Arc<BgraFrame>, Instant)>>>,
        adb_session: AdbCaptureSession,
        adb_executable: String,
        scrcpy_executable: String,
        diagnostics: DiagnosticsHub,
    ) -> Result<()> {
        unsafe {
            let hinstance = GetModuleHandleW(None)?;
            let class_name = w!("PhoneCameraStudioWindowClass");

            let wc = WNDCLASSEXW {
                cbSize: std::mem::size_of::<WNDCLASSEXW>() as u32,
                style: CS_HREDRAW | CS_VREDRAW,
                lpfnWndProc: Some(studio_wnd_proc),
                hInstance: hinstance.into(),
                hIcon: LoadIconW(hinstance, windows::core::PCWSTR(1 as *const u16))
                    .unwrap_or_default(),
                hCursor: LoadCursorW(None, IDC_ARROW)?,
                hIconSm: LoadIconW(hinstance, windows::core::PCWSTR(1 as *const u16))
                    .unwrap_or_default(),
                lpszClassName: class_name,
                ..Default::default()
            };
            RegisterClassExW(&wc);

            let initial_w = 1440u32;
            let initial_h = 900u32;
            let hwnd = CreateWindowExW(
                WINDOW_EX_STYLE::default(),
                class_name,
                w!("Phone camera Studio — ADB -> OBS -> VirtualCam (Rust + Direct2D)"),
                WS_OVERLAPPEDWINDOW,
                CW_USEDEFAULT,
                CW_USEDEFAULT,
                initial_w as i32,
                initial_h as i32,
                None,
                None,
                hinstance,
                None,
            )
            .context("CreateWindowExW failed")?;

            // Показываем главное окно сразу, до загрузки PNG-атласов и создания Direct2D renderer.
            // Долгая инициализация текстур больше не выглядит как задержка старта без реакции.
            let _ = ShowWindow(hwnd, SW_SHOW);

            let mut client_rc = RECT::default();
            let _ = GetClientRect(hwnd, &mut client_rc);
            let cw = (client_rc.right - client_rc.left).max(640) as u32;
            let ch = (client_rc.bottom - client_rc.top).max(480) as u32;

            let renderer = Direct2dStudioRenderer::new(hwnd, cw, ch, assets_root)?;

            let mut ui_state = StudioUiState::default();
            ui_state.adb_executable = adb_executable;
            ui_state.scrcpy_executable = scrcpy_executable;
            let mut ctx = Box::new(WindowSharedContext {
                hwnd,
                renderer: Some(renderer),
                ui_state,
                pipeline_settings,
                vcam_enabled,
                use_scrcpy_source,
                scrcpy_frame,
                scrcpy_capture: None,
                adb_session,
                diagnostics,
                client_w: cw,
                client_h: ch,
            });

            SetWindowLongPtrW(hwnd, GWLP_USERDATA, (&mut *ctx as *mut WindowSharedContext) as isize);

            let mut msg = MSG::default();
            'main_loop: loop {
                while PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
                    if msg.message == windows::Win32::UI::WindowsAndMessaging::WM_QUIT {
                        break 'main_loop;
                    }
                    let _ = TranslateMessage(&msg);
                    DispatchMessageW(&msg);
                }

                if let Some(frame) = latest_preview.write().take() {
                    if let Some(r) = &mut ctx.renderer {
                        let _ = r.upload_preview_frame(&frame);
                    }
                }

                let cfg_snapshot = ctx.pipeline_settings.read().clone();
                if let Some(r) = &mut ctx.renderer {
                    let _ = r.render_frame(
                        ctx.client_w as f32,
                        ctx.client_h as f32,
                        &mut ctx.ui_state,
                        &cfg_snapshot,
                        &ctx.diagnostics,
                    );
                }

                thread::sleep(Duration::from_millis(16));
            }

            SetWindowLongPtrW(hwnd, GWLP_USERDATA, 0);
        }
        Ok(())
    }

    fn dispatch_ui_action(ctx: &mut WindowSharedContext, action: UiAction) {
        match action {
            UiAction::ReconnectAdb => {
                ctx.diagnostics.info(
                    Subsystem::Adb,
                    "Ручной перезапуск ADB-сессии по запросу пользователя.",
                );
                let br_bps = (ctx.ui_state.adb_bitrate_mbps * 1_000_000.0) as u32;
                ctx.adb_session.update_config(|c| c.bitrate_bps = br_bps);
            }
            UiAction::ChooseAdbExecutable => {
                if let Some(path) = choose_executable(ctx.hwnd, &ctx.ui_state.adb_executable, "Выберите adb.exe") {
                    ctx.ui_state.adb_executable = path.to_string_lossy().into_owned();
                    let value = ctx.ui_state.adb_executable.clone();
                    ctx.adb_session.update_config(|c| c.adb_executable = value.clone());
                    persist_user_paths(&ctx.ui_state.adb_executable, &ctx.ui_state.scrcpy_executable, &ctx.diagnostics);
                    ctx.diagnostics.info(Subsystem::Adb, format!("ADB executable: {value}"));
                }
            }
            UiAction::ChooseScrcpyExecutable => {
                if let Some(path) = choose_executable(ctx.hwnd, &ctx.ui_state.scrcpy_executable, "Выберите scrcpy.exe") {
                    ctx.ui_state.scrcpy_executable = path.to_string_lossy().into_owned();
                    let value = ctx.ui_state.scrcpy_executable.clone();
                    ctx.adb_session.update_config(|c| c.scrcpy_executable = value.clone());
                    persist_user_paths(&ctx.ui_state.adb_executable, &ctx.ui_state.scrcpy_executable, &ctx.diagnostics);
                    ctx.diagnostics.info(Subsystem::Adb, format!("scrcpy.exe: {value}"));
                }
            }
            UiAction::ToggleScrcpyCapture => {
                if ctx.scrcpy_capture.is_some() {
                    stop_scrcpy_capture(ctx);
                } else {
                    start_scrcpy_capture(ctx);
                }
            }
            UiAction::ToggleCameraFacing => {
                ctx.ui_state.adb_facing = match ctx.ui_state.adb_facing {
                    CameraFacing::Back => CameraFacing::Front,
                    CameraFacing::Front => CameraFacing::Back,
                };
                let facing = ctx.ui_state.adb_facing;
                ctx.diagnostics.info(
                    Subsystem::Adb,
                    format!("Переключение модуля камеры смартфона: {facing:?}"),
                );
                ctx.adb_session.update_config(|c| c.camera_facing = facing);
            }
            UiAction::CycleCapturePreset => {
                ctx.ui_state.adb_resolution_preset_idx =
                    (ctx.ui_state.adb_resolution_preset_idx + 1) % CAPTURE_PRESETS.len();
                let (w, h, fps, label) = CAPTURE_PRESETS[ctx.ui_state.adb_resolution_preset_idx];
                {
                    let mut s = ctx.pipeline_settings.write();
                    s.output_width = w;
                    s.output_height = h;
                    s.output_fps = fps;
                }
                ctx.adb_session.update_config(|c| {
                    c.capture_width = w;
                    c.capture_height = h;
                    c.target_fps = fps;
                });
                ctx.diagnostics.info(
                    Subsystem::Pipeline,
                    format!("Установлен профиль видеопотока: {label}"),
                );
            }
            UiAction::CycleTransportMode => {
                ctx.ui_state.adb_transport_mode = match ctx.ui_state.adb_transport_mode {
                    TransportMode::Auto => TransportMode::Usb,
                    TransportMode::Usb => TransportMode::TcpIp,
                    TransportMode::TcpIp => TransportMode::Auto,
                };
                let mode = ctx.ui_state.adb_transport_mode;
                ctx.adb_session.update_config(|c| c.transport_mode = mode);
                ctx.diagnostics.info(
                    Subsystem::Adb,
                    format!("Выбран транспорт ADB: {mode:?}"),
                );
            }
            UiAction::CycleVcamFormat => {
                let fmt = ctx.pipeline_settings.read().vcam_format;
                ctx.diagnostics.info(
                    Subsystem::VirtualCam,
                    format!(
                        "Формат кадров виртуальной камеры 'Phone camera' переключён на {}",
                        fmt.label()
                    ),
                );
            }
            UiAction::ToggleVirtualCamStream => {
                let enabled = ctx.ui_state.vcam_streaming_enabled;
                ctx.vcam_enabled.store(enabled, Ordering::Release);
                ctx.diagnostics.info(
                    Subsystem::VirtualCam,
                    if enabled {
                        "Трансляция в виртуальную камеру 'Phone camera' ЗАПУЩЕНА."
                    } else {
                        "Трансляция в виртуальную камеру 'Phone camera' ПРИОСТАНОВЛЕНА."
                    },
                );
            }
            UiAction::RegisterVcamDll => {
                trigger_vcam_registration(&ctx.diagnostics);
            }
            UiAction::ResetTransform => {
                ctx.diagnostics
                    .info(Subsystem::Pipeline, "Трансформации OBS сброшены по умолчанию.");
            }
            UiAction::ResetColorFilters => {
                ctx.diagnostics
                    .info(Subsystem::Pipeline, "Фильтры цветокоррекции сброшены в нейтраль.");
            }
            UiAction::ClearConsole => {}
        }
    }

    fn trigger_vcam_registration(diag: &DiagnosticsHub) {
        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(Path::to_path_buf))
            .unwrap_or_else(|| PathBuf::from("."));
        let dll_path = exe_dir.join("phone_camera_vcam.dll");

        if !dll_path.exists() {
            diag.error(
                Subsystem::VirtualCam,
                format!(
                    "Файл '{}' не найден рядом с приложением. Соберите workspace: cargo build --release",
                    dll_path.display()
                ),
            );
            return;
        }

        diag.info(
            Subsystem::VirtualCam,
            format!("Запуск регистрации COM-сервера '{}'...", dll_path.display()),
        );
        let ps_arg = format!(
            "Start-Process regsvr32.exe -Verb RunAs -Wait -ArgumentList '/s \"{0}\"'",
            dll_path.display()
        );
        match Command::new("powershell.exe")
            .args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", &ps_arg])
            .spawn()
        {
            Ok(_) => diag.info(
                Subsystem::VirtualCam,
                "Команда regsvr32 отправлена (подтвердите запрос UAC при появлении).",
            ),
            Err(err) => diag.error(
                Subsystem::VirtualCam,
                format!("Ошибка вызова powershell/regsvr32: {err}"),
            ),
        }
    }

    unsafe extern "system" fn studio_wnd_proc(
        hwnd: HWND,
        msg: u32,
        wparam: WPARAM,
        lparam: LPARAM,
    ) -> LRESULT {
        let ptr = GetWindowLongPtrW(hwnd, GWLP_USERDATA) as *mut WindowSharedContext;
        if ptr.is_null() {
            return DefWindowProcW(hwnd, msg, wparam, lparam);
        }
        let ctx = &mut *ptr;

        match msg {
            WM_SIZE => {
                let w = (lparam.0 as u32) & 0xFFFF;
                let h = ((lparam.0 as u32) >> 16) & 0xFFFF;
                ctx.client_w = w.max(1);
                ctx.client_h = h.max(1);
                if let Some(r) = &mut ctx.renderer {
                    r.resize(ctx.client_w, ctx.client_h);
                }
                LRESULT(0)
            }
            WM_ERASEBKGND => LRESULT(1),
            WM_MOUSEMOVE => {
                let x = (lparam.0 as i16) as f32;
                let y = ((lparam.0 >> 16) as i16) as f32;
                let mut settings = ctx.pipeline_settings.write();
                ctx.ui_state.on_mouse_move(x, y, &mut settings);
                LRESULT(0)
            }
            WM_LBUTTONDOWN => {
                let _ = SetCapture(hwnd);
                let x = (lparam.0 as i16) as f32;
                let y = ((lparam.0 >> 16) as i16) as f32;
                let action = {
                    let mut settings = ctx.pipeline_settings.write();
                    ctx.ui_state
                        .on_left_down(x, y, &mut settings, &ctx.diagnostics)
                };
                if let Some(act) = action {
                    dispatch_ui_action(ctx, act);
                }
                LRESULT(0)
            }
            WM_LBUTTONUP => {
                let _ = ReleaseCapture();
                ctx.ui_state.on_left_up();
                LRESULT(0)
            }
            WM_MOUSEWHEEL => {
                let delta = ((wparam.0 >> 16) as i16) / 120;
                if delta > 0 {
                    ctx.ui_state.console_scroll_offset = ctx
                        .ui_state
                        .console_scroll_offset
                        .saturating_add(delta as usize * 2)
                        .min(ctx.ui_state.console_scroll_max);
                } else if delta < 0 {
                    ctx.ui_state.console_scroll_offset = ctx
                        .ui_state
                        .console_scroll_offset
                        .saturating_sub((-delta) as usize * 2);
                }
                LRESULT(0)
            }
            WM_PAINT => DefWindowProcW(hwnd, msg, wparam, lparam),
            WM_DESTROY => {
                PostQuitMessage(0);
                LRESULT(0)
            }
            _ => DefWindowProcW(hwnd, msg, wparam, lparam),
        }
    }
}
