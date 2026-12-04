//! Преобразователи цветовых пространств BT.709 (BGRA8 -> NV12 / YUY2 / RGB32)
//! для совместимости виртуальной камеры `Phone camera` с Discord, Chrome, Edge и Firefox.

use crate::decoder::BgraFrame;
use phonecam_vcam_ipc::VcamPixelFormat;

#[inline]
fn bgra_to_bt709_yuv(b: i32, g: i32, r: i32) -> (u8, u8, u8) {
    // Целочисленные коэффициенты ITU-R BT.709 Studio Swing (Y: 16..235, Cb/Cr: 16..240)
    let y = ((47 * r + 157 * g + 16 * b + 128) >> 8) + 16;
    let u = ((-26 * r - 87 * g + 112 * b + 128) >> 8) + 128;
    let v = ((112 * r - 102 * g - 10 * b + 128) >> 8) + 128;
    (
        y.clamp(16, 235) as u8,
        u.clamp(16, 240) as u8,
        v.clamp(16, 240) as u8,
    )
}

/// Формирует полупланарный буфер `NV12` (`Y` плоскость + чередующаяся `UV` плоскость 4:2:0).
/// Предпочтительный формат для WebRTC (Discord, Chrome, Edge) и Media Foundation.
pub fn bgra_to_nv12(frame: &BgraFrame, out: &mut Vec<u8>) {
    let w = (frame.width & !1) as usize;
    let h = (frame.height & !1) as usize;
    let y_size = w * h;
    let uv_size = y_size / 2;
    out.resize(y_size + uv_size, 0);

    let (y_plane, uv_plane) = out.split_at_mut(y_size);
    let src_stride = (frame.width as usize) * 4;

    for y in (0..h).step_by(2) {
        let row0 = &frame.data[y * src_stride..y * src_stride + w * 4];
        let row1 = &frame.data[(y + 1) * src_stride..(y + 1) * src_stride + w * 4];
        let uv_row = &mut uv_plane[(y / 2) * w..(y / 2 + 1) * w];

        for x in (0..w).step_by(2) {
            let p00 = &row0[x * 4..x * 4 + 4];
            let p10 = &row0[(x + 1) * 4..(x + 1) * 4 + 4];
            let p01 = &row1[x * 4..x * 4 + 4];
            let p11 = &row1[(x + 1) * 4..(x + 1) * 4 + 4];

            let (y00, u00, v00) = bgra_to_bt709_yuv(p00[0] as i32, p00[1] as i32, p00[2] as i32);
            let (y10, u10, v10) = bgra_to_bt709_yuv(p10[0] as i32, p10[1] as i32, p10[2] as i32);
            let (y01, u01, v01) = bgra_to_bt709_yuv(p01[0] as i32, p01[1] as i32, p01[2] as i32);
            let (y11, u11, v11) = bgra_to_bt709_yuv(p11[0] as i32, p11[1] as i32, p11[2] as i32);

            y_plane[y * w + x] = y00;
            y_plane[y * w + x + 1] = y10;
            y_plane[(y + 1) * w + x] = y01;
            y_plane[(y + 1) * w + x + 1] = y11;

            let u_avg = ((u00 as u16 + u10 as u16 + u01 as u16 + u11 as u16 + 2) >> 2) as u8;
            let v_avg = ((v00 as u16 + v10 as u16 + v01 as u16 + v11 as u16 + 2) >> 2) as u8;
            uv_row[x] = u_avg;
            uv_row[x + 1] = v_avg;
        }
    }
}

/// Формирует пакетный буфер `YUY2` (`[Y0, U, Y1, V]` 4:2:2).
/// Максимальная совместимость с классическими фильтрами DirectShow и Mozilla Firefox.
pub fn bgra_to_yuy2(frame: &BgraFrame, out: &mut Vec<u8>) {
    let w = (frame.width & !1) as usize;
    let h = frame.height as usize;
    out.resize(w * h * 2, 0);
    let src_stride = (frame.width as usize) * 4;

    for y in 0..h {
        let src_row = &frame.data[y * src_stride..y * src_stride + w * 4];
        let dst_row = &mut out[y * w * 2..(y + 1) * w * 2];

        for x in (0..w).step_by(2) {
            let p0 = &src_row[x * 4..x * 4 + 4];
            let p1 = &src_row[(x + 1) * 4..(x + 1) * 4 + 4];
            let (y0, u0, v0) = bgra_to_bt709_yuv(p0[0] as i32, p0[1] as i32, p0[2] as i32);
            let (y1, u1, v1) = bgra_to_bt709_yuv(p1[0] as i32, p1[1] as i32, p1[2] as i32);

            let off = x * 2;
            dst_row[off] = y0;
            dst_row[off + 1] = ((u0 as u16 + u1 as u16) >> 1) as u8;
            dst_row[off + 2] = y1;
            dst_row[off + 3] = ((v0 as u16 + v1 as u16) >> 1) as u8;
        }
    }
}

/// Конвертирует обработанный кадр в целевой формат виртуальной камеры и возвращает шаг строки (`stride`).
pub fn encode_for_vcam(frame: &BgraFrame, fmt: VcamPixelFormat, out: &mut Vec<u8>) -> u32 {
    match fmt {
        VcamPixelFormat::Nv12 => {
            bgra_to_nv12(frame, out);
            frame.width & !1
        }
        VcamPixelFormat::Yuy2 => {
            bgra_to_yuy2(frame, out);
            (frame.width & !1) * 2
        }
        VcamPixelFormat::Bgra32 => {
            // Для DirectShow MEDIASUBTYPE_RGB32 с положительным biHeight строки идут снизу вверх (Bottom-Up DIB)
            let w = frame.width as usize;
            let h = frame.height as usize;
            let row_bytes = w * 4;
            out.resize(row_bytes * h, 0);
            for y in 0..h {
                let src_row = &frame.data[y * row_bytes..(y + 1) * row_bytes];
                let dst_row = &mut out[(h - 1 - y) * row_bytes..(h - y) * row_bytes];
                dst_row.copy_from_slice(src_row);
            }
            (row_bytes) as u32
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nv12_and_yuy2_buffers_have_expected_lengths_and_neutral_chroma() {
        let gray = BgraFrame::new_solid(16, 16, 128, 128, 128, 255);
        let mut nv12 = Vec::new();
        bgra_to_nv12(&gray, &mut nv12);
        assert_eq!(nv12.len(), 16 * 16 + 16 * 8);
        // Для нейтрального серого Cb и Cr должны быть равны 128
        assert_eq!(nv12[16 * 16], 128);
        assert_eq!(nv12[16 * 16 + 1], 128);

        let mut yuy2 = Vec::new();
        bgra_to_yuy2(&gray, &mut yuy2);
        assert_eq!(yuy2.len(), 16 * 16 * 2);
        assert_eq!(yuy2[1], 128);
        assert_eq!(yuy2[3], 128);
    }
}
