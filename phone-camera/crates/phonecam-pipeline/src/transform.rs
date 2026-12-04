//! Трансформации сцены в стиле OBS Studio:
//! кадрирование (Crop), масштабирование (Scale), позиционирование (Offset X/Y),
//! произвольный и кратный 90° поворот (Rotation) и отражение (Flip Horizontal / Vertical).

use crate::decoder::BgraFrame;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ObsTransformConfig {
    pub scale: f32,
    pub offset_x: f32,
    pub offset_y: f32,
    pub rotation_deg: f32,
    pub flip_horizontal: bool,
    pub flip_vertical: bool,
    pub crop_left_px: u32,
    pub crop_right_px: u32,
    pub crop_top_px: u32,
    pub crop_bottom_px: u32,
}

impl Default for ObsTransformConfig {
    fn default() -> Self {
        Self {
            scale: 1.0,
            offset_x: 0.0,
            offset_y: 0.0,
            rotation_deg: 0.0,
            flip_horizontal: false,
            flip_vertical: false,
            crop_left_px: 0,
            crop_right_px: 0,
            crop_top_px: 0,
            crop_bottom_px: 0,
        }
    }
}

impl ObsTransformConfig {
    pub fn is_identity(&self, src_w: u32, src_h: u32, dst_w: u32, dst_h: u32) -> bool {
        src_w == dst_w
            && src_h == dst_h
            && (self.scale - 1.0).abs() < 1e-4
            && self.offset_x.abs() < 0.5
            && self.offset_y.abs() < 0.5
            && self.rotation_deg.rem_euclid(360.0).abs() < 1e-3
            && !self.flip_horizontal
            && !self.flip_vertical
            && self.crop_left_px == 0
            && self.crop_right_px == 0
            && self.crop_top_px == 0
            && self.crop_bottom_px == 0
    }
}

/// Применяет OBS-трансформации через обратное аффинное отображение с билинейной фильтрацией.
pub fn apply_obs_transform(
    src: &BgraFrame,
    out_width: u32,
    out_height: u32,
    cfg: &ObsTransformConfig,
) -> BgraFrame {
    if cfg.is_identity(src.width, src.height, out_width, out_height) {
        return src.clone();
    }

    let crop_x0 = cfg.crop_left_px.min(src.width.saturating_sub(2)) as f32;
    let crop_y0 = cfg.crop_top_px.min(src.height.saturating_sub(2)) as f32;
    let crop_x1 = src
        .width
        .saturating_sub(cfg.crop_right_px)
        .max((crop_x0 as u32) + 1) as f32;
    let crop_y1 = src
        .height
        .saturating_sub(cfg.crop_bottom_px)
        .max((crop_y0 as u32) + 1) as f32;

    let crop_w = (crop_x1 - crop_x0).max(1.0);
    let crop_h = (crop_y1 - crop_y0).max(1.0);
    let src_cx = crop_x0 + crop_w * 0.5;
    let src_cy = crop_y0 + crop_h * 0.5;

    // Базовое вписывание по пропорциям холста * пользовательский масштаб
    let fit_scale = (out_width as f32 / crop_w).min(out_height as f32 / crop_h);
    let eff_scale = (fit_scale * cfg.scale.clamp(0.05, 8.0)).max(0.01);
    let inv_scale = 1.0 / eff_scale;

    let dst_cx = (out_width as f32) * 0.5 + cfg.offset_x;
    let dst_cy = (out_height as f32) * 0.5 + cfg.offset_y;

    let rad = -cfg.rotation_deg.to_radians();
    let cos_a = rad.cos();
    let sin_a = rad.sin();
    let sign_x = if cfg.flip_horizontal { -1.0 } else { 1.0 };
    let sign_y = if cfg.flip_vertical { -1.0 } else { 1.0 };

    let mut out = BgraFrame::new_solid(out_width, out_height, 14, 17, 23, 255);
    let sw = src.width as usize;
    let out_w = out_width as usize;

    for dy in 0..out_height as usize {
        let vy = (dy as f32 + 0.5) - dst_cy;
        let row_out = &mut out.data[dy * out_w * 4..(dy + 1) * out_w * 4];

        for dx in 0..out_w {
            let vx = (dx as f32 + 0.5) - dst_cx;

            // Обратный поворот и масштаб в систему координат кадрированного источника
            let rx = (vx * cos_a - vy * sin_a) * inv_scale * sign_x;
            let ry = (vx * sin_a + vy * cos_a) * inv_scale * sign_y;

            let sx = src_cx + rx - 0.5;
            let sy = src_cy + ry - 0.5;

            if sx >= crop_x0 && sx <= crop_x1 - 1.0 && sy >= crop_y0 && sy <= crop_y1 - 1.0 {
                let x0 = sx.floor() as usize;
                let y0 = sy.floor() as usize;
                let x1 = (x0 + 1).min(sw - 1);
                let y1 = (y0 + 1).min(src.height as usize - 1);
                let fx = sx - (x0 as f32);
                let fy = sy - (y0 as f32);

                let w00 = (1.0 - fx) * (1.0 - fy);
                let w10 = fx * (1.0 - fy);
                let w01 = (1.0 - fx) * fy;
                let w11 = fx * fy;

                let i00 = (y0 * sw + x0) * 4;
                let i10 = (y0 * sw + x1) * 4;
                let i01 = (y1 * sw + x0) * 4;
                let i11 = (y1 * sw + x1) * 4;

                let dst_off = dx * 4;
                for c in 0..3 {
                    let val = src.data[i00 + c] as f32 * w00
                        + src.data[i10 + c] as f32 * w10
                        + src.data[i01 + c] as f32 * w01
                        + src.data[i11 + c] as f32 * w11;
                    row_out[dst_off + c] = val.round().clamp(0.0, 255.0) as u8;
                }
                row_out[dst_off + 3] = 255;
            }
        }
    }

    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn horizontal_flip_swaps_left_and_right_sides() {
        let mut frame = BgraFrame::new_solid(4, 2, 0, 0, 0, 255);
        // Левый верхний пиксель — ярко-красный (B=0, G=0, R=255)
        frame.data[2] = 255;

        let cfg = ObsTransformConfig {
            flip_horizontal: true,
            ..Default::default()
        };
        let flipped = apply_obs_transform(&frame, 4, 2, &cfg);
        // Должен оказаться в правом верхнем пикселе (x = 3, y = 0)
        assert_eq!(flipped.data[3 * 4 + 2], 255);
        assert_eq!(flipped.data[2], 0);
    }
}
