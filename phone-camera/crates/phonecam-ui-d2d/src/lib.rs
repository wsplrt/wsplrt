//! Аппаратный интерфейс студии `Phone camera` на Direct2D + DirectWrite,
//! построенный строго на готовых текстурах и 9-slice спрайт-атласах из открытых репозиториев.

pub mod theme_atlas;
pub mod widgets;

#[cfg(windows)]
pub mod d2d_backend;

pub use theme_atlas::{AtlasSpriteSlice, TguiAtlasTheme, UiRect, compute_nine_slice_patches};
pub use widgets::{
    CAPTURE_PRESETS, CheckboxId, ConsoleFilterToggle, InspectorTab, SliderId, StudioUiState,
    UiAction,
};

#[cfg(windows)]
pub use d2d_backend::{Direct2dStudioRenderer, IconKey};
