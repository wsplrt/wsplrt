//! Аппаратный Direct2D + DirectWrite рендерер интерфейса `Phone camera`.
//!
//! Соблюдает строгое архитектурное правило:
//! - Все панели, вкладки, кнопки, ползунки, чекбоксы, рамки и индикаторы рисуются
//!   **исключительно через `ID2D1RenderTarget::DrawBitmap`** из открытых текстурных паков:
//!   1) `TGUI Black` (`Black.png` + `Black.txt`, лицензия Zlib);
//!   2) `Kenney UI Pack` (`grey_panel.png`, `blue_panel.png`, `blue_button00.png`, `green_button00.png`, CC0-1.0);
//!   3) `Kenney Game Icons` (`phone.png`, `video.png`, `contrast.png`, `gear.png`, `trashcan.png` и др., CC0-1.0).
//! - Процедурные векторные примитивы (`DrawRoundedRectangle`, `DrawEllipse`, кастомные шейпы) НЕ используются.
//! - `DirectWrite` (`IDWriteTextFormat` + `DrawText`) отвечает только за подписи и строки диагностической консоли.

#![cfg(windows)]

use crate::theme_atlas::{
    AtlasSpriteSlice, TguiAtlasTheme, UiRect, compute_nine_slice_patches,
};
use crate::widgets::{
    CAPTURE_PRESETS, CheckboxId, ConsoleFilterToggle, HitRegionButton, HitRegionSlider,
    InspectorTab, SliderId, SliderSpec, StudioUiState, UiAction,
};
use anyhow::{Context, Result};
use phonecam_adb::TransportMode;
use phonecam_diagnostics::{AdbServerState, DiagnosticsHub, LogLevel};
use phonecam_pipeline::{BgraFrame, PipelineSettings};
use std::collections::HashMap;
use std::ffi::c_void;
use std::io::Cursor;
use std::path::Path;
use windows::core::{PCWSTR, w};
use windows::Win32::Foundation::HWND;
use windows::Win32::Graphics::Direct2D::Common::{
    D2D_RECT_F, D2D_SIZE_U, D2D1_ALPHA_MODE_IGNORE, D2D1_ALPHA_MODE_PREMULTIPLIED, D2D1_COLOR_F,
    D2D1_PIXEL_FORMAT,
};
use windows::Win32::Graphics::Direct2D::{
    D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, D2D1_BITMAP_INTERPOLATION_MODE_NEAREST_NEIGHBOR,
    D2D1_BITMAP_PROPERTIES, D2D1_DRAW_TEXT_OPTIONS_CLIP, D2D1_FACTORY_TYPE_SINGLE_THREADED,
    D2D1_HWND_RENDER_TARGET_PROPERTIES, D2D1_PRESENT_OPTIONS_NONE, D2D1_RENDER_TARGET_PROPERTIES,
    D2D1_RENDER_TARGET_TYPE_DEFAULT, D2D1CreateFactory, ID2D1Bitmap, ID2D1Factory,
    ID2D1HwndRenderTarget, ID2D1SolidColorBrush,
};
use windows::Win32::Graphics::DirectWrite::{
    DWRITE_FACTORY_TYPE_SHARED, DWRITE_FONT_STRETCH_NORMAL, DWRITE_FONT_STYLE_NORMAL,
    DWRITE_FONT_WEIGHT_BOLD, DWRITE_FONT_WEIGHT_REGULAR, DWRITE_FONT_WEIGHT_SEMI_BOLD,
    DWRITE_MEASURING_MODE_NATURAL, DWRITE_PARAGRAPH_ALIGNMENT_CENTER,
    DWRITE_TEXT_ALIGNMENT_CENTER, DWRITE_TEXT_ALIGNMENT_LEADING, DWRITE_TEXT_ALIGNMENT_TRAILING,
    DWriteCreateFactory, IDWriteFactory, IDWriteTextFormat,
};
use windows::Win32::Graphics::Dxgi::Common::DXGI_FORMAT_B8G8R8A8_UNORM;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum IconKey {
    Phone,
    Video,
    Signal,
    Contrast,
    Gear,
    Wrench,
    ZoomIn,
    Return,
    Trashcan,
    Warning,
    Exclamation,
    Information,
    Checkmark,
    Cross,
    Power,
    Forward,
    Stop,
}

struct LoadedTexturePack {
    tgui_atlas: ID2D1Bitmap,
    kenney_grey_panel: ID2D1Bitmap,
    kenney_blue_panel: ID2D1Bitmap,
    kenney_blue_btn: ID2D1Bitmap,
    kenney_green_btn: ID2D1Bitmap,
    icons: HashMap<IconKey, ID2D1Bitmap>,
}

pub struct Direct2dStudioRenderer {
    #[allow(dead_code)]
    d2d_factory: ID2D1Factory,
    #[allow(dead_code)]
    dwrite_factory: IDWriteFactory,
    rt: ID2D1HwndRenderTarget,
    theme: TguiAtlasTheme,
    textures: LoadedTexturePack,
    preview_bitmap: Option<(u32, u32, ID2D1Bitmap)>,

    font_title: IDWriteTextFormat,
    font_ui: IDWriteTextFormat,
    font_ui_center: IDWriteTextFormat,
    font_ui_right: IDWriteTextFormat,
    font_mono: IDWriteTextFormat,

    brush_text_primary: ID2D1SolidColorBrush,
    brush_text_muted: ID2D1SolidColorBrush,
    brush_text_accent: ID2D1SolidColorBrush,
    brush_text_ok: ID2D1SolidColorBrush,
    brush_text_warn: ID2D1SolidColorBrush,
    brush_text_err: ID2D1SolidColorBrush,
}

impl Direct2dStudioRenderer {
    pub fn new(hwnd: HWND, width: u32, height: u32, assets_root: &Path) -> Result<Self> {
        unsafe {
            let d2d_factory: ID2D1Factory =
                D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, None)
                    .context("D2D1CreateFactory failed")?;

            let dwrite_factory: IDWriteFactory = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED)
                .context("DWriteCreateFactory failed")?;

            let rt_props = D2D1_RENDER_TARGET_PROPERTIES {
                r#type: D2D1_RENDER_TARGET_TYPE_DEFAULT,
                pixelFormat: D2D1_PIXEL_FORMAT {
                    format: DXGI_FORMAT_B8G8R8A8_UNORM,
                    alphaMode: D2D1_ALPHA_MODE_PREMULTIPLIED,
                },
                dpiX: 96.0,
                dpiY: 96.0,
                ..Default::default()
            };
            let hwnd_props = D2D1_HWND_RENDER_TARGET_PROPERTIES {
                hwnd,
                pixelSize: D2D_SIZE_U {
                    width: width.max(64),
                    height: height.max(64),
                },
                presentOptions: D2D1_PRESENT_OPTIONS_NONE,
            };

            let rt = d2d_factory
                .CreateHwndRenderTarget(&rt_props, &hwnd_props)
                .context("CreateHwndRenderTarget failed")?;

            let black_txt_path = assets_root.join("ui/tgui_black/Black.txt");
            let theme = std::fs::read_to_string(&black_txt_path)
                .map(|s| TguiAtlasTheme::parse_black_txt(&s))
                .unwrap_or_else(|_| TguiAtlasTheme::builtin_tgui_black_fallback());

