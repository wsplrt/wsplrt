# Open-Source UI Texture Packs & Icon Atlases

В соответствии с архитектурным требованием проекта **Phone camera**, весь пользовательский интерфейс на **Direct2D** рендерится исключительно из готовых текстурных атласов, 9-slice панелей и PNG-иконок из открытых репозиториев (без кастомной процедурной векторной отрисовки контролов).

Ниже приведён полный реестр подключённых открытых текстурных паков, их лицензий и фиксированных коммитов. Для повторной загрузки и верификации SHA-256 контрольных сумм используйте `python3 scripts/fetch_ui_assets.py`.

---

## 1. TGUI `Black` Dark Desktop UI Sprite Atlas
- **Репозиторий:** [`https://github.com/texus/TGUI`](https://github.com/texus/TGUI) (автор: Bruno Van de Velde)
- **Зафиксированный коммит (`1.x`):** `a54ff6364568678a79bd0cf4571946fbecd038f0`
- **Лицензия:** **Zlib License** (`assets/ui/tgui_black/LICENSE.txt`) — разрешено свободное коммерческое и некоммерческое использование, модификация и распространение.
- **Файлы:**
  - `assets/ui/tgui_black/Black.png` (`327x255` RGBA PNG) — единый тёмный спрайт-атлас в стиле OBS Studio.
  - `assets/ui/tgui_black/Black.txt` — декларативная разметка регионов `Part(x, y, w, h)` и 9-slice зон `Middle(x, y, w, h)` для контролов:
    - `Button` (`Normal`, `Hover`, `Down`, `Focused`) — 9-slice горизонтально растягиваемые кнопки;
    - `Slider` (`TextureTrack`, `TextureTrackHover`, `TextureThumb`) — ползунки трансформаций и цветокоррекции;
    - `CheckBox` / `RadioButton` (`Unchecked`, `Checked`, `Hover`) — переключатели отражений (`Flip H/V`), слоёв и фильтров;
    - `Tabs` (`TextureTab`, `TextureSelectedTab`) — вкладки доков (`ADB Source`, `Transform`, `Color & Filters`, `Overlays`);
    - `ChatBox` / `TextArea` / `ListBox` (`Part(63, 146, 48, 48) Middle(16)`) — 9-slice тёмные контейнеры доков и встроенной диагностической консоли;
    - `EditBox` / `ComboBox` / `ProgressBar` / `Scrollbar` — поля ввода `IP:Port`, выпадающие списки разрешений/форматов (`NV12`/`YUY2`/`RGB32`) и скроллбар консоли.

---

## 2. Kenney UI Pack (9-Slice Panels, Accent Buttons & Sliders)
- **Репозиторий:** [`https://github.com/ereborstudios/kenney-ui-pack`](https://github.com/ereborstudios/kenney-ui-pack) (оригинальный автор: Kenney Vleugels — `https://kenney.nl/assets/ui-pack`)
- **Зафиксированный коммит:** `6ab7fc90e56163e16873d618343eb2a7c7631019`
- **Лицензия:** **CC0 1.0 Universal (Public Domain)** (`assets/ui/kenney_ui/LICENSE.txt`).
- **Файлы (`assets/ui/kenney_ui/`):**
  - `grey_panel.png`, `blue_panel.png` (`100x100`) — 9-slice карточки статусов ADB и виртуальной камеры, а также декоративная рамка оверлея;
  - `blue_button00.png`, `green_button00.png`, `grey_button00.png` — акцентные CTA-кнопки (`Start Virtual Cam`, `Connect ADB`);
  - `grey_sliderHorizontal.png`, `grey_sliderUp.png`, `blue_boxCheckmark.png`, `grey_box.png`.

---

## 3. Kenney Game Icons Pack (Toolbar, Pipeline & Diagnostic Console Icons)
- **Репозиторий:** [`https://github.com/ereborstudios/kenney-game-icons`](https://github.com/ereborstudios/kenney-game-icons) (оригинальный автор: Kenney Vleugels — `https://kenney.nl/assets/game-icons`)
- **Зафиксированный коммит:** `f1dda4cdf21a89a6ccd830ad9732901e8832977a`
- **Лицензия:** **CC0 1.0 Universal (Public Domain)** (`assets/ui/kenney_icons/LICENSE.txt`).
- **Файлы (`assets/ui/kenney_icons/*.png`, `50x50` RGBA White):**
  - `../icons/phone-camera.ico` — многокадровая иконка приложения, собранная из `kenney_ui/blue_panel.png` + `kenney_icons/video.png` (оба исходника CC0 1.0; без сторонних/генерируемых векторных элементов).
  - **Устройства и поток:** `phone.png` (ADB-смартфон), `video.png` (`Phone camera`), `signal3.png` (ADB TCP/Wi-Fi), `power.png`, `forward.png`, `stop.png`, `pause.png`;
  - **OBS-трансформации и фильтры:** `contrast.png` (цветокоррекция), `zoomIn.png`, `zoomOut.png` (масштаб/кадрирование), `return.png` (поворот/сброс), `gear.png`, `wrench.png`, `barsHorizontal.png`, `menuGrid.png`;
  - **Встроенная консоль и статусы:** `information.png` (`INFO`), `warning.png` (`WARN`), `exclamation.png` (`ERROR`), `checkmark.png` (`OK`), `cross.png` (`DISCONNECTED`), `trashcan.png` (очистка лога).
