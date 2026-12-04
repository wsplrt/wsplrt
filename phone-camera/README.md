# Phone camera Studio — Rust + Direct2D + DirectShow/MF Virtual Camera (Windows x64)

Десктопное приложение для Windows 10/11 на **Rust + Direct2D**, принимающее низколатентный видеопоток с камеры Android-смартфона по **ADB** (USB / Wi-Fi TCP), обрабатывающее изображение в стиле **OBS Studio** и публикующее итоговый поток в системную виртуальную веб-камеру с именем **`Phone camera`**, совместимую с **Discord, Google Chrome, Microsoft Edge, Mozilla Firefox, Telegram Desktop, Zoom и OBS**.

---

## 1. Архитектура модулей (Cargo Workspace)

```mermaid
flowchart LR
    subgraph Android["Android Смартфон"]
        CAM["Camera2 H.264 / screenrecord"]
    end

    subgraph HostApp["phone-camera.exe (Rust Host Studio)"]
        ADB["phonecam-adb\nADB Smart-Socket 127.0.0.1:5037\nUSB / Wi-Fi TCP + Auto-Reconnect"]
        DEC["phonecam-pipeline::decoder\nAnnex-B Demux + OpenH264\n+ Standby SMPTE Generator"]
        OBS["phonecam-pipeline\nTransform (Scale/Crop/Pos/Rot/Flip)\nColor LUT + Kelvin WB + Unsharp 3x3\nPNG 9-Slice Overlays & Vignette"]
        D2D["phonecam-ui-d2d\nDirect2D + DirectWrite\n100% Open-Source Sprite Atlases\n(TGUI Black + Kenney CC0)"]
        DIAG["phonecam-diagnostics\nLock-Free Ring Buffer\nADB & VCam Live Telemetry"]
    end

    subgraph IPC["Zero-Copy Shared Memory IPC"]
        SHM["Local\\PhoneCameraSharedFrame_v1\nDouble-Buffered Atomic Slots\nNV12 / YUY2 / RGB32 + Win32 Event"]
    end

    subgraph VCamDLL["phone_camera_vcam.dll (COM In-Proc Server)"]
        DS["DirectShow IBaseFilter + IPin\nIAMStreamConfig + IKsPropertySet\nFriendlyName = 'Phone camera'"]
    end

    subgraph Clients["Приложения-потребители"]
        APPS["Discord / Chrome / Edge / Firefox / Telegram"]
    end

    CAM ==>|"H.264 Annex-B TCP"| ADB
    ADB --> DEC --> OBS
    OBS -->|"BGRA8 GPU CopyFromMemory"| D2D
    OBS ==>|"NV12 / YUY2 / RGB32"| SHM
    SHM ==>|"WaitForSingleObject + Memcpy"| DS ==> APPS
    ADB -.-> DIAG
    OBS -.-> DIAG
    SHM -.-> DIAG
    DIAG -.-> D2D
```

### Структура крейтов в `phone-camera/`