            let textures = load_open_source_textures(&rt, assets_root)?;

            let font_title = create_text_format(
                &dwrite_factory,
                w!("Segoe UI"),
                15.0,
                DWRITE_FONT_WEIGHT_BOLD,
                DWRITE_TEXT_ALIGNMENT_LEADING,
            )?;
            let font_ui = create_text_format(
                &dwrite_factory,
                w!("Segoe UI"),
                13.0,
                DWRITE_FONT_WEIGHT_SEMI_BOLD,
                DWRITE_TEXT_ALIGNMENT_LEADING,
            )?;
            let font_ui_center = create_text_format(
                &dwrite_factory,
                w!("Segoe UI"),
                12.5,
                DWRITE_FONT_WEIGHT_SEMI_BOLD,
                DWRITE_TEXT_ALIGNMENT_CENTER,
            )?;
            let font_ui_right = create_text_format(
                &dwrite_factory,
                w!("Consolas"),
                12.5,
                DWRITE_FONT_WEIGHT_REGULAR,
                DWRITE_TEXT_ALIGNMENT_TRAILING,
            )?;
            let font_mono = create_text_format(
                &dwrite_factory,
                w!("Consolas"),
                12.0,
                DWRITE_FONT_WEIGHT_REGULAR,
                DWRITE_TEXT_ALIGNMENT_LEADING,
            )?;

            let brush_text_primary = create_brush(&rt, 0.92, 0.95, 0.98, 1.0)?;
            let brush_text_muted = create_brush(&rt, 0.62, 0.67, 0.74, 1.0)?;
            let brush_text_accent = create_brush(&rt, 0.45, 0.76, 1.0, 1.0)?;
            let brush_text_ok = create_brush(&rt, 0.34, 0.88, 0.52, 1.0)?;
            let brush_text_warn = create_brush(&rt, 0.98, 0.78, 0.28, 1.0)?;
            let brush_text_err = create_brush(&rt, 0.98, 0.40, 0.42, 1.0)?;

