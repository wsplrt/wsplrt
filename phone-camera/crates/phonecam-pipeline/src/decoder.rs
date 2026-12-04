//! Потоковый демультиплексор H.264 Annex-B NAL и декодер в BGRA8 (совместимый с Direct2D),
//! а также генератор студийной тестовой таблицы при ожидании подключения смартфона.

use anyhow::{Context, Result};
use openh264::decoder::Decoder;
use openh264::formats::YUVSource;

/// Кадр в формате `B8G8R8A8_UNORM` (предумноженный/прямой альфа = 255), готовый для Direct2D и OBS-фильтров.
#[derive(Debug, Clone)]
pub struct BgraFrame {
    pub width: u32,
    pub height: u32,
    pub data: Vec<u8>,
}

impl BgraFrame {
    pub fn new_solid(width: u32, height: u32, b: u8, g: u8, r: u8, a: u8) -> Self {
        let px_count = (width as usize) * (height as usize);
        let mut data = vec![0u8; px_count * 4];
        for chunk in data.chunks_exact_mut(4) {
            chunk[0] = b;
            chunk[1] = g;
            chunk[2] = r;
            chunk[3] = a;
        }
        Self {
            width,
            height,
            data,
        }
    }

    /// Генерирует анимированный студийный тестовый сигнал (SMPTE HD + индикатор такта),
    /// чтобы превью Direct2D и виртуальная камера `Phone camera` работали даже без подключённого кабеля.
    pub fn generate_standby_pattern(width: u32, height: u32, tick: u64) -> Self {
        let w = width.max(16) as usize;
        let h = height.max(16) as usize;
        let mut data = vec![0u8; w * h * 4];

        // Классические 7 полос 75% Rec.709 в порядке [B, G, R]
        const BARS: [[u8; 3]; 7] = [
            [191, 191, 191], // Белый
            [16, 191, 191],  // Жёлтый
            [191, 191, 16],  // Голубой
            [16, 191, 16],   // Зелёный
            [191, 16, 191],  // Пурпурный
            [16, 16, 191],   // Красный
            [191, 16, 16],   // Синий
        ];

        let top_zone = (h * 72) / 100;
        let sweep_x = ((tick as usize) * 8) % w;

        for y in 0..h {
            let row = &mut data[y * w * 4..(y + 1) * w * 4];
            if y < top_zone {
                for x in 0..w {
                    let bar_idx = (x * 7) / w;
                    let c = BARS[bar_idx.min(6)];
                    let off = x * 4;
                    row[off] = c[0];
                    row[off + 1] = c[1];
                    row[off + 2] = c[2];
                    row[off + 3] = 255;
                }
            } else {
                // Плавный градиент серого в нижней зоне + бегущий маркер синхронизации кадров
                for x in 0..w {
                    let luma = ((x * 235) / w.max(1)) as u8;
                    let is_marker = x.abs_diff(sweep_x) < 10;
                    let off = x * 4;
                    if is_marker {
                        row[off] = 255;
                        row[off + 1] = 166;
                        row[off + 2] = 88;
                    } else {
                        row[off] = luma;
                        row[off + 1] = luma;
                        row[off + 2] = luma;
                    }
                    row[off + 3] = 255;
                }
            }
        }

        Self {
            width: w as u32,
            height: h as u32,
            data,
        }
    }
}

/// Потоковый парсер стартовых кодов Annex-B (`00 00 01` / `00 00 00 01`) + декодер OpenH264.
pub struct H264StreamDecoder {
    decoder: Decoder,
    annexb_buf: Vec<u8>,
    rgba_scratch: Vec<u8>,
}

impl H264StreamDecoder {
    pub fn new() -> Result<Self> {
        let decoder = Decoder::new().context("Ошибка инициализации декодера OpenH264")?;
        Ok(Self {
            decoder,
            annexb_buf: Vec::with_capacity(512 * 1024),
            rgba_scratch: Vec::new(),
        })
    }

    /// Принимает произвольный TCP/ADB фрагмент потока и возвращает декодированные кадры.
    pub fn push_bytes(&mut self, bytes: &[u8]) -> Vec<BgraFrame> {
        self.annexb_buf.extend_from_slice(bytes);
        let nal_ranges = split_complete_annexb_nals(&self.annexb_buf);
        if nal_ranges.is_empty() {
            if self.annexb_buf.len() > 4 * 1024 * 1024 {
                self.annexb_buf.clear();
            }
            return Vec::new();
        }

        let mut decoded_frames = Vec::new();
        let mut consumed_end = 0usize;

        for (start, end) in nal_ranges {
            consumed_end = end;
            let nal = &self.annexb_buf[start..end];
            if let Ok(Some(yuv)) = self.decoder.decode(nal) {
                let (w, h) = yuv.dimensions();
                if w > 0 && h > 0 {
                    let needed = w * h * 4;
                    if self.rgba_scratch.len() != needed {
                        self.rgba_scratch.resize(needed, 255);
                    }
                    yuv.write_rgba8(&mut self.rgba_scratch);
                    // Конвертация RGBA8 -> BGRA8 для нулевого копирования в Direct2D
                    let mut bgra = self.rgba_scratch.clone();
                    for px in bgra.chunks_exact_mut(4) {
                        px.swap(0, 2);
                    }
                    decoded_frames.push(BgraFrame {
                        width: w as u32,
                        height: h as u32,
                        data: bgra,
                    });
                }
            }
        }

        if consumed_end > 0 {
            self.annexb_buf.drain(..consumed_end);
        }
        decoded_frames
    }
}

/// Возвращает диапазоны завершённых Annex-B NAL-единиц (оставляя последний незавершённый хвост в буфере).
pub fn split_complete_annexb_nals(buf: &[u8]) -> Vec<(usize, usize)> {
    let mut starts = Vec::new();
    let mut i = 0usize;
    while i + 3 < buf.len() {
        if buf[i] == 0 && buf[i + 1] == 0 {
            if buf[i + 2] == 1 {
                starts.push(i);
                i += 3;
                continue;
            } else if i + 4 <= buf.len() && buf[i + 2] == 0 && buf[i + 3] == 1 {
                starts.push(i);
                i += 4;
                continue;
            }
        }
        i += 1;
    }

    let mut complete = Vec::new();
    for pair in starts.windows(2) {
        complete.push((pair[0], pair[1]));
    }
    complete
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splits_annexb_nal_units_cleanly() {
        let stream = [
            0, 0, 0, 1, 0x67, 0x42, 0x00, 0x1f, // SPS
            0, 0, 0, 1, 0x68, 0xce, 0x3c, 0x80, // PPS
            0, 0, 1, 0x65, 0x88, // Незавершённый IDR хвост
        ];
        let ranges = split_complete_annexb_nals(&stream);
        assert_eq!(ranges, vec![(0, 8), (8, 16)]);
    }
}