| Крейт | Артефакт | Назначение |
| :--- | :--- | :--- |
| `crates/phonecam-diagnostics` | `rlib` | Потокобезопасный хаб телеметрии ADB и `Phone camera`, кольцевой буфер логов, фильтрация по уровням (`TRC`/`INF`/`WRN`/`ERR`) и подсистемам |
| `crates/phonecam-vcam-ipc` | `rlib` | Разделяемая память `Local\PhoneCameraSharedFrame_v1` (двойная буферизация без блокировок), именованный `Event` синхронизации кадров, проверка регистрации COM в реестре |
| `crates/phonecam-adb` | `rlib` | Прямой клиент протокола ADB (`127.0.0.1:5037`), автообнаружение USB и Wi-Fi/TCP устройств, туннелирование `scrcpy-server` (`video_source=camera`) с фоллбэком на `screenrecord`, экспоненциальный реконнект |
| `crates/phonecam-pipeline` | `rlib` | Демультиплексор H.264 Annex-B + декодер `OpenH264`, трансформации в стиле OBS, цветокоррекция (LUT + ББ в Кельвинах + Unsharp Mask 3x3), PNG-оверлеи и конвертеры `BGRA8 -> NV12 / YUY2 / RGB32` |
| `crates/phonecam-vcam-driver` | `phone_camera_vcam.dll` (`cdylib`) | Нативный 64-битный COM/DirectShow фильтр видеозахвата с видимым именем **`Phone camera`** (`CLSID {E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}`) |
| `crates/phonecam-ui-d2d` | `rlib` | Аппаратный UI на `Direct2D` + `DirectWrite`, рисующий все панели и контролы через `DrawBitmap` исключительно из открытых текстурных паков (`TGUI Black` + `Kenney CC0`) |
| `crates/phonecam-app` | `phone-camera.exe` (`bin`) | Главное Win32-приложение (Per-Monitor DPI v2), объединяющее рабочий цикл Direct2D, конвейер кадров и панель диагностики |

---

## 2. Выбор технологии виртуальной камеры под Windows

В экосистеме Windows 10/11 существует три подхода к созданию виртуальной веб-камеры:

1. **Kernel-Mode AVStream (`ks.sys` драйвер ядра)** — требует EV Code Signing сертификат, прохождение аттестации Microsoft WHQL Hardware Lab Kit или отключение Secure Boot (`bcdedit /set testsigning on`), что неприемлемо для удобного десктопного развёртывания.
2. **Media Foundation `MFCreateVirtualCamera` (Windows 11 22H2+ API)** — работает только на новых сборках Windows 11, требует регистрации системного COM-активатора с правами администратора/MSIX и не покрывает Windows 10 или старые DirectShow-приложения.
3. **Выбранный подход: 64-битный User-Mode DirectShow Source Filter (`CLSID_VideoInputDeviceCategory`) с полной поддержкой моста Media Foundation (`FrameServer` / `devenum`)**:
   - Регистрируется обычной командой `regsvr32 phone_camera_vcam.dll` без драйвера ядра и без отключения Secure Boot.
   - Реализует `IBaseFilter`, `IPin`, `IAMStreamConfig`, `IEnumMediaTypes` и критически важный для Chromium/WebRTC интерфейс **`IKsPropertySet` (`AMPROPSETID_Pin` -> `PIN_CATEGORY_CAPTURE`)**.
   - Публикует бинарный дескриптор `FilterData` (`REGFILTER2`) и `FriendlyName = "Phone camera"` в ветке `CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}`.
   - Отдаёт форматы **`NV12`** (нативный для Discord WebRTC, Chrome, Edge), **`YUY2`** (Firefox, Zoom) и **`RGB32`** при `1920x1080 @ 60 FPS` и `1280x720 @ 60 FPS`.

---

## 3. Открытые текстурные паки UI (Direct2D)

Весь интерфейс рендерится строго через `ID2D1RenderTarget::DrawBitmap` и 9-slice разбиение из готовых открытых паков (см. `assets/ui/THIRD_PARTY_ASSETS.md`):

1. **`texus/TGUI` — тема `Black` (`Black.png` + `Black.txt`)** — лицензия **Zlib** (`https://github.com/texus/TGUI`, коммит `a54ff6364568`). Используется для 9-slice доков, вкладок, кнопок состояний (`Normal`/`Hover`/`Down`), ползунков, чекбоксов и скроллбара консоли.
2. **`Kenney UI Pack` (`ereborstudios/kenney-ui-pack`)** — лицензия **CC0 1.0 Public Domain** (`https://github.com/ereborstudios/kenney-ui-pack`, коммит `6ab7fc90e561`). Используется для 9-slice карточек статусов и акцентных кнопок `LIVE / PAUSED`, а также рамки оверлея.
3. **`Kenney Game Icons` (`ereborstudios/kenney-game-icons`)** — лицензия **CC0 1.0 Public Domain** (`https://github.com/ereborstudios/kenney-game-icons`, коммит `f1dda4cdf21a`). PNG-иконки смартфона, камеры, сигнала ADB, цветокоррекции, трансформаций и индикаторов консоли. Иконка окна/EXE `assets/icons/phone-camera.ico` собрана из CC0 `video.png` и `blue_panel.png` и встроена в Windows-ресурс приложения.