            Ok(Self {
                d2d_factory,
                dwrite_factory,
                rt,
                theme,
                textures,
                preview_bitmap: None,
                font_title,
                font_ui,
                font_ui_center,
                font_ui_right,
                font_mono,
                brush_text_primary,
                brush_text_muted,
                brush_text_accent,
                brush_text_ok,
                brush_text_warn,
                brush_text_err,
            })
        }
    }

    pub fn resize(&mut self, width: u32, height: u32) {
        if width == 0 || height == 0 {
            return;
        }
        unsafe {
            let _ = self.rt.Resize(&D2D_SIZE_U { width, height });
        }
    }

    pub fn upload_preview_frame(&mut self, frame: &BgraFrame) -> Result<()> {
        if frame.width == 0 || frame.height == 0 {
            return Ok(());
        }
        let recreate = match &self.preview_bitmap {
            Some((w, h, _)) => *w != frame.width || *h != frame.height,
            None => true,
        };

        unsafe {
            if recreate {
                let props = D2D1_BITMAP_PROPERTIES {
                    pixelFormat: D2D1_PIXEL_FORMAT {
                        format: DXGI_FORMAT_B8G8R8A8_UNORM,
                        alphaMode: D2D1_ALPHA_MODE_IGNORE,
                    },
                    dpiX: 96.0,
                    dpiY: 96.0,
                };
                let bmp = self.rt.CreateBitmap(
                    D2D_SIZE_U {
                        width: frame.width,
                        height: frame.height,
                    },
                    Some(frame.data.as_ptr() as *const c_void),
                    frame.width * 4,
                    &props,
                )?;
                self.preview_bitmap = Some((frame.width, frame.height, bmp));
            } else if let Some((_, _, bmp)) = &self.preview_bitmap {
                bmp.CopyFromMemory(
                    None,
                    frame.data.as_ptr() as *const c_void,
                    frame.width * 4,
                )?;
            }
        }
        Ok(())
    }

    pub fn render_frame(
        &mut self,
        viewport_w: f32,
        viewport_h: f32,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
        diag: &DiagnosticsHub,
    ) -> Result<()> {
        ui.begin_frame_hit_regions();

        unsafe {
            self.rt.BeginDraw();
            let clear = D2D1_COLOR_F {
                r: 0.055,
                g: 0.067,
                b: 0.090,
                a: 1.0,
            };
            self.rt.Clear(Some(&clear));

            let pad = 10.0;
            let topbar_h = 48.0;
            let console_h = (viewport_h * 0.29).clamp(190.0, 290.0);
            let inspector_w = (viewport_w * 0.33).clamp(360.0, 460.0);

            let topbar_rect = UiRect::from_xywh(pad, pad, viewport_w - 2.0 * pad, topbar_h);
            let main_top = topbar_rect.bottom + pad;
            let main_h = (viewport_h - main_top - console_h - 2.0 * pad).max(180.0);

            let preview_rect = UiRect::from_xywh(
                pad,
                main_top,
                (viewport_w - inspector_w - 3.0 * pad).max(240.0),
                main_h,
            );
            let inspector_rect = UiRect::from_xywh(
                preview_rect.right + pad,
                main_top,
                inspector_w,
                main_h,
            );
            let console_rect = UiRect::from_xywh(
                pad,
                main_top + main_h + pad,
                viewport_w - 2.0 * pad,
                console_h,
            );

            self.draw_top_toolbar(topbar_rect, ui, settings, diag);
            self.draw_preview_stage(preview_rect, settings, diag);
            self.draw_inspector_dock(inspector_rect, ui, settings);
            self.draw_diagnostic_console_dock(console_rect, ui, diag);

            self.rt
                .EndDraw(None, None)
                .context("Direct2D EndDraw failed")?;
        }
        Ok(())
    }

    unsafe fn draw_top_toolbar(
        &self,
        rect: UiRect,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
        diag: &DiagnosticsHub,
    ) {
        self.draw_tgui_9slice("ChatBox.TextureBackground", rect, 0.96);

        // Иконка камеры и заголовок студии
        self.draw_icon(
            IconKey::Video,
            UiRect::from_xywh(rect.left + 12.0, rect.top + 10.0, 28.0, 28.0),
            1.0,
        );
        self.draw_text(
            "PHONE CAMERA STUDIO  //  ADB -> OBS -> DirectShow 'Phone camera'",
            UiRect::from_xywh(rect.left + 48.0, rect.top + 4.0, 440.0, rect.height() - 8.0),
            &self.font_title,
            &self.brush_text_primary,
        );

        let btn_y = rect.top + 7.0;
        let btn_h = rect.height() - 14.0;
        let mut cursor_x = rect.right - 12.0;

        // 1. Главная кнопка запуска/остановки потока в виртуальную камеру "Phone camera"
        let vcam_w = 195.0;
        cursor_x -= vcam_w;
        let vcam_btn = UiRect::from_xywh(cursor_x, btn_y, vcam_w, btn_h);
        let vcam_bmp = if ui.vcam_streaming_enabled {
            &self.textures.kenney_green_btn
        } else {
            &self.textures.kenney_blue_btn
        };
        self.draw_kenney_9slice_button(vcam_bmp, vcam_btn, ui);
        self.draw_icon(
            if ui.vcam_streaming_enabled {
                IconKey::Forward
            } else {
                IconKey::Stop
            },
            UiRect::from_xywh(vcam_btn.left + 10.0, vcam_btn.top + 6.0, 22.0, 22.0),
            1.0,
        );
        let vcam_lbl = if ui.vcam_streaming_enabled {
            "Phone camera: LIVE"
        } else {
            "Phone camera: PAUSED"
        };
        self.draw_text(
            vcam_lbl,
            UiRect::from_xywh(vcam_btn.left + 34.0, vcam_btn.top, vcam_w - 40.0, btn_h),
            &self.font_ui_center,
            &self.brush_text_primary,
        );
        ui.button_hits.push(HitRegionButton {
            rect: vcam_btn,
            action: UiAction::ToggleVirtualCamStream,
        });

        // 2. Переключатель формата пикселей (NV12 / YUY2 / RGB32)
        cursor_x -= 126.0;
        let fmt_rect = UiRect::from_xywh(cursor_x, btn_y, 118.0, btn_h);
        self.draw_atlas_button(
            fmt_rect,
            &format!("FMT: {}", settings.vcam_format.label()),
            Some(IconKey::Gear),
            ui,
        );
        ui.button_hits.push(HitRegionButton {
            rect: fmt_rect,
            action: UiAction::CycleVcamFormat,
        });

        // 3. Пресет разрешения/FPS
        cursor_x -= 136.0;
        let preset_rect = UiRect::from_xywh(cursor_x, btn_y, 128.0, btn_h);
        let preset_name = CAPTURE_PRESETS[ui.adb_resolution_preset_idx % CAPTURE_PRESETS.len()].3;
        self.draw_atlas_button(preset_rect, preset_name, Some(IconKey::ZoomIn), ui);
        ui.button_hits.push(HitRegionButton {
            rect: preset_rect,
            action: UiAction::CycleCapturePreset,
        });

        // 4. Камера смартфона Back / Front
        cursor_x -= 118.0;
        let cam_rect = UiRect::from_xywh(cursor_x, btn_y, 110.0, btn_h);
        let cam_txt = match ui.adb_facing {
            phonecam_adb::CameraFacing::Back => "Cam: BACK",
            phonecam_adb::CameraFacing::Front => "Cam: FRONT",
        };
        self.draw_atlas_button(cam_rect, cam_txt, Some(IconKey::Phone), ui);
        ui.button_hits.push(HitRegionButton {
            rect: cam_rect,
            action: UiAction::ToggleCameraFacing,
        });

        // 5. Переподключение ADB
        cursor_x -= 134.0;
        let adb_rect = UiRect::from_xywh(cursor_x, btn_y, 126.0, btn_h);
        let adb_snap = diag.adb_snapshot();
        let adb_icon = if adb_snap.session_active {
            IconKey::Signal
        } else {
            IconKey::Return
        };
        self.draw_atlas_button(adb_rect, "ADB Reconnect", Some(adb_icon), ui);
        ui.button_hits.push(HitRegionButton {
            rect: adb_rect,
            action: UiAction::ReconnectAdb,
        });
    }

    unsafe fn draw_preview_stage(
        &self,
        rect: UiRect,
        settings: &PipelineSettings,
        diag: &DiagnosticsHub,
    ) {
        self.draw_tgui_9slice("ChatBox.TextureBackground", rect, 0.98);

        let header_rect = UiRect::from_xywh(rect.left + 4.0, rect.top + 4.0, rect.width() - 8.0, 28.0);
        self.draw_tgui_9slice("ChildWindow.TextureTitleBar", header_rect, 0.95);
        self.draw_icon(
            IconKey::Video,
            UiRect::from_xywh(header_rect.left + 8.0, header_rect.top + 4.0, 20.0, 20.0),
            0.9,
        );

        let adb = diag.adb_snapshot();
        let src_desc = match (&adb.device_serial, adb.session_active) {
            (Some(ser), true) => format!(
                "ПРОГРАММНЫЙ ПРЕВЬЮ (LIVE ADB: {} · {:.0} FPS · {} kbps)",
                ser, adb.measured_fps, adb.bitrate_kbps
            ),
            _ => "ПРОГРАММНЫЙ ПРЕВЬЮ (STANDBY ГЕНЕРАТОР — ОЖИДАНИЕ КАМЕРЫ ПО ADB)".to_string(),
        };
        self.draw_text(
            &src_desc,
            UiRect::from_xywh(
                header_rect.left + 34.0,
                header_rect.top,
                header_rect.width() - 42.0,
                header_rect.height(),
            ),
            &self.font_ui,
            &self.brush_text_accent,
        );

        let stage = UiRect::new(
            rect.left + 12.0,
            header_rect.bottom + 8.0,
            rect.right - 12.0,
            rect.bottom - 12.0,
        );

        if let Some((fw, fh, bmp)) = &self.preview_bitmap {
            let aspect = (*fw as f32) / (*fh as f32).max(1.0);
            let mut draw_w = stage.width();
            let mut draw_h = draw_w / aspect;
            if draw_h > stage.height() {
                draw_h = stage.height();
                draw_w = draw_h * aspect;
            }
            let dx = stage.left + (stage.width() - draw_w) * 0.5;
            let dy = stage.top + (stage.height() - draw_h) * 0.5;
            let dst = to_d2d_rect(UiRect::from_xywh(dx, dy, draw_w, draw_h));
            self.rt
                .DrawBitmap(bmp, Some(&dst), 1.0, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, None);
        }

        // Нижняя информационная плашка поверх превью (9-slice из открытого пакета)
        let pill = UiRect::from_xywh(stage.left + 8.0, stage.bottom - 30.0, 360.0, 24.0);
        self.draw_tgui_9slice("EditBox.Texture", pill, 0.82);
        let info = format!(
            "Out: {}x{} @ {} FPS  |  VCam: Phone camera ({})",
            settings.output_width,
            settings.output_height,
            settings.output_fps,
            settings.vcam_format.label()
        );
        self.draw_text(
            &info,
            pill.inset(10.0, 2.0),
            &self.font_mono,
            &self.brush_text_primary,
        );
    }

    unsafe fn draw_inspector_dock(
        &self,
        rect: UiRect,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
    ) {
        self.draw_tgui_9slice("ChatBox.TextureBackground", rect, 0.98);

        // Вкладки инспектора на спрайтах Tabs.TextureTab / Tabs.TextureSelectedTab
        let tabs = [
            (InspectorTab::Transform, "OBS Transform", IconKey::ZoomIn),
            (InspectorTab::ColorFilters, "Color & Filters", IconKey::Contrast),
            (InspectorTab::OverlaysAndAdb, "Layers & ADB", IconKey::Gear),
        ];
        let tab_w = (rect.width() - 16.0) / (tabs.len() as f32);
        for (i, (tab_kind, title, icon)) in tabs.iter().enumerate() {
            let t_rect = UiRect::from_xywh(
                rect.left + 8.0 + (i as f32) * tab_w,
                rect.top + 8.0,
                tab_w - 4.0,
                32.0,
            );
            let key = if ui.active_tab == *tab_kind {
                "Tabs.TextureSelectedTab"
            } else {
                "Tabs.TextureTab"
            };
            self.draw_tgui_9slice(key, t_rect, 1.0);
            self.draw_icon(
                *icon,
                UiRect::from_xywh(t_rect.left + 8.0, t_rect.top + 7.0, 18.0, 18.0),
                0.95,
            );
            self.draw_text(
                title,
                UiRect::from_xywh(t_rect.left + 28.0, t_rect.top, t_rect.width() - 32.0, 32.0),
                &self.font_ui,
                &self.brush_text_primary,
            );
            ui.tab_hits.push((t_rect, *tab_kind));
        }

        let body = UiRect::new(rect.left + 14.0, rect.top + 48.0, rect.right - 14.0, rect.bottom - 12.0);
        match ui.active_tab {
            InspectorTab::Transform => self.draw_transform_tab(body, ui, settings),
            InspectorTab::ColorFilters => self.draw_color_tab(body, ui, settings),
            InspectorTab::OverlaysAndAdb => self.draw_overlays_adb_tab(body, ui, settings),
        }
    }

    unsafe fn draw_transform_tab(
        &self,
        body: UiRect,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
    ) {
        let specs = [
            SliderSpec { id: SliderId::Scale, label: "Масштаб (Scale)", min: 0.20, max: 3.00, unit: "x" },
            SliderSpec { id: SliderId::OffsetX, label: "Позиция X", min: -960.0, max: 960.0, unit: " px" },
            SliderSpec { id: SliderId::OffsetY, label: "Позиция Y", min: -540.0, max: 540.0, unit: " px" },
            SliderSpec { id: SliderId::Rotation, label: "Поворот (Angle)", min: -180.0, max: 180.0, unit: "°" },
            SliderSpec { id: SliderId::CropHorizontal, label: "Кадрирование L/R", min: 0.0, max: 480.0, unit: " px" },
            SliderSpec { id: SliderId::CropVertical, label: "Кадрирование T/B", min: 0.0, max: 320.0, unit: " px" },
        ];

        let mut y = body.top + 2.0;
        for spec in &specs {
            self.draw_atlas_slider(body.left, y, body.width(), spec, ui, settings);
            y += 42.0;
        }

        y += 6.0;
        let half_w = (body.width() - 10.0) * 0.5;
        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left, y, half_w, 28.0),
            "Flip Horizontal",
            settings.transform.flip_horizontal,
            CheckboxId::FlipHorizontal,
            ui,
        );
        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left + half_w + 10.0, y, half_w, 28.0),
            "Flip Vertical",
            settings.transform.flip_vertical,
            CheckboxId::FlipVertical,
            ui,
        );

        y += 38.0;
        if y + 32.0 <= body.bottom {
            let reset_rect = UiRect::from_xywh(body.left, y, body.width(), 32.0);
            self.draw_atlas_button(
                reset_rect,
                "Сбросить трансформации сцены",
                Some(IconKey::Return),
                ui,
            );
            ui.button_hits.push(HitRegionButton {
                rect: reset_rect,
                action: UiAction::ResetTransform,
            });
        }
    }

    unsafe fn draw_color_tab(
        &self,
        body: UiRect,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
    ) {
        let mut y = body.top;
        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left, y, body.width() * 0.58, 26.0),
            "Цветокоррекция активна",
            settings.color.enabled,
            CheckboxId::EnableColorFilters,
            ui,
        );
        let reset_btn = UiRect::from_xywh(body.left + body.width() * 0.60, y - 2.0, body.width() * 0.40, 28.0);
        self.draw_atlas_button(reset_btn, "Сброс", Some(IconKey::Return), ui);
        ui.button_hits.push(HitRegionButton {
            rect: reset_btn,
            action: UiAction::ResetColorFilters,
        });
        y += 34.0;

        let specs = [
            SliderSpec { id: SliderId::Brightness, label: "Яркость (Brightness)", min: -0.60, max: 0.60, unit: "" },
            SliderSpec { id: SliderId::Contrast, label: "Контраст (Contrast)", min: 0.30, max: 2.20, unit: "x" },
            SliderSpec { id: SliderId::Saturation, label: "Насыщенность (Sat)", min: 0.00, max: 2.50, unit: "x" },
            SliderSpec { id: SliderId::Gamma, label: "Гамма (Gamma)", min: 0.40, max: 2.40, unit: "" },
            SliderSpec { id: SliderId::Temperature, label: "Температура ББ", min: 2800.0, max: 9500.0, unit: " K" },
            SliderSpec { id: SliderId::Tint, label: "Оттенок (Tint G/M)", min: -1.00, max: 1.00, unit: "" },
            SliderSpec { id: SliderId::Sharpness, label: "Резкость (Unsharp)", min: 0.00, max: 1.50, unit: "" },
        ];

        for spec in &specs {
            if y + 36.0 > body.bottom {
                break;
            }
            self.draw_atlas_slider(body.left, y, body.width(), spec, ui, settings);
            y += 38.0;
        }
    }

    unsafe fn draw_overlays_adb_tab(
        &self,
        body: UiRect,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
    ) {
        let mut y = body.top + 2.0;

        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left, y, body.width(), 26.0),
            "Слой 1: Декоративная 9-slice рамка (Kenney Panel)",
            settings.overlay.enable_frame_border,
            CheckboxId::EnableFrameBorder,
            ui,
        );
        y += 30.0;
        self.draw_atlas_slider(
            body.left,
            y,
            body.width(),
            &SliderSpec {
                id: SliderId::BorderOpacity,
                label: "Прозрачность рамки",
                min: 0.1,
                max: 1.0,
                unit: "",
            },
            ui,
            settings,
        );
        y += 42.0;

        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left, y, body.width(), 26.0),
            "Слой 2: Водяной знак / иконка смартфона",
            settings.overlay.enable_watermark_logo,
            CheckboxId::EnableWatermarkLogo,
            ui,
        );
        y += 30.0;
        self.draw_atlas_slider(
            body.left,
            y,
            body.width(),
            &SliderSpec {
                id: SliderId::WatermarkOpacity,
                label: "Прозрачность логотипа",
                min: 0.1,
                max: 1.0,
                unit: "",
            },
            ui,
            settings,
        );
        y += 42.0;

        self.draw_atlas_checkbox(
            UiRect::from_xywh(body.left, y, body.width(), 26.0),
            "Слой 3: Художественная виньетка (Mask)",
            settings.overlay.enable_vignette_mask,
            CheckboxId::EnableVignetteMask,
            ui,
        );
        y += 30.0;
        self.draw_atlas_slider(
            body.left,
            y,
            body.width(),
            &SliderSpec {
                id: SliderId::VignetteStrength,
                label: "Сила затемнения краёв",
                min: 0.0,
                max: 1.0,
                unit: "",
            },
            ui,
            settings,
        );
        y += 44.0;

        if y + 72.0 <= body.bottom {
            let mode_lbl = match ui.adb_transport_mode {
                TransportMode::Auto => "Режим ADB: АВТО (USB + Wi-Fi)",
                TransportMode::Usb => "Режим ADB: ТОЛЬКО USB",
                TransportMode::TcpIp => "Режим ADB: Wi-Fi TCP (:5555)",
            };
            let tr_btn = UiRect::from_xywh(body.left, y, body.width(), 30.0);
            self.draw_atlas_button(tr_btn, mode_lbl, Some(IconKey::Signal), ui);
            ui.button_hits.push(HitRegionButton {
                rect: tr_btn,
                action: UiAction::CycleTransportMode,
            });
            y += 36.0;

            self.draw_atlas_slider(
                body.left,
                y,
                body.width(),
                &SliderSpec {
                    id: SliderId::AdbBitrateMbps,
                    label: "Целевой битрейт H.264 по ADB",
                    min: 2.0,
                    max: 24.0,
                    unit: " Mbps",
                },
                ui,
                settings,
            );
            y += 42.0;
        }

        if y + 88.0 <= body.bottom {
            let adb_label = if ui.adb_executable.is_empty() || ui.adb_executable == "adb" {
                "ADB: поиск в PATH".to_string()
            } else {
                format!("ADB: {}", ui.adb_executable)
            };
            let scrcpy_label = if ui.scrcpy_executable.is_empty() {
                "scrcpy.exe: не выбран".to_string()
            } else {
                format!("scrcpy: {}", ui.scrcpy_executable)
            };
            self.draw_text(
                &adb_label,
                UiRect::from_xywh(body.left, y, body.width(), 16.0),
                &self.font_mono,
                &self.brush_text_muted,
            );
            y += 16.0;
            self.draw_text(
                &scrcpy_label,
                UiRect::from_xywh(body.left, y, body.width(), 16.0),
                &self.font_mono,
                &self.brush_text_muted,
            );
            y += 18.0;
            let gap = 6.0;
            let half = (body.width() - gap) * 0.5;
            let adb_btn = UiRect::from_xywh(body.left, y, half, 28.0);
            let scrcpy_btn = UiRect::from_xywh(body.left + half + gap, y, half, 28.0);
            self.draw_atlas_button(adb_btn, "Путь к adb.exe…", Some(IconKey::Gear), ui);
            self.draw_atlas_button(scrcpy_btn, "scrcpy.exe + server…", Some(IconKey::Gear), ui);
            ui.button_hits.push(HitRegionButton { rect: adb_btn, action: UiAction::ChooseAdbExecutable });
            ui.button_hits.push(HitRegionButton { rect: scrcpy_btn, action: UiAction::ChooseScrcpyExecutable });
            y += 32.0;

            let external_btn = UiRect::from_xywh(body.left, y, body.width(), 30.0);
            let external_label = if ui.scrcpy_capture_enabled {
                "Остановить scrcpy и вернуться к ADB"
            } else {
                "Захват камеры через scrcpy.exe"
            };
            self.draw_atlas_button(external_btn, external_label, Some(IconKey::Video), ui);
            ui.button_hits.push(HitRegionButton { rect: external_btn, action: UiAction::ToggleScrcpyCapture });
        }
    }

    unsafe fn draw_diagnostic_console_dock(
        &self,
        rect: UiRect,
        ui: &mut StudioUiState,
        diag: &DiagnosticsHub,
    ) {
        self.draw_tgui_9slice("ChatBox.TextureBackground", rect, 0.99);

        // Верхняя полоса консоли: 2 статусные 9-slice карточки (ADB + VirtualCam "Phone camera")
        let cards_y = rect.top + 8.0;
        let card_h = 54.0;
        let half_w = (rect.width() - 24.0) * 0.5;

        let adb_card = UiRect::from_xywh(rect.left + 8.0, cards_y, half_w, card_h);
        let vcam_card = UiRect::from_xywh(adb_card.right + 8.0, cards_y, half_w, card_h);

        self.draw_kenney_9slice_panel(&self.textures.kenney_grey_panel, adb_card, 0.22);
        self.draw_tgui_9slice("EditBox.Texture", adb_card, 0.88);

        let adb = diag.adb_snapshot();
        let (adb_badge, adb_brush) = match (adb.server_state, adb.session_active) {
            (AdbServerState::Online, true) => (IconKey::Checkmark, &self.brush_text_ok),
            (AdbServerState::Online, false) => (IconKey::Warning, &self.brush_text_warn),
            _ => (IconKey::Cross, &self.brush_text_err),
        };
        self.draw_icon(
            IconKey::Phone,
            UiRect::from_xywh(adb_card.left + 10.0, adb_card.top + 13.0, 26.0, 26.0),
            0.95,
        );
        self.draw_icon(
            adb_badge,
            UiRect::from_xywh(adb_card.left + 26.0, adb_card.top + 26.0, 16.0, 16.0),
            1.0,
        );

        let adb_line1 = format!(
            "ADB СЕРВЕР: {:?} ({})  |  Устройство: {} ({})",
            adb.server_state,
            adb.server_addr,
            adb.device_serial.as_deref().unwrap_or("не обнаружено"),
            adb.transport.label()
        );
        let adb_line2 = format!(
            "Порт: tcp:{}  |  Сессия: {}  |  Реконнекты: {}  |  Ошибка: {}",
            adb.local_forward_port,
            if adb.session_active { "АКТИВНА" } else { "ОЖИДАНИЕ" },
            adb.reconnect_attempts,
            adb.last_error.as_deref().unwrap_or("нет")
        );
        self.draw_text(
            &adb_line1,
            UiRect::from_xywh(adb_card.left + 48.0, adb_card.top + 5.0, adb_card.width() - 56.0, 22.0),
            &self.font_ui,
            adb_brush,
        );
        self.draw_text(
            &adb_line2,
            UiRect::from_xywh(adb_card.left + 48.0, adb_card.top + 27.0, adb_card.width() - 56.0, 22.0),
            &self.font_mono,
            &self.brush_text_muted,
        );

        // Карточка драйвера / COM-провайдера виртуальной камеры "Phone camera"
        self.draw_kenney_9slice_panel(&self.textures.kenney_blue_panel, vcam_card, 0.18);
        self.draw_tgui_9slice("EditBox.Texture", vcam_card, 0.88);

        let vcam = diag.vcam_snapshot();
        let (vc_badge, vc_brush) = if vcam.com_registered && vcam.stream_running {
            (IconKey::Checkmark, &self.brush_text_ok)
        } else if vcam.ipc_mapping_open {
            (IconKey::Warning, &self.brush_text_warn)
        } else {
            (IconKey::Exclamation, &self.brush_text_err)
        };
        self.draw_icon(
            IconKey::Video,
            UiRect::from_xywh(vcam_card.left + 10.0, vcam_card.top + 13.0, 26.0, 26.0),
            0.95,
        );
        self.draw_icon(
            vc_badge,
            UiRect::from_xywh(vcam_card.left + 26.0, vcam_card.top + 26.0, 16.0, 16.0),
            1.0,
        );

        let vcam_line1 = format!(
            "VCAM '{}': COM={}  |  Поток={}  |  Клиентов (Discord/Browser): {}",
            vcam.device_name,
            if vcam.com_registered { "ЗАРЕГИСТРИРОВАН" } else { "НЕ ЗАРЕГИСТРИРОВАН" },
            if vcam.stream_running { "АКТИВЕН" } else { "ПАУЗА" },
            vcam.active_consumers
        );
        let vcam_line2 = format!(
            "Формат: {} {}x{}@{}  |  Передано кадров: {}  |  Отброшено: {}",
            vcam.pixel_format,
            vcam.resolution.0,
            vcam.resolution.1,
            vcam.target_fps,
            vcam.frames_transmitted,
            vcam.frames_dropped
        );
        self.draw_text(
            &vcam_line1,
            UiRect::from_xywh(vcam_card.left + 48.0, vcam_card.top + 5.0, vcam_card.width() - 170.0, 22.0),
            &self.font_ui,
            vc_brush,
        );
        self.draw_text(
            &vcam_line2,
            UiRect::from_xywh(vcam_card.left + 48.0, vcam_card.top + 27.0, vcam_card.width() - 170.0, 22.0),
            &self.font_mono,
            &self.brush_text_muted,
        );

        let reg_btn = UiRect::from_xywh(vcam_card.right - 118.0, vcam_card.top + 12.0, 110.0, 30.0);
        self.draw_atlas_button(reg_btn, "Reg VCam", Some(IconKey::Wrench), ui);
        ui.button_hits.push(HitRegionButton {
            rect: reg_btn,
            action: UiAction::RegisterVcamDll,
        });

        // Панель фильтров и очистки журнала консоли
        let filter_y = cards_y + card_h + 6.0;
        let filter_state = diag.filter();
        let pills: [(&str, ConsoleFilterToggle, bool); 7] = [
            ("ALL", ConsoleFilterToggle::LevelAll, filter_state.min_level == LogLevel::Trace),
            ("INFO+", ConsoleFilterToggle::LevelInfo, filter_state.min_level == LogLevel::Info),
            ("WARN+", ConsoleFilterToggle::LevelWarn, filter_state.min_level == LogLevel::Warn),
            ("ERROR", ConsoleFilterToggle::LevelError, filter_state.min_level == LogLevel::Error),
            ("ADB", ConsoleFilterToggle::SubAdb, filter_state.show_adb),
            ("OBS", ConsoleFilterToggle::SubPipeline, filter_state.show_pipeline),
            ("VCAM", ConsoleFilterToggle::SubVcam, filter_state.show_vcam),
        ];

        let mut px = rect.left + 8.0;
        for (lbl, toggle, active) in pills {
            let pr = UiRect::from_xywh(px, filter_y, 68.0, 24.0);
            let sprite_key = if active {
                "Tabs.TextureSelectedTab"
            } else {
                "Button.Texture"
            };
            self.draw_tgui_9slice(sprite_key, pr, 0.95);
            self.draw_text(lbl, pr, &self.font_ui_center, &self.brush_text_primary);
            ui.console_filter_hits.push((pr, toggle));
            px += 74.0;
        }

        let clear_btn = UiRect::from_xywh(rect.right - 118.0, filter_y, 110.0, 24.0);
        self.draw_atlas_button(clear_btn, "Очистить", Some(IconKey::Trashcan), ui);
        ui.button_hits.push(HitRegionButton {
            rect: clear_btn,
            action: UiAction::ClearConsole,
        });

        // Прокручиваемая область строк журнала событий
        let log_box = UiRect::new(
            rect.left + 8.0,
            filter_y + 28.0,
            rect.right - 8.0,
            rect.bottom - 8.0,
        );
        self.draw_tgui_9slice("EditBox.Texture", log_box, 0.92);

        let line_h = 17.0;
        let max_lines = ((log_box.height() - 8.0) / line_h).floor().max(1.0) as usize;
        let entries = diag.filtered_entries(2500);
        ui.console_scroll_max = entries.len().saturating_sub(max_lines);
        ui.console_scroll_offset = ui.console_scroll_offset.min(ui.console_scroll_max);
        let end = entries.len().saturating_sub(ui.console_scroll_offset);
        let start = end.saturating_sub(max_lines);
        let visible_slice = &entries[start..end];

        let mut ly = log_box.top + 4.0;
        for entry in visible_slice {
            let (lvl_icon, brush) = match entry.level {
                LogLevel::Trace => (IconKey::Information, &self.brush_text_muted),
                LogLevel::Info => (IconKey::Information, &self.brush_text_primary),
                LogLevel::Warn => (IconKey::Warning, &self.brush_text_warn),
                LogLevel::Error => (IconKey::Exclamation, &self.brush_text_err),
            };
            self.draw_icon(
                lvl_icon,
                UiRect::from_xywh(log_box.left + 6.0, ly + 1.0, 14.0, 14.0),
                0.9,
            );
            let formatted = format!(
                "[{}] [{}] [{}] {}",
                entry.timestamp_hms,
                entry.level.tag(),
                entry.subsystem.label(),
                entry.message
            );
            self.draw_text(
                &formatted,
                UiRect::from_xywh(
                    log_box.left + 24.0,
                    ly,
                    log_box.width() - 44.0,
                    line_h,
                ),
                &self.font_mono,
                brush,
            );
            ly += line_h;
        }

        // Текстурный скроллбар из открытого атласа `Black.png`
        let sb_track = UiRect::new(log_box.right - 14.0, log_box.top + 2.0, log_box.right - 2.0, log_box.bottom - 2.0);
        self.draw_tgui_9slice("Scrollbar.TextureTrack", sb_track, 0.85);
        let visible_ratio = if entries.is_empty() {
            1.0
        } else {
            (max_lines as f32 / entries.len() as f32).clamp(0.08, 1.0)
        };
        let thumb_h = (sb_track.height() * visible_ratio).max(18.0).min(sb_track.height());
        let scroll_t = if ui.console_scroll_max == 0 {
            1.0
        } else {
            1.0 - ui.console_scroll_offset as f32 / ui.console_scroll_max as f32
        };
        let thumb_top = sb_track.top + (sb_track.height() - thumb_h) * scroll_t;
        let sb_thumb = UiRect::from_xywh(sb_track.left, thumb_top, sb_track.width(), thumb_h);
        self.draw_tgui_9slice("Scrollbar.TextureThumb", sb_thumb, 0.95);
        ui.console_scroll_track = Some(sb_track);
        ui.console_scroll_thumb = Some(sb_thumb);
    }

    unsafe fn draw_atlas_button(
        &self,
        rect: UiRect,
        label: &str,
        icon: Option<IconKey>,
        ui: &StudioUiState,
    ) {
        let hovered = rect.contains(ui.mouse_x, ui.mouse_y);
        let sprite_name = if hovered && ui.mouse_down {
            "Button.TextureDown"
        } else if hovered {
            "Button.TextureHover"
        } else {
            "Button.Texture"
        };
        self.draw_tgui_9slice(sprite_name, rect, 1.0);

        if let Some(ic) = icon {
            let ic_size = (rect.height() - 10.0).clamp(14.0, 20.0);
            self.draw_icon(
                ic,
                UiRect::from_xywh(
                    rect.left + 7.0,
                    rect.top + (rect.height() - ic_size) * 0.5,
                    ic_size,
                    ic_size,
                ),
                0.95,
            );
            self.draw_text(
                label,
                UiRect::from_xywh(
                    rect.left + ic_size + 11.0,
                    rect.top,
                    rect.width() - ic_size - 15.0,
                    rect.height(),
                ),
                &self.font_ui_center,
                &self.brush_text_primary,
            );
        } else {
            self.draw_text(label, rect, &self.font_ui_center, &self.brush_text_primary);
        }
    }

    unsafe fn draw_atlas_checkbox(
        &self,
        rect: UiRect,
        label: &str,
        checked: bool,
        id: CheckboxId,
        ui: &mut StudioUiState,
    ) {
        let hovered = rect.contains(ui.mouse_x, ui.mouse_y);
        let key = match (checked, hovered) {
            (true, true) => "CheckBox.TextureCheckedHover",
            (true, false) => "CheckBox.TextureChecked",
            (false, true) => "CheckBox.TextureUncheckedHover",
            (false, false) => "CheckBox.TextureUnchecked",
        };
        let box_size = 22.0;
        let box_rect = UiRect::from_xywh(
            rect.left,
            rect.top + (rect.height() - box_size) * 0.5,
            box_size,
            box_size,
        );
        self.draw_tgui_9slice(key, box_rect, 1.0);
        self.draw_text(
            label,
            UiRect::from_xywh(
                rect.left + box_size + 8.0,
                rect.top,
                rect.width() - box_size - 8.0,
                rect.height(),
            ),
            &self.font_ui,
            &self.brush_text_primary,
        );
        ui.checkbox_hits.push((rect, id));
    }

    unsafe fn draw_atlas_slider(
        &self,
        x: f32,
        y: f32,
        width: f32,
        spec: &SliderSpec,
        ui: &mut StudioUiState,
        settings: &PipelineSettings,
    ) {
        let val = ui.read_slider_value(spec.id, settings);
        let t = ((val - spec.min) / (spec.max - spec.min).max(1e-5)).clamp(0.0, 1.0);

        self.draw_text(
            spec.label,
            UiRect::from_xywh(x, y, width * 0.68, 16.0),
            &self.font_ui,
            &self.brush_text_muted,
        );
        let val_str = if (spec.max - spec.min) >= 100.0 {
            format!("{:.0}{}", val, spec.unit)
        } else {
            format!("{:.2}{}", val, spec.unit)
        };
        self.draw_text(
            &val_str,
            UiRect::from_xywh(x + width * 0.68, y, width * 0.32, 16.0),
            &self.font_ui_right,
            &self.brush_text_accent,
        );

        let track_rect = UiRect::from_xywh(x, y + 19.0, width, 14.0);
        // Полоса фона и заполнения ползунка из спрайтов ProgressBar в `Black.png`
        self.draw_tgui_9slice("ProgressBar.TextureBackground", track_rect, 0.95);
        if t > 0.01 {
            let fill_rect = UiRect::from_xywh(track_rect.left, track_rect.top, track_rect.width() * t, track_rect.height());
            self.draw_tgui_9slice("ProgressBar.TextureFill", fill_rect, 0.95);
        }

        // Текстурная ручка ползунка `Slider.TextureThumb` из `Black.png`
        let thumb_size = 18.0;
        let thumb_x = track_rect.left + t * (track_rect.width() - thumb_size);
        let thumb_rect = UiRect::from_xywh(
            thumb_x,
            track_rect.top - 2.0,
            thumb_size,
            thumb_size,
        );
        self.draw_tgui_9slice("Slider.TextureThumb", thumb_rect, 1.0);

        ui.slider_hits.push(HitRegionSlider {
            // Центр ручки может пройти по всей полосе, не выталкивая её за границы.
            rect: UiRect::from_xywh(
                track_rect.left + thumb_size * 0.5,
                track_rect.top - 4.0,
                (track_rect.width() - thumb_size).max(1.0),
                26.0,
            ),
            id: spec.id,
            min: spec.min,
            max: spec.max,
        });
    }

    unsafe fn draw_tgui_9slice(&self, key: &str, dst: UiRect, opacity: f32) {
        let Some(slice) = self.theme.get(key) else {
            return;
        };
        let interp = if slice.smooth {
            D2D1_BITMAP_INTERPOLATION_MODE_LINEAR
        } else {
            D2D1_BITMAP_INTERPOLATION_MODE_NEAREST_NEIGHBOR
        };
        for (s_rect, d_rect) in compute_nine_slice_patches(slice, dst) {
            let sr = to_d2d_rect(s_rect);
            let dr = to_d2d_rect(d_rect);
            self.rt
                .DrawBitmap(&self.textures.tgui_atlas, Some(&dr), opacity, interp, Some(&sr));
        }
    }

    unsafe fn draw_kenney_9slice_panel(&self, bmp: &ID2D1Bitmap, dst: UiRect, opacity: f32) {
        let slice = AtlasSpriteSlice {
            part: UiRect::from_xywh(0.0, 0.0, 100.0, 100.0),
            middle_local: Some(UiRect::new(16.0, 16.0, 84.0, 84.0)),
            smooth: true,
        };
        for (sr, dr) in compute_nine_slice_patches(slice, dst) {
            let s = to_d2d_rect(sr);
            let d = to_d2d_rect(dr);
            self.rt
                .DrawBitmap(bmp, Some(&d), opacity, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, Some(&s));
        }
    }

    unsafe fn draw_kenney_9slice_button(
        &self,
        bmp: &ID2D1Bitmap,
        dst: UiRect,
        ui: &StudioUiState,
    ) {
        let hovered = dst.contains(ui.mouse_x, ui.mouse_y);
        let opacity = if hovered { 1.0 } else { 0.90 };
        let slice = AtlasSpriteSlice {
            part: UiRect::from_xywh(0.0, 0.0, 190.0, 49.0),
            middle_local: Some(UiRect::new(14.0, 12.0, 176.0, 37.0)),
            smooth: true,
        };
        for (sr, dr) in compute_nine_slice_patches(slice, dst) {
            let s = to_d2d_rect(sr);
            let d = to_d2d_rect(dr);
            self.rt
                .DrawBitmap(bmp, Some(&d), opacity, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, Some(&s));
        }
    }

    unsafe fn draw_icon(&self, key: IconKey, dst: UiRect, opacity: f32) {
        if let Some(bmp) = self.textures.icons.get(&key) {
            let d = to_d2d_rect(dst);
            self.rt.DrawBitmap(
                bmp,
                Some(&d),
                opacity,
                D2D1_BITMAP_INTERPOLATION_MODE_LINEAR,
                None,
            );
        }
    }

    unsafe fn draw_text(
        &self,
        text: &str,
        rect: UiRect,
        format: &IDWriteTextFormat,
        brush: &ID2D1SolidColorBrush,
    ) {
        let utf16: Vec<u16> = text.encode_utf16().collect();
        if utf16.is_empty() {
            return;
        }
        let d = to_d2d_rect(rect);
        self.rt.DrawText(
            &utf16,
            format,
            &d,
            brush,
            D2D1_DRAW_TEXT_OPTIONS_CLIP,
            DWRITE_MEASURING_MODE_NATURAL,
        );
    }
}

