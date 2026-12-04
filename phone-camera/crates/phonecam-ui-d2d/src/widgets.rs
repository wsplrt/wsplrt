//! Интерактивная модель студийного интерфейса в стиле OBS и встроенной диагностической консоли.
//!
//! Все виджеты опираются исключительно на текстурные спрайты из открытых паков:
//! - `TGUI Black` (`Black.png` + `Black.txt`, Zlib) — кнопки, вкладки, ползунки, чекбоксы, 9-slice доки;
//! - `Kenney UI Pack` (`CC0-1.0`) — 9-slice карточки статусов и акцентные CTA-кнопки;
//! - `Kenney Game Icons` (`CC0-1.0`) — PNG-иконки тулбара, фильтров и консоли.

use crate::theme_atlas::UiRect;
use phonecam_adb::{CameraFacing, TransportMode};
use phonecam_diagnostics::{DiagnosticsHub, LogLevel};
use phonecam_pipeline::PipelineSettings;
use phonecam_vcam_ipc::VcamPixelFormat;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InspectorTab {
    Transform,
    ColorFilters,
    OverlaysAndAdb,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UiAction {
    ReconnectAdb,
    ChooseAdbExecutable,
    ChooseScrcpyExecutable,
    ToggleScrcpyCapture,
    ToggleCameraFacing,
    CycleCapturePreset,
    CycleTransportMode,
    CycleVcamFormat,
    ToggleVirtualCamStream,
    RegisterVcamDll,
    ResetTransform,
    ResetColorFilters,
    ClearConsole,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SliderId {
    // OBS Transform
    Scale,
    OffsetX,
    OffsetY,
    Rotation,
    CropHorizontal,
    CropVertical,
    // OBS Color & Filters
    Brightness,
    Contrast,
    Saturation,
    Gamma,
    Temperature,
    Tint,
    Sharpness,
    // Overlays & ADB
    BorderOpacity,
    WatermarkOpacity,
    VignetteStrength,
    AdbBitrateMbps,
}

pub struct SliderSpec {
    pub id: SliderId,
    pub label: &'static str,
    pub min: f32,
    pub max: f32,
    pub unit: &'static str,
}

#[derive(Debug, Clone, Copy)]
pub struct HitRegionButton {
    pub rect: UiRect,
    pub action: UiAction,
}

#[derive(Debug, Clone, Copy)]
pub struct HitRegionSlider {
    pub rect: UiRect,
    pub id: SliderId,
    pub min: f32,
    pub max: f32,
}

pub struct StudioUiState {
    pub active_tab: InspectorTab,
    pub mouse_x: f32,
    pub mouse_y: f32,
    pub mouse_down: bool,
    pub dragging_slider: Option<SliderId>,
    pub vcam_streaming_enabled: bool,
    pub adb_facing: CameraFacing,
    pub adb_transport_mode: TransportMode,
    pub adb_resolution_preset_idx: usize,
    pub adb_bitrate_mbps: f32,
    pub adb_executable: String,
    pub scrcpy_executable: String,
    pub scrcpy_capture_enabled: bool,
    pub console_scroll_offset: usize,
    pub console_scroll_max: usize,
    pub console_scroll_track: Option<UiRect>,
    pub console_scroll_thumb: Option<UiRect>,
    pub console_scroll_dragging: bool,
    pub console_scroll_drag_grab_y: f32,

    // Кэшированные зоны попадания курсора текущего кадра
    pub button_hits: Vec<HitRegionButton>,
    pub tab_hits: Vec<(UiRect, InspectorTab)>,
    pub slider_hits: Vec<HitRegionSlider>,
    pub checkbox_hits: Vec<(UiRect, CheckboxId)>,
    pub console_filter_hits: Vec<(UiRect, ConsoleFilterToggle)>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CheckboxId {
    FlipHorizontal,
    FlipVertical,
    EnableColorFilters,
    EnableFrameBorder,
    EnableWatermarkLogo,
    EnableVignetteMask,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ConsoleFilterToggle {
    LevelAll,
    LevelInfo,
    LevelWarn,
    LevelError,
    SubAdb,
    SubPipeline,
    SubVcam,
}

pub const CAPTURE_PRESETS: [(u32, u32, u32, &str); 3] = [
    (1920, 1080, 60, "1080p @ 60"),
    (1280, 720, 60, "720p @ 60"),
    (1920, 1080, 30, "1080p @ 30"),
];

impl Default for StudioUiState {
    fn default() -> Self {
        Self {
            active_tab: InspectorTab::Transform,
            mouse_x: -1.0,
            mouse_y: -1.0,
            mouse_down: false,
            dragging_slider: None,
            vcam_streaming_enabled: true,
            adb_facing: CameraFacing::Back,
            adb_transport_mode: TransportMode::Auto,
            adb_resolution_preset_idx: 0,
            adb_bitrate_mbps: 8.0,
            adb_executable: "adb".to_string(),
            scrcpy_executable: String::new(),
            scrcpy_capture_enabled: false,
            console_scroll_offset: 0,
            console_scroll_max: 0,
            console_scroll_track: None,
            console_scroll_thumb: None,
            console_scroll_dragging: false,
            console_scroll_drag_grab_y: 0.0,
            button_hits: Vec::with_capacity(16),
            tab_hits: Vec::with_capacity(4),
            slider_hits: Vec::with_capacity(12),
            checkbox_hits: Vec::with_capacity(8),
            console_filter_hits: Vec::with_capacity(8),
        }
    }
}

impl StudioUiState {
    pub fn begin_frame_hit_regions(&mut self) {
        self.console_scroll_track = None;
        self.console_scroll_thumb = None;
        self.button_hits.clear();
        self.tab_hits.clear();
        self.slider_hits.clear();
        self.checkbox_hits.clear();
        self.console_filter_hits.clear();
    }

    pub fn read_slider_value(&self, id: SliderId, settings: &PipelineSettings) -> f32 {
        match id {
            SliderId::Scale => settings.transform.scale,
            SliderId::OffsetX => settings.transform.offset_x,
            SliderId::OffsetY => settings.transform.offset_y,
            SliderId::Rotation => settings.transform.rotation_deg,
            SliderId::CropHorizontal => settings.transform.crop_left_px as f32,
            SliderId::CropVertical => settings.transform.crop_top_px as f32,
            SliderId::Brightness => settings.color.brightness,
            SliderId::Contrast => settings.color.contrast,
            SliderId::Saturation => settings.color.saturation,
            SliderId::Gamma => settings.color.gamma,
            SliderId::Temperature => settings.color.temperature_kelvin,
            SliderId::Tint => settings.color.tint,
            SliderId::Sharpness => settings.color.sharpness,
            SliderId::BorderOpacity => settings.overlay.frame_border_opacity,
            SliderId::WatermarkOpacity => settings.overlay.watermark_opacity,
            SliderId::VignetteStrength => settings.overlay.vignette_strength,
            SliderId::AdbBitrateMbps => self.adb_bitrate_mbps,
        }
    }

    pub fn write_slider_value(&mut self, id: SliderId, val: f32, settings: &mut PipelineSettings) {
        match id {
            SliderId::Scale => settings.transform.scale = val,
            SliderId::OffsetX => settings.transform.offset_x = val,
            SliderId::OffsetY => settings.transform.offset_y = val,
            SliderId::Rotation => settings.transform.rotation_deg = val,
            SliderId::CropHorizontal => {
                let px = val.round().max(0.0) as u32;
                settings.transform.crop_left_px = px;
                settings.transform.crop_right_px = px;
            }
            SliderId::CropVertical => {
                let px = val.round().max(0.0) as u32;
                settings.transform.crop_top_px = px;
                settings.transform.crop_bottom_px = px;
            }
            SliderId::Brightness => settings.color.brightness = val,
            SliderId::Contrast => settings.color.contrast = val,
            SliderId::Saturation => settings.color.saturation = val,
            SliderId::Gamma => settings.color.gamma = val,
            SliderId::Temperature => settings.color.temperature_kelvin = val,
            SliderId::Tint => settings.color.tint = val,
            SliderId::Sharpness => settings.color.sharpness = val,
            SliderId::BorderOpacity => settings.overlay.frame_border_opacity = val,
            SliderId::WatermarkOpacity => settings.overlay.watermark_opacity = val,
            SliderId::VignetteStrength => settings.overlay.vignette_strength = val,
            SliderId::AdbBitrateMbps => self.adb_bitrate_mbps = val,
        }
    }

    pub fn on_mouse_move(&mut self, x: f32, y: f32, settings: &mut PipelineSettings) -> bool {
        self.mouse_x = x;
        self.mouse_y = y;
        if self.console_scroll_dragging {
            if let (Some(track), Some(thumb)) = (self.console_scroll_track, self.console_scroll_thumb) {
                let travel = (track.height() - thumb.height()).max(1.0);
                let thumb_top = (y - self.console_scroll_drag_grab_y)
                    .clamp(track.top, track.bottom - thumb.height());
                let t = ((thumb_top - track.top) / travel).clamp(0.0, 1.0);
                self.console_scroll_offset =
                    ((1.0 - t) * self.console_scroll_max as f32).round() as usize;
            }
            return true;
        }
        if let Some(active_id) = self.dragging_slider {
            if let Some(hit) = self.slider_hits.iter().find(|s| s.id == active_id).copied() {
                let t = ((x - hit.rect.left) / hit.rect.width().max(1.0)).clamp(0.0, 1.0);
                let new_val = hit.min + t * (hit.max - hit.min);
                self.write_slider_value(active_id, new_val, settings);
                return true;
            }
        }
        false
    }

    pub fn on_left_down(
        &mut self,
        x: f32,
        y: f32,
        settings: &mut PipelineSettings,
        diag: &DiagnosticsHub,
    ) -> Option<UiAction> {
        self.mouse_x = x;
        self.mouse_y = y;
        self.mouse_down = true;

        for (rect, tab) in &self.tab_hits {
            if rect.contains(x, y) {
                self.active_tab = *tab;
                return None;
            }
        }

        if let (Some(track), Some(thumb)) = (self.console_scroll_track, self.console_scroll_thumb) {
            if track.contains(x, y) {
                self.console_scroll_dragging = true;
                self.console_scroll_drag_grab_y = if thumb.contains(x, y) {
                    y - thumb.top
                } else {
                    thumb.height() * 0.5
                };
                if !thumb.contains(x, y) {
                    let thumb_top = (y - self.console_scroll_drag_grab_y)
                        .clamp(track.top, track.bottom - thumb.height());
                    let travel = (track.height() - thumb.height()).max(1.0);
                    let t = ((thumb_top - track.top) / travel).clamp(0.0, 1.0);
                    self.console_scroll_offset =
                        ((1.0 - t) * self.console_scroll_max as f32).round() as usize;
                }
                return None;
            }
        }

        for hit in self.slider_hits.clone() {
            if hit.rect.contains(x, y) {
                self.dragging_slider = Some(hit.id);
                let t = ((x - hit.rect.left) / hit.rect.width().max(1.0)).clamp(0.0, 1.0);
                let val = hit.min + t * (hit.max - hit.min);
                self.write_slider_value(hit.id, val, settings);
                return None;
            }
        }

        for (rect, cb_id) in &self.checkbox_hits {
            if rect.contains(x, y) {
                match cb_id {
                    CheckboxId::FlipHorizontal => {
                        settings.transform.flip_horizontal = !settings.transform.flip_horizontal;
                    }
                    CheckboxId::FlipVertical => {
                        settings.transform.flip_vertical = !settings.transform.flip_vertical;
                    }
                    CheckboxId::EnableColorFilters => {
                        settings.color.enabled = !settings.color.enabled;
                    }
                    CheckboxId::EnableFrameBorder => {
                        settings.overlay.enable_frame_border =
                            !settings.overlay.enable_frame_border;
                    }
                    CheckboxId::EnableWatermarkLogo => {
                        settings.overlay.enable_watermark_logo =
                            !settings.overlay.enable_watermark_logo;
                    }
                    CheckboxId::EnableVignetteMask => {
                        settings.overlay.enable_vignette_mask =
                            !settings.overlay.enable_vignette_mask;
                    }
                }
                return None;
            }
        }

        for (rect, toggle) in &self.console_filter_hits {
            if rect.contains(x, y) {
                diag.update_filter(|f| match toggle {
                    ConsoleFilterToggle::LevelAll => f.min_level = LogLevel::Trace,
                    ConsoleFilterToggle::LevelInfo => f.min_level = LogLevel::Info,
                    ConsoleFilterToggle::LevelWarn => f.min_level = LogLevel::Warn,
                    ConsoleFilterToggle::LevelError => f.min_level = LogLevel::Error,
                    ConsoleFilterToggle::SubAdb => f.show_adb = !f.show_adb,
                    ConsoleFilterToggle::SubPipeline => f.show_pipeline = !f.show_pipeline,
                    ConsoleFilterToggle::SubVcam => f.show_vcam = !f.show_vcam,
                });
                return None;
            }
        }

        for btn in &self.button_hits {
            if btn.rect.contains(x, y) {
                match btn.action {
                    UiAction::CycleVcamFormat => {
                        settings.vcam_format = match settings.vcam_format {
                            VcamPixelFormat::Nv12 => VcamPixelFormat::YUY2_OR_NEXT(),
                            VcamPixelFormat::Yuy2 => VcamPixelFormat::Bgra32,
                            VcamPixelFormat::Bgra32 => VcamPixelFormat::Nv12,
                        };
                    }
                    UiAction::ToggleVirtualCamStream => {
                        self.vcam_streaming_enabled = !self.vcam_streaming_enabled;
                    }
                    UiAction::ResetTransform => {
                        settings.transform = Default::default();
                    }
                    UiAction::ResetColorFilters => {
                        settings.color = Default::default();
                    }
                    UiAction::ClearConsole => {
                        diag.clear_logs();
                        self.console_scroll_offset = 0;
                    }
                    _ => {}
                }
                return Some(btn.action);
            }
        }

        None
    }

    pub fn on_left_up(&mut self) {
        self.mouse_down = false;
        self.dragging_slider = None;
        self.console_scroll_dragging = false;
    }
}

trait NextFormatExt {
    #[allow(non_snake_case)]
    fn YUY2_OR_NEXT() -> Self;
}

impl NextFormatExt for VcamPixelFormat {
    fn YUY2_OR_NEXT() -> Self {
        VcamPixelFormat::Yuy2
    }
}