Для повторной загрузки и проверки SHA-256 контрольных сумм всех текстур:
```bash
python3 scripts/fetch_ui_assets.py
```

---

## 4. Сборка, регистрация камеры и запуск (Windows 10/11 x64)

### Требования
- **Rust stable** (`x86_64-pc-windows-msvc`) + Visual Studio Build Tools (C++ workload; требуется `cmake`/`nasm` или MSVC для сборки `openh264` из исходников);
- **Android Platform Tools (`adb.exe`)** в `PATH` (на Android включите «Отладку по USB» и подтвердите RSA-запрос на телефоне);
- Для захвата **именно камеры** требуется scrcpy-server v2.7 в `/data/local/tmp/scrcpy-server.jar` (однократно загрузите совместимый сервер командой `adb push scrcpy-server /data/local/tmp/scrcpy-server.jar`). Без Camera2-сервера программа может предложить `screenrecord` как резервный источник **экрана**, который не является камерой.

### Шаг 1. Сборка приложения и DLL виртуальной камеры
```powershell
cd phone-camera
cargo build --workspace --release
```
В каталоге `target\release\` будут созданы:
- `phone-camera.exe` — студия захвата, OBS-обработки и Direct2D UI;
- `phone_camera_vcam.dll` — COM/DirectShow провайдер виртуальной камеры **`Phone camera`**.

### Шаг 2. Регистрация виртуальной камеры `Phone camera`
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register-vcam.ps1
```
*(Также можно нажать кнопку **`Reg VCam`** прямо во встроенной диагностической консоли приложения).*

### Шаг 3. Запуск и проверка в Discord / Браузерах
1. Включите **Отладку по USB** на Android-смартфоне и подключите его кабелем (или по Wi-Fi: `adb tcpip 5555 && adb connect <IP>:5555`).
2. Запустите `.\target\release\phone-camera.exe`.
3. Настройте масштаб, кадрирование, поворот, цветокоррекцию и слои в реальном времени на превью.
4. Откройте **Discord** (*Настройки -> Голос и видео -> Камера*) или **Chrome / Edge / Firefox** и выберите камеру **`Phone camera`**.

Ползунки в инспекторе двигаются нажатием и перетаскиванием по всей полосе; вертикальный скроллбар консоли перетаскивается мышью, а колесо мыши листает журнал. В окне сразу показывается рамка запуска, не дожидаясь загрузки всех текстур. Если в диагностике появляется `EOF`, смотрите статус первых полученных байт: приложение удерживает процесс scrcpy-server до конца сессии и выдаёт отдельную ошибку, если поток не прислал кадры за 10 секунд.

Вкладка **Layers & ADB** позволяет выбрать `adb.exe` и `scrcpy.exe` (папка scrcpy содержит `scrcpy-server`); выбранные пути сохраняются в `%APPDATA%\PhoneCamera\settings.toml`. Кнопка **«Захват камеры через scrcpy.exe»** останавливает стандартные попытки ADB и запускает `scrcpy.exe --video-source=camera --camera-facing=back --no-audio`; кадр scrcpy подхватывается в OBS-пайплайн и виртуальную камеру. Оставьте окно scrcpy видимым и не свёрнутым: этот режим захватывает изображение окна рабочего стола. Нажмите ту же кнопку, чтобы закрыть scrcpy и вернуться к обычному ADB Camera2-режиму.