fn to_d2d_rect(r: UiRect) -> D2D_RECT_F {
    D2D_RECT_F {
        left: r.left,
        top: r.top,
        right: r.right,
        bottom: r.bottom,
    }
}

unsafe fn create_brush(
    rt: &ID2D1HwndRenderTarget,
    r: f32,
    g: f32,
    b: f32,
    a: f32,
) -> Result<ID2D1SolidColorBrush> {
    Ok(rt.CreateSolidColorBrush(&D2D1_COLOR_F { r, g, b, a }, None)?)
}

unsafe fn create_text_format(
    factory: &IDWriteFactory,
    family: PCWSTR,
    size: f32,
    weight: windows::Win32::Graphics::DirectWrite::DWRITE_FONT_WEIGHT,
    align: windows::Win32::Graphics::DirectWrite::DWRITE_TEXT_ALIGNMENT,
) -> Result<IDWriteTextFormat> {
    let fmt = factory.CreateTextFormat(
        family,
        None,
        weight,
        DWRITE_FONT_STYLE_NORMAL,
        DWRITE_FONT_STRETCH_NORMAL,
        size,
        w!("ru-RU"),
    )?;
    fmt.SetTextAlignment(align)?;
    fmt.SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER)?;
    Ok(fmt)
}

fn decode_png_bytes_to_pbgra(png_bytes: &[u8]) -> Result<(u32, u32, Vec<u8>)> {
    let mut decoder = png::Decoder::new(Cursor::new(png_bytes));
    decoder.set_transformations(png::Transformations::EXPAND | png::Transformations::STRIP_16);
    let mut reader = decoder.read_info()?;
    let mut raw = vec![0u8; reader.output_buffer_size()];
    let info = reader.next_frame(&mut raw)?;
    let slice = &raw[..info.buffer_size()];

    let px_count = (info.width as usize) * (info.height as usize);
    let mut pbgra = vec![0u8; px_count * 4];

    match info.color_type {
        png::ColorType::Rgba => {
            for (src, dst) in slice.chunks_exact(4).zip(pbgra.chunks_exact_mut(4)) {
                let a = src[3] as u16;
                dst[0] = ((src[2] as u16 * a + 127) / 255) as u8;
                dst[1] = ((src[1] as u16 * a + 127) / 255) as u8;
                dst[2] = ((src[0] as u16 * a + 127) / 255) as u8;
                dst[3] = src[3];
            }
        }
        png::ColorType::Rgb => {
            for (src, dst) in slice.chunks_exact(3).zip(pbgra.chunks_exact_mut(4)) {
                dst[0] = src[2];
                dst[1] = src[1];
                dst[2] = src[0];
                dst[3] = 255;
            }
        }
        png::ColorType::GrayscaleAlpha => {
            for (src, dst) in slice.chunks_exact(2).zip(pbgra.chunks_exact_mut(4)) {
                let a = src[1] as u16;
                let v = ((src[0] as u16 * a + 127) / 255) as u8;
                dst[0] = v;
                dst[1] = v;
                dst[2] = v;
                dst[3] = src[1];
            }
        }
        png::ColorType::Grayscale => {
            for (&g, dst) in slice.iter().zip(pbgra.chunks_exact_mut(4)) {
                dst[0] = g;
                dst[1] = g;
                dst[2] = g;
                dst[3] = 255;
            }
        }
        other => anyhow::bail!("Unsupported PNG color type: {other:?}"),
    }

    Ok((info.width, info.height, pbgra))
}

