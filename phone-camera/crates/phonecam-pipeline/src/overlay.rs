//! Композитор слоёв и наложений (OBS Overlays):
//! - декоративная 9-slice / полнокадровая PNG-рамка из открытого пакета;
//! - водяной знак / логотип с настраиваемым якорем и прозрачностью;
//! - радиальная виньетка / мягкая маска краёв.

use crate::decoder::BgraFrame;
use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::fs::File;
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum OverlayAnchor {
    TopLeft,
    TopRight,
    BottomLeft,
    BottomRight,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ObsOverlayConfig {
    pub enable_frame_border: bool,
    pub frame_border_opacity: f32,
    pub enable_watermark_logo: bool,
    pub watermark_anchor: OverlayAnchor,
    pub watermark_opacity: f32,
    pub enable_vignette_mask: bool,
    pub vignette_strength: f32,
}

impl Default for ObsOverlayConfig {
    fn default() -> Self {
        Self {
            enable_frame_border: false,
            frame_border_opacity: 0.85,
            enable_watermark_logo: true,
            watermark_anchor: OverlayAnchor::BottomRight,
            watermark_opacity: 0.65,
            enable_vignette_mask: false,
            vignette_strength: 0.35,
        }
    }
}

/// Загружает произвольный PNG-файл (RGBA8/RGB8/Grayscale) в буфер `BgraFrame`.
pub fn load_png_as_bgra(path: impl AsRef<Path>) -> Result<BgraFrame> {
    let file = File::open(path.as_ref())
        .with_context(|| format!("Не удалось открыть PNG ассет: {}", path.as_ref().display()))?;
    let mut decoder = png::Decoder::new(file);
    decoder.set_transformations(png::Transformations::EXPAND | png::Transformations::STRIP_16);
    let mut reader = decoder.read_info()?;
    let mut buf = vec![0u8; reader.output_buffer_size()];
    let info = reader.next_frame(&mut buf)?;
    let raw = &buf[..info.buffer_size()];

    let width = info.width;
    let height = info.height;
    let mut bgra = vec![0u8; (width as usize) * (height as usize) * 4];

    match info.color_type {
        png::ColorType::Rgba => {
            for (src, dst) in raw.chunks_exact(4).zip(bgra.chunks_exact_mut(4)) {
                dst[0] = src[2];
                dst[1] = src[1];
                dst[2] = src[0];
                dst[3] = src[3];
            }
        }
        png::ColorType::Rgb => {
            for (src, dst) in raw.chunks_exact(3).zip(bgra.chunks_exact_mut(4)) {
                dst[0] = src[2];
                dst[1] = src[1];
                dst[2] = src[0];
                dst[3] = 255;
            }
        }
        png::ColorType::GrayscaleAlpha => {
            for (src, dst) in raw.chunks_exact(2).zip(bgra.chunks_exact_mut(4)) {
                dst[0] = src[0];
                dst[1] = src[0];
                dst[2] = src[0];
                dst[3] = src[1];
            }
        }
        png::ColorType::Grayscale => {
            for (&g, dst) in raw.iter().zip(bgra.chunks_exact_mut(4)) {
                dst[0] = g;
                dst[1] = g;
                dst[2] = g;
                dst[3] = 255;
            }
        }
        _ => anyhow::bail!("Неподдерживаемый цветовой тип PNG: {:?}", info.color_type),
    }

    Ok(BgraFrame {
        width,
        height,
        data: bgra,
    })
}

pub struct OverlayCompositor {
    border_sprite: Option<BgraFrame>,
    watermark_sprite: Option<BgraFrame>,
}

impl OverlayCompositor {
    pub fn new(border_png: Option<&Path>, watermark_png: Option<&Path>) -> Self {
        let border_sprite = border_png.and_then(|p| load_png_as_bgra(p).ok());
        let watermark_sprite = watermark_png.and_then(|p| load_png_as_bgra(p).ok());
        Self {
            border_sprite,
            watermark_sprite,
        }
    }

    pub fn composite(&self, canvas: &mut BgraFrame, cfg: &ObsOverlayConfig) {
        if cfg.enable_vignette_mask && cfg.vignette_strength > 0.01 {
            apply_radial_vignette(canvas, cfg.vignette_strength.clamp(0.0, 1.0));
        }

        if cfg.enable_frame_border {
            if let Some(border) = &self.border_sprite {
                alpha_blit_nine_slice_hollow_border(
                    canvas,
                    border,
                    16,
                    cfg.frame_border_opacity.clamp(0.0, 1.0),
                );
            }
        }

        if cfg.enable_watermark_logo {
            if let Some(logo) = &self.watermark_sprite {
                let margin = 20u32;
                let (dst_x, dst_y) = match cfg.watermark_anchor {
                    OverlayAnchor::TopLeft => (margin, margin),
                    OverlayAnchor::TopRight => (
                        canvas.width.saturating_sub(logo.width + margin),
                        margin,
                    ),
                    OverlayAnchor::BottomLeft => (
                        margin,
                        canvas.height.saturating_sub(logo.height + margin),
                    ),
                    OverlayAnchor::BottomRight => (
                        canvas.width.saturating_sub(logo.width + margin),
                        canvas.height.saturating_sub(logo.height + margin),
                    ),
                };
                alpha_blit_sprite(
                    canvas,
                    logo,
                    dst_x,
                    dst_y,
                    cfg.watermark_opacity.clamp(0.0, 1.0),
                );
            }
        }
    }
}

fn alpha_blit_sprite(dst: &mut BgraFrame, src: &BgraFrame, x0: u32, y0: u32, opacity: f32) {
    let dw = dst.width as usize;
    let dh = dst.height as usize;
    let sw = src.width as usize;
    let sh = src.height as usize;

    for sy in 0..sh {
        let dy = y0 as usize + sy;
        if dy >= dh {
            break;
        }
        for sx in 0..sw {
            let dx = x0 as usize + sx;
            if dx >= dw {
                break;
            }
            let s_idx = (sy * sw + sx) * 4;
            let alpha = (src.data[s_idx + 3] as f32 / 255.0) * opacity;
            if alpha <= 0.004 {
                continue;
            }
            let inv_a = 1.0 - alpha;
            let d_idx = (dy * dw + dx) * 4;
            for c in 0..3 {
                dst.data[d_idx + c] =
                    (src.data[s_idx + c] as f32 * alpha + dst.data[d_idx + c] as f32 * inv_a)
                        .round()
                        .clamp(0.0, 255.0) as u8;
            }
        }
    }
}

/// Рисует полую 9-slice текстурную рамку вокруг кадра без перекрытия центральной зоны.
fn alpha_blit_nine_slice_hollow_border(
    dst: &mut BgraFrame,
    panel: &BgraFrame,
    slice_px: u32,
    opacity: f32,
) {
    let dw = dst.width as usize;
    let dh = dst.height as usize;
    let sw = panel.width as usize;
    let sh = panel.height as usize;
    let b = (slice_px as usize).min(sw / 3).min(sh / 3).max(2);

    for dy in 0..dh {
        let in_top = dy < b;
        let in_bot = dy >= dh.saturating_sub(b);
        for dx in 0..dw {
            let in_left = dx < b;
            let in_right = dx >= dw.saturating_sub(b);
            if !(in_top || in_bot || in_left || in_right) {
                continue;
            }

            let sx = if in_left {
                dx
            } else if in_right {
                sw - (dw - dx)
            } else {
                b + ((dx - b) * (sw - 2 * b)) / (dw.saturating_sub(2 * b).max(1))
            };

            let sy = if in_top {
                dy
            } else if in_bot {
                sh - (dh - dy)
            } else {
                b + ((dy - b) * (sh - 2 * b)) / (dh.saturating_sub(2 * b).max(1))
            };

            let s_idx = (sy.min(sh - 1) * sw + sx.min(sw - 1)) * 4;
            let alpha = (panel.data[s_idx + 3] as f32 / 255.0) * opacity;
            if alpha <= 0.004 {
                continue;
            }
            let inv_a = 1.0 - alpha;
            let d_idx = (dy * dw + dx) * 4;
            for c in 0..3 {
                dst.data[d_idx + c] =
                    (panel.data[s_idx + c] as f32 * alpha + dst.data[d_idx + c] as f32 * inv_a)
                        .round()
                        .clamp(0.0, 255.0) as u8;
            }
        }
    }
}

fn apply_radial_vignette(frame: &mut BgraFrame, strength: f32) {
    let w = frame.width as usize;
    let h = frame.height as usize;
    let cx = w as f32 * 0.5;
    let cy = h as f32 * 0.5;
    let inv_rx = 1.0 / cx.max(1.0);
    let inv_ry = 1.0 / cy.max(1.0);

    for y in 0..h {
        let ny = (y as f32 - cy) * inv_ry;
        for x in 0..w {
            let nx = (x as f32 - cx) * inv_rx;
            let r2 = (nx * nx + ny * ny).min(2.0);
            let gain = (1.0 - strength * r2 * 0.65).clamp(0.15, 1.0);
            let idx = (y * w + x) * 4;
            frame.data[idx] = (frame.data[idx] as f32 * gain) as u8;
            frame.data[idx + 1] = (frame.data[idx + 1] as f32 * gain) as u8;
            frame.data[idx + 2] = (frame.data[idx + 2] as f32 * gain) as u8;
        }
    }
}
