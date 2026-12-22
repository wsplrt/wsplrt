# MemePop — Android (нативный Kotlin)

Полноценное Android-приложение: плавающая кнопка поверх мессенджеров,
появляется через AccessibilityService («спец. возможности»), когда открыто поле ввода.

## Как собрать
1. Открой папку `android/` в Android Studio (Hedgehog+), она сама скачает Gradle 8.9, AGP 8.5.2 и Kotlin 2.0.20.
   Если нет файла `gradlew` — выполни один раз в терминале с JDK 17: `gradle wrapper --gradle-version 8.9`
   (или просто нажми Sync в Android Studio — wrapper создастся).
2. `local.properties` создастся автоматически (SDK укажет Studio). Шаблон — `local.properties.example`.
3. Run ▸ app на телефоне или эмуляторе (minSdk 26, targetSdk 34).

## Что разрешить после установки (иначе кнопка не появится)
1. **Настройки приложения → Поверх приложений** — иначе WindowManager не покажет кнопку.
2. **Специальные возможности → MemePop** — сервис замечает фокус поля ввода и показывает/прячет кнопку.
   Содержимое экрана НЕ читается (`canRetrieveWindowContent=false` в `accessibility_service_config.xml`).

## Архитектура
- `overlay/MemeAccessibilityService.kt` — события фокуса EditText / окна IME → показать/скрыть кнопку.
- `overlay/OverlayService.kt` — круглая кнопка (TYPE_APPLICATION_OVERLAY), таскается, размер/цвет/прозрачность из настроек.
- `overlay/OverlayMenuActivity.kt` — шторка снизу с анимацией: поиск, сетка, тап = отправить файлом.
- `data/Providers.kt` — Giphy / Tenor / Reddit / Imgflip / Openverse (ключи в настройках, демо-ключ Giphy уже стоит).
- `util/SendHelper.kt` — скачивает файл в cache и отдаёт через FileProvider в share-sheet (ACTION_SEND): мессенджер получает файл, не ссылку.
- `ui/SearchFragment/FavoritesFragment/EditorFragment/SettingsFragment.kt` — поиск, папки и избранное,
  редактор (фон + стикер + текст, PNG-экспорт), настройки источников/кнопки/тем.
- `data/Store.kt` — локальное хранение: папки, избранное, свои картинки, настройки. Серверов нет.

## CI: готовый APK собирается на Windows

Workflow [`.github/workflows/build-memepop-apk.yml`](../../.github/workflows/build-memepop-apk.yml)
запускается на `windows-latest` при каждом пуше изменений в `android/` (и вручную через Actions):
ставит JDK 17 + Android SDK 34 + Gradle 8.9, генерирует wrapper, собирает `assembleDebug`
и публикует APK в GitHub Release `memepop-build-<run_id>` — файл доступен по прямой ссылке
`https://github.com/wsplrt/wsplrt/releases/download/memepop-build-<run_id>/MemePop.apk`
(debug-подпись, ставится на Android 8+).

## Ключи API
- Giphy: https://developers.giphy.com — бесплатный ключ за минуту; демо-ключ `dc6zaTOxFJmzC` уже прописан.
- Tenor: https://developers.google.com/tenor — вставляется в настройках приложения.
- Reddit / Imgflip / Openverse ключей не требуют.