unsafe fn load_d2d_bitmap_from_disk_or_embedded(
    rt: &ID2D1HwndRenderTarget,
    disk_path: &Path,
    embedded_png: &[u8],
) -> Result<ID2D1Bitmap> {
    let owned = std::fs::read(disk_path).ok();
    let bytes = owned.as_deref().unwrap_or(embedded_png);
    let (w, h, pbgra) = decode_png_bytes_to_pbgra(bytes)?;

    let props = D2D1_BITMAP_PROPERTIES {
        pixelFormat: D2D1_PIXEL_FORMAT {
            format: DXGI_FORMAT_B8G8R8A8_UNORM,
            alphaMode: D2D1_ALPHA_MODE_PREMULTIPLIED,
        },
        dpiX: 96.0,
        dpiY: 96.0,
    };

    Ok(rt.CreateBitmap(
        D2D_SIZE_U {
            width: w,
            height: h,
        },
        Some(pbgra.as_ptr() as *const c_void),
        w * 4,
        &props,
    )?)
}

unsafe fn load_open_source_textures(
    rt: &ID2D1HwndRenderTarget,
    assets_root: &Path,
) -> Result<LoadedTexturePack> {
    let ui_dir = assets_root.join("ui");

    let tgui_atlas = load_d2d_bitmap_from_disk_or_embedded(
        rt,
        &ui_dir.join("tgui_black/Black.png"),
        include_bytes!("../../../assets/ui/tgui_black/Black.png"),
    )?;
    let kenney_grey_panel = load_d2d_bitmap_from_disk_or_embedded(
        rt,
        &ui_dir.join("kenney_ui/grey_panel.png"),
        include_bytes!("../../../assets/ui/kenney_ui/grey_panel.png"),
    )?;
    let kenney_blue_panel = load_d2d_bitmap_from_disk_or_embedded(
        rt,
        &ui_dir.join("kenney_ui/blue_panel.png"),
        include_bytes!("../../../assets/ui/kenney_ui/blue_panel.png"),
    )?;
    let kenney_blue_btn = load_d2d_bitmap_from_disk_or_embedded(
        rt,
        &ui_dir.join("kenney_ui/blue_button00.png"),
        include_bytes!("../../../assets/ui/kenney_ui/blue_button00.png"),
    )?;
    let kenney_green_btn = load_d2d_bitmap_from_disk_or_embedded(
        rt,
        &ui_dir.join("kenney_ui/green_button00.png"),
        include_bytes!("../../../assets/ui/kenney_ui/green_button00.png"),
    )?;

    let mut icons = HashMap::new();
    macro_rules! reg_icon {
        ($key:expr, $fname:literal) => {
            icons.insert(
                $key,
                load_d2d_bitmap_from_disk_or_embedded(
                    rt,
                    &ui_dir.join(concat!("kenney_icons/", $fname)),
                    include_bytes!(concat!("../../../assets/ui/kenney_icons/", $fname)),
                )?,
            );
        };
    }

    reg_icon!(IconKey::Phone, "phone.png");
    reg_icon!(IconKey::Video, "video.png");
    reg_icon!(IconKey::Signal, "signal3.png");
    reg_icon!(IconKey::Contrast, "contrast.png");
    reg_icon!(IconKey::Gear, "gear.png");
    reg_icon!(IconKey::Wrench, "wrench.png");
    reg_icon!(IconKey::ZoomIn, "zoomIn.png");
    reg_icon!(IconKey::Return, "return.png");
    reg_icon!(IconKey::Trashcan, "trashcan.png");
    reg_icon!(IconKey::Warning, "warning.png");
    reg_icon!(IconKey::Exclamation, "exclamation.png");
    reg_icon!(IconKey::Information, "information.png");
    reg_icon!(IconKey::Checkmark, "checkmark.png");
    reg_icon!(IconKey::Cross, "cross.png");
    reg_icon!(IconKey::Power, "power.png");
    reg_icon!(IconKey::Forward, "forward.png");
    reg_icon!(IconKey::Stop, "stop.png");

    Ok(LoadedTexturePack {
        tgui_atlas,
        kenney_grey_panel,
        kenney_blue_panel,
        kenney_blue_btn,
        kenney_green_btn,
        icons,
    })
}
