//! Цветокоррекция и фильтры в стиле OBS Studio:
//! яркость, контраст, насыщенность (Rec.709), гамма (предвычисленная LUT),
//! цветовая температура (Кельвины) + оттенок (Tint) и фильтр резкости 3x3 Unsharp Mask.

use crate::decoder::BgraFrame;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ObsColorFilterConfig {
    pub enabled: bool,
    pub brightness: f32,
    pub contrast: f32,
    pub saturation: f32,
    pub gamma: f32,
    pub temperature_kelvin: f32,
    pub tint: f32,
    pub sharpness: f32,
}

impl Default for ObsColorFilterConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            brightness: 0.0,
            contrast: 1.0,
            saturation: 1.0,
            gamma: 1.0,
            temperature_kelvin: 6500.0,
            tint: 0.0,
            sharpness: 0.0,
        }
    }
}

impl ObsColorFilterConfig {
    pub fn is_neutral(&self) -> bool {
        if !self.enabled {
            return true;
        }
        self.brightness.abs() < 1e-3
            && (self.contrast - 1.0).abs() < 1e-3
            && (self.saturation - 1.0).abs() < 1e-3
            && (self.gamma - 1.0).abs() < 1e-3
            && (self.temperature_kelvin - 6500.0).abs() < 25.0
            && self.tint.abs() < 1e-3
            && self.sharpness < 1e-3
    }
}

/// Вычисляет нормированные коэффициенты баланса белого (R, G, B) по цветовой температуре в Кельвинах.
pub fn kelvin_white_balance_gains(kelvin: f32, tint: f32) -> (f32, f32, f32) {
    let temp = (kelvin.clamp(2000.0, 15000.0)) / 100.0;
    let r = if temp <= 66.0 {
        1.0
    } else {
        (1.292_936_2 * (temp - 60.0).powf(-0.133_204_76)).clamp(0.5, 1.5)
    };

    let g = if temp <= 66.0 {
        (0.390_081_58 * temp.ln() - 0.631_841_4).clamp(0.5, 1.5)
    } else {
        (1.129_890_9 * (temp - 60.0).powf(-0.075_514_846)).clamp(0.5, 1.5)
    };

    let b = if temp >= 66.0 {
        1.0
    } else if temp <= 19.0 {
        0.4
    } else {
        (0.543_206_8 * (temp - 10.0).ln() - 1.196_254_1).clamp(0.4, 1.5)
    };

    // Инвертируем относительно эталона D65 (6500K), чтобы < 6500K утепляло картинку, а > 6500K охлаждало
    let warm_shift = (6500.0 - kelvin.clamp(2500.0, 12000.0)) / 6500.0;
    let r_gain = (1.0 + warm_shift * 0.35 + tint * 0.12) * (1.0 / r.max(0.5)).powf(0.15);
    let g_gain = (1.0 - tint * 0.18) * (1.0 / g.max(0.5)).powf(0.10);
    let b_gain = (1.0 - warm_shift * 0.35 + tint * 0.12) * (1.0 / b.max(0.5)).powf(0.15);

    (
        r_gain.clamp(0.4, 1.8),
        g_gain.clamp(0.4, 1.8),
        b_gain.clamp(0.4, 1.8),
    )
}

pub fn apply_obs_color_filters(frame: &mut BgraFrame, cfg: &ObsColorFilterConfig) {
    if cfg.is_neutral() {
        return;
    }

    let inv_gamma = 1.0 / cfg.gamma.clamp(0.2, 3.0);
    let contrast = cfg.contrast.clamp(0.0, 3.0);
    let brightness = cfg.brightness.clamp(-1.0, 1.0) * 255.0;
    let saturation = cfg.saturation.clamp(0.0, 3.0);

    // Предварительная таблица яркости/контраста/гаммы на 256 значений
    let mut tone_lut = [0f32; 256];
    for (i, slot) in tone_lut.iter_mut().enumerate() {
        let norm = (i as f32) / 255.0;
        let gamma_corrected = norm.powf(inv_gamma) * 255.0;
        *slot = ((gamma_corrected - 128.0) * contrast + 128.0 + brightness).clamp(0.0, 255.0);
    }

    let (r_wb, g_wb, b_wb) = kelvin_white_balance_gains(cfg.temperature_kelvin, cfg.tint);

    for px in frame.data.chunks_exact_mut(4) {
        let b0 = tone_lut[px[0] as usize] * b_wb;
        let g0 = tone_lut[px[1] as usize] * g_wb;
        let r0 = tone_lut[px[2] as usize] * r_wb;

        // Насыщенность в базисе Rec.709
        let luma = 0.2126 * r0 + 0.7152 * g0 + 0.0722 * b0;
        let r_out = luma + (r0 - luma) * saturation;
        let g_out = luma + (g0 - luma) * saturation;
        let b_out = luma + (b0 - luma) * saturation;

        px[0] = b_out.round().clamp(0.0, 255.0) as u8;
        px[1] = g_out.round().clamp(0.0, 255.0) as u8;
        px[2] = r_out.round().clamp(0.0, 255.0) as u8;
    }

    if cfg.sharpness >= 0.02 && frame.width >= 4 && frame.height >= 4 {
        apply_unsharp_3x3(frame, cfg.sharpness.clamp(0.0, 2.0));
    }
}

fn apply_unsharp_3x3(frame: &mut BgraFrame, amount: f32) {
    let w = frame.width as usize;
    let h = frame.height as usize;
    let src = frame.data.clone();
    let k = amount * 0.5;

    for y in 1..(h - 1) {
        for x in 1..(w - 1) {
            let idx = (y * w + x) * 4;
            let up = ((y - 1) * w + x) * 4;
            let dn = ((y + 1) * w + x) * 4;
            let lf = (y * w + (x - 1)) * 4;
            let rt = (y * w + (x + 1)) * 4;

            for c in 0..3 {
                let center = src[idx + c] as f32;
                let lap = 4.0 * center
                    - (src[up + c] as f32
                        + src[dn + c] as f32
                        + src[lf + c] as f32
                        + src[rt + c] as f32);
                frame.data[idx + c] = (center + k * lap).round().clamp(0.0, 255.0) as u8;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn desaturation_produces_grayscale_pixels() {
        let mut frame = BgraFrame::new_solid(2, 2, 20, 120, 240, 255);
        let cfg = ObsColorFilterConfig {
            saturation: 0.0,
            ..Default::default()
        };
        apply_obs_color_filters(&mut frame, &cfg);
        assert_eq!(frame.data[0], frame.data[1]);
        assert_eq!(frame.data[1], frame.data[2]);
    }
}
