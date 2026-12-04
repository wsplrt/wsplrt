//! Парсер открытого текстурного атласа `TGUI Black` (`Black.txt` + `Black.png`, Zlib License)
//! и математика 9-slice (`Nine-Patch`) разбиения текстурных регионов для Direct2D `DrawBitmap`.

use std::collections::HashMap;

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct UiRect {
    pub left: f32,
    pub top: f32,
    pub right: f32,
    pub bottom: f32,
}

impl UiRect {
    pub const fn new(left: f32, top: f32, right: f32, bottom: f32) -> Self {
        Self {
            left,
            top,
            right,
            bottom,
        }
    }

    pub const fn from_xywh(x: f32, y: f32, w: f32, h: f32) -> Self {
        Self {
            left: x,
            top: y,
            right: x + w,
            bottom: y + h,
        }
    }

    pub fn width(self) -> f32 {
        (self.right - self.left).max(0.0)
    }

    pub fn height(self) -> f32 {
        (self.bottom - self.top).max(0.0)
    }

    pub fn contains(self, x: f32, y: f32) -> bool {
        x >= self.left && x <= self.right && y >= self.top && y <= self.bottom
    }

    pub fn inset(self, pad_x: f32, pad_y: f32) -> Self {
        Self {
            left: self.left + pad_x,
            top: self.top + pad_y,
            right: (self.right - pad_x).max(self.left + pad_x),
            bottom: (self.bottom - pad_y).max(self.top + pad_y),
        }
    }
}

/// Описание одного спрайта внутри открытого атласа `Black.png`.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct AtlasSpriteSlice {
    /// Координаты региона внутри `Black.png` в пикселях (`Part(x, y, w, h)`).
    pub part: UiRect,
    /// Локальная растягиваемая центральная область относительно `part` (`Middle(...)`).
    pub middle_local: Option<UiRect>,
    pub smooth: bool,
}

/// Пара `(src_rect_in_atlas, dst_rect_on_screen)` для вызова `ID2D1RenderTarget::DrawBitmap`.
pub type BitmapPatchPair = (UiRect, UiRect);

/// Вычисляет до 9 непустых текстурных патчей (углы без искажений + растянутые грани + центр)
/// для рендеринга 9-slice панелей, кнопок, вкладок и полей ввода через `Direct2D::DrawBitmap`.
pub fn compute_nine_slice_patches(
    slice: AtlasSpriteSlice,
    dst: UiRect,
) -> Vec<BitmapPatchPair> {
    let Some(mid) = slice.middle_local else {
        return vec![(slice.part, dst)];
    };

    let pw = slice.part.width();
    let ph = slice.part.height();
    if pw <= 0.0 || ph <= 0.0 || dst.width() <= 0.0 || dst.height() <= 0.0 {
        return Vec::new();
    }

    let left_w = mid.left.clamp(0.0, pw);
    let top_h = mid.top.clamp(0.0, ph);
    let right_w = (pw - mid.right).clamp(0.0, pw - left_w);
    let bottom_h = (ph - mid.bottom).clamp(0.0, ph - top_h);

    // Если целевой прямоугольник уже углов, пропорционально сжимаем бордюры
    let dst_w = dst.width();
    let dst_h = dst.height();
    let x_scale = if left_w + right_w > dst_w && (left_w + right_w) > 0.0 {
        dst_w / (left_w + right_w)
    } else {
        1.0
    };
    let y_scale = if top_h + bottom_h > dst_h && (top_h + bottom_h) > 0.0 {
        dst_h / (top_h + bottom_h)
    } else {
        1.0
    };

    let dl = left_w * x_scale;
    let dr = right_w * x_scale;
    let dt = top_h * y_scale;
    let db = bottom_h * y_scale;

    let sx = [
        slice.part.left,
        slice.part.left + left_w,
        slice.part.right - right_w,
        slice.part.right,
    ];
    let sy = [
        slice.part.top,
        slice.part.top + top_h,
        slice.part.bottom - bottom_h,
        slice.part.bottom,
    ];

    let dx = [dst.left, dst.left + dl, dst.right - dr, dst.right];
    let dy = [dst.top, dst.top + dt, dst.bottom - db, dst.bottom];

    let mut patches = Vec::with_capacity(9);
    for row in 0..3 {
        for col in 0..3 {
            let s_rect = UiRect::new(sx[col], sy[row], sx[col + 1], sy[row + 1]);
            let d_rect = UiRect::new(dx[col], dy[row], dx[col + 1], dy[row + 1]);
            if s_rect.width() > 0.01
                && s_rect.height() > 0.01
                && d_rect.width() > 0.01
                && d_rect.height() > 0.01
            {
                patches.push((s_rect, d_rect));
            }
        }
    }
    patches
}

/// Словарь именованных регионов темы `TGUI Black` (например, `"Button.Texture"`, `"Slider.TextureThumb"`).
#[derive(Debug, Clone)]
pub struct TguiAtlasTheme {
    pub sprites: HashMap<String, AtlasSpriteSlice>,
}

impl TguiAtlasTheme {
    pub fn parse_black_txt(text: &str) -> Self {
        let mut sprites = HashMap::new();
        let mut section_stack: Vec<String> = Vec::new();

        for raw_line in text.lines() {
            let line = raw_line.trim();
            if line.is_empty() || line.starts_with("//") || line.starts_with('#') {
                continue;
            }
            if let Some(prefix) = line.strip_suffix('{') {
                let sec_name = prefix.trim().trim_end_matches('=').trim().to_string();
                if !sec_name.is_empty() {
                    section_stack.push(sec_name);
                }
                continue;
            }
            if line.starts_with('}') {
                section_stack.pop();
                continue;
            }

            if line.contains("Part(") {
                if let Some((key_raw, rhs_raw)) = line.split_once('=') {
                    let key_name = key_raw.trim();
                    let full_key = if section_stack.is_empty() {
                        key_name.to_string()
                    } else {
                        format!("{}.{}", section_stack.join("."), key_name)
                    };
                    if let Some(slice) = parse_texture_statement(rhs_raw) {
                        sprites.insert(full_key, slice);
                    }
                }
            }
        }

        Self { sprites }
    }

