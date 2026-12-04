//! Полный OBS-подобный видеоконвейер: декодирование H.264 -> Трансформации ->
//! Цветокоррекция и резкость -> Слои/Оверлеи -> выдача в Direct2D превью (`BGRA8`)
//! и в виртуальную камеру `Phone camera` (`NV12` / `YUY2` / `RGB32`).

pub mod color;
pub mod decoder;
pub mod overlay;
pub mod pixel_format;
pub mod transform;

pub use color::{ObsColorFilterConfig, apply_obs_color_filters};
pub use decoder::{BgraFrame, H264StreamDecoder, split_complete_annexb_nals};
pub use overlay::{ObsOverlayConfig, OverlayAnchor, OverlayCompositor, load_png_as_bgra};
pub use pixel_format::{bgra_to_nv12, bgra_to_yuy2, encode_for_vcam};
pub use transform::{ObsTransformConfig, apply_obs_transform};

use phonecam_vcam_ipc::VcamPixelFormat;
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PipelineSettings {
    pub output_width: u32,
    pub output_height: u32,
    pub output_fps: u32,
    pub vcam_format: VcamPixelFormat,
    pub transform: ObsTransformConfig,
    pub color: ObsColorFilterConfig,
    pub overlay: ObsOverlayConfig,
}

impl Default for PipelineSettings {
    fn default() -> Self {
        Self {
            output_width: 1920,
            output_height: 1080,
            output_fps: 60,
            vcam_format: VcamPixelFormat::Nv12,
            transform: ObsTransformConfig::default(),
            color: ObsColorFilterConfig::default(),
            overlay: ObsOverlayConfig::default(),
        }
    }
}

pub struct VideoProcessor {
    compositor: OverlayCompositor,
    vcam_scratch: Vec<u8>,
}

impl VideoProcessor {
    pub fn new(border_png: Option<&Path>, watermark_png: Option<&Path>) -> Self {
        Self {
            compositor: OverlayCompositor::new(border_png, watermark_png),
            vcam_scratch: Vec::with_capacity(1920 * 1080 * 2),
        }
    }

    /// Выполняет весь граф обработки кадра и возвращает:
    /// 1. `BgraFrame` для мгновенного отображения в окне превью Direct2D;
    /// 2. ссылку на готовый буфер целевого формата (`NV12`/`YUY2`/`RGB32`) и его `stride` для `Phone camera`.
    pub fn process_frame<'a>(
        &'a mut self,
        raw_frame: &BgraFrame,
        settings: &PipelineSettings,
    ) -> (BgraFrame, &'a [u8], u32) {
        let mut stage = apply_obs_transform(
            raw_frame,
            settings.output_width,
            settings.output_height,
            &settings.transform,
        );
        apply_obs_color_filters(&mut stage, &settings.color);
        self.compositor.composite(&mut stage, &settings.overlay);

        let stride = encode_for_vcam(&stage, settings.vcam_format, &mut self.vcam_scratch);
        (stage, &self.vcam_scratch, stride)
    }
}