    pub fn get(&self, key: &str) -> Option<AtlasSpriteSlice> {
        self.sprites.get(key).copied()
    }

    /// Предустановленная карта на случай запуска вне рабочей директории с `Black.txt`
    /// (точные координаты из `assets/ui/tgui_black/Black.txt`).
    pub fn builtin_tgui_black_fallback() -> Self {
        Self::parse_black_txt(
            r#"
            Button {
                Texture         = "Black.png" Part(140, 53, 45, 50) Middle(10, 0) Smooth;
                TextureHover    = "Black.png" Part(140, 1, 45, 50) Middle(10, 0) Smooth;
                TextureDown     = "Black.png" Part(125, 105, 45, 50) Middle(10, 0) Smooth;
            }
            ChatBox {
                TextureBackground = "Black.png" Part(63, 146, 48, 48) Middle(16) Smooth;
            }
            CheckBox {
                TextureUnchecked      = "Black.png" Part(125, 209, 32, 32) Smooth;
                TextureChecked        = "Black.png" Part(219, 171, 32, 32) Smooth;
                TextureUncheckedHover = "Black.png" Part(221, 35, 32, 32) Smooth;
                TextureCheckedHover   = "Black.png" Part(221, 1, 32, 32) Smooth;
            }
            ChildWindow {
                TextureTitleBar = "Black.png" Part(1, 85, 75, 25) Middle(25, 0) Smooth;
            }
            EditBox {
                Texture      = "Black.png" Part(1, 154, 60, 40) Middle(15, 0) Smooth;
                TextureHover = "Black.png" Part(63, 196, 60, 40) Middle(15, 0) Smooth;
            }
            MenuBar {
                TextureBackground = "Black.png" Part(45, 247, 8, 6) Middle(2, 2) NoSmooth;
            }
            ProgressBar {
                TextureBackground = "Black.png" Part(1, 1, 90, 40) Middle(20, 0) Smooth;
                TextureFill       = "Black.png" Part(1, 43, 90, 40) Middle(16, 0) Smooth;
            }
            Scrollbar {
                TextureTrack = "Black.png" Part(255, 1, 20, 20) Smooth;
                TextureThumb = "Black.png" Part(23, 230, 20, 20) Smooth;
            }
            Slider {
                TextureTrack      = "Black.png" Part(172, 209, 20, 45) Middle(0, 15) Smooth;
                TextureTrackHover = "Black.png" Part(194, 209, 20, 45) Middle(0, 15) Smooth;
                TextureThumb      = "Black.png" Part(253, 171, 30, 30) Smooth;
            }
            Tabs {
                TextureTab         = "Black.png" Part(1, 196, 60, 32) Middle(16, 0) Smooth;
                TextureSelectedTab = "Black.png" Part(63, 112, 60, 32) Middle(16, 0) Smooth;
            }
            "#,
        )
    }
}

fn extract_numbers_in_call(expr: &str, fn_name: &str) -> Option<Vec<f32>> {
    let start = expr.find(fn_name)? + fn_name.len();
    let rest = &expr[start..];
    let end = rest.find(')')?;
    let inside = &rest[..end];
    let nums: Option<Vec<f32>> = inside
        .split(',')
        .map(|s| s.trim().parse::<f32>().ok())
        .collect();
    nums
}

fn parse_texture_statement(rhs: &str) -> Option<AtlasSpriteSlice> {
    let p = extract_numbers_in_call(rhs, "Part(")?;
    if p.len() != 4 {
        return None;
    }
    let part_w = p[2];
    let part_h = p[3];
    let part = UiRect::from_xywh(p[0], p[1], part_w, part_h);

    let middle_local = extract_numbers_in_call(rhs, "Middle(").and_then(|m| match m.len() {
        // Middle(pad): отступ со всех 4 сторон
        1 => Some(UiRect::new(m[0], m[0], part_w - m[0], part_h - m[0])),
        // Middle(pad_x, pad_y): симметричные отступы по X и Y
        2 => Some(UiRect::new(m[0], m[1], part_w - m[0], part_h - m[1])),
        // Middle(x, y, w, h): явный внутренний прямоугольник
        4 => Some(UiRect::from_xywh(m[0], m[1], m[2], m[3])),
        _ => None,
    });

    let smooth = !rhs.contains("NoSmooth");
    Some(AtlasSpriteSlice {
        part,
        middle_local,
        smooth,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_real_tgui_black_txt_and_generates_9_patches() {
        let txt = include_str!("../../../assets/ui/tgui_black/Black.txt");
        let theme = TguiAtlasTheme::parse_black_txt(txt);

        let panel = theme
            .get("ChatBox.TextureBackground")
            .expect("ChatBox.TextureBackground must exist");
        assert_eq!(panel.part, UiRect::from_xywh(63.0, 146.0, 48.0, 48.0));

        let patches = compute_nine_slice_patches(panel, UiRect::from_xywh(0.0, 0.0, 300.0, 200.0));
        assert_eq!(patches.len(), 9);

        let btn = theme.get("Button.Texture").expect("Button.Texture");
        // У Button Middle(10, 0) -> 3 горизонтальных патча (левый край, центр, правый край)
        let btn_patches = compute_nine_slice_patches(btn, UiRect::from_xywh(10.0, 10.0, 180.0, 36.0));
        assert_eq!(btn_patches.len(), 3);
    }
}
