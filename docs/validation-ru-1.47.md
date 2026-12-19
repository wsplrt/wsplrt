# Проверка установки RU 1.47.0.0 — 2026-12-18

Это журнал исследовательской проверки, а не свидетельство готовности мода. Локальные полные пути и account data здесь не сохраняются.

## 1. Идентификация клиента

Collector schema 2 успешно запущен на Windows через отдельный процесс PowerShell 7. Он выбрал `win64\Tanki.exe`, а не корневой EXE.

| Параметр установленного клиента | Значение |
|---|---|
| `version` | `v.1.47.0.0 #2337` |
| `client` | `2395784` |
| `overrides` | `8220 RU` |
| `localization` | `27378` |
| `target_region` / `realm` / `build_profile` | `RU` / `RU` / `RU` |
| `branch` | `1.47` |
| `buildScriptsRevision` | `2381923` |
| Относительный путь игрового EXE | `win64\Tanki.exe` |
| EXE FileVersion | `1.47.0.25 #2394290` |
| EXE ProductVersion | `1.47.0.0` |
| EXE size | `71281664` bytes |
| EXE SHA-256 | `CEB41C011DFD3E67E3C47F63047DAD212357611AB27D57ACB6C346E1C435D0BD` |

[`sources/version.xml` исследованного snapshot](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/version.xml) содержит те же значения всех перечисленных полей `version.xml`, включая `client` и `buildScriptsRevision`. Следовательно, соответствие установленного клиента и публичного snapshot **подтверждено на уровне метаданных версии**, и snapshot релевантен для исследования скриптов этой сборки.

Это не побайтовое сравнение: публичный эталонный SHA-256 для игрового EXE и хеши всех установленных PKG не установлены. Роль корневого `Tanki.exe` по одним метаданным также не определяется; он не использовался как целевой игровой бинарник.

## 2. Физический Xbox/XInput-контроллер

`tools/Test-XInput.ps1` успешно запущен на Windows. Использовалась системная `xinput1_4.dll`, контроллер имел XInput index `0`.

Подтверждено по переданным фрагментам:

- оба стика достигают `-32768` и `32767`;
- оба курка достигают `0` и `255`;
- все 14 отслеживаемых кнопок наблюдались хотя бы в одном из запусков: A, B, X, Y, четыре направления D-pad, START, BACK, LEFT/RIGHT_THUMB и LEFT/RIGHT_SHOULDER;
- `LEFT_THUMB` (L3) подтверждён маской `0x0040`, `RIGHT_THUMB` (R3) — `0x0080`;
- повторяющийся `packet_number` соответствует неизменному состоянию и не означает остановку опроса.

В выбранных фрагментах явного покоя радиальная величина отклонения составила примерно:

| Ось | Наблюдаемый диапазон | Default deadzone | Результат для этих фрагментов |
|---|---:|---:|---|
| Левый стик | `0.17…4.13%` | `18%` | Ниже deadzone |
| Правый стик | `0.40…3.71%` | `16%` | Ниже deadzone |

Это не калибровка контроллера и не повод менять defaults: фрагменты покоя выбирались из лога вручную.

**Ещё не подтверждено:** физическое отключение/переподключение во время диагностики, сброс `pressed_buttons` в Windows C++ runtime, потеря фокуса и поведение внутри клиента. В присланных фрагментах сообщения `disconnected`/`connected` отсутствуют; завершение без финальной строки само по себе не доказывает отключение контроллера.

## 3. Возможность native bridge через клиентский Python

В том же публичном snapshot присутствуют:

- [стандартный `ctypes/__init__.py`](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/common/Lib/ctypes/__init__.py) с `CDLL`, `WinDLL` и `LibraryLoader.LoadLibrary`;
- [native metadata `_ctypes.pyi`](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/stubs/_ctypes.pyi) с `LoadLibrary` и `FreeLibrary`.

Это подтверждает наличие соответствующих Python/native interfaces **в исследованном snapshot**. Из него следует правдоподобный кандидат `ctypes.CDLL` для будущего C ABI bridge без внешнего injector.

Живая попытка закончилась **до `CDLL`**: установленный клиент не смог импортировать native `_ctypes`, несмотря на наличие `.pyi` в публичном snapshot. Таким образом metadata не доказывает runtime capability. Фактический DLL path, стабильность выгрузки и native-механизм monitor `ACCESS_VIOLATION` остались недоказаны; clean launch без мода позднее user-reported passed. Отдельное вторичное предупреждение [setuptools-wotmod](https://github.com/jhakonen/setuptools-wotmod) говорит о крашах WoT при загрузке native PYD; оно не доказывает поведение именно этой RU-сборки, но bundled PYD нельзя считать безопасным обходом без отдельного ABI review.

В alpha 0.1.0 добавлены C ABI `wotgp_xinput_poll`/`wotgp_xinput_library_name`, live `processor_set_config`, read-only `wotgp_client_has_focus` и Python `ctypes.CDLL` bridge с явными prototypes. Portable Linux stub возвращает unavailable и zeroed state; Windows backend читает XInput и сравнивает PID foreground window с PID клиента. Standalone Windows preflight passed, но в клиенте import завершился missing `_ctypes` до загрузки DLL; текущий in-process `CDLL` route поэтому capability-blocked.

## 4. Правила Lesta

- [Официальный список запрещённых модов](https://tanki.su/ru/content/guide/ban/nonusefulmods/) запрещает моды с чрезмерным преимуществом, включая автоприцеливание, раскрытие позиций/«тумана войны» и изменения игровых параметров.
- [Официальная статья о ботах](https://tanki.su/ru/content/guide/ban/bot/) приводит пункт 2.1.7 против программ, имитирующих действия пользователя, кликеров и макросов для накопления достижений.

Эти страницы не дают явного разрешения именно на controller input mod, native DLL bridge или in-client probe. Отсутствие контроллера в списке запрещённых модов нельзя считать разрешением. Перед живой пробой нужна отдельная проверка применимых правил и, при неоднозначности, уточнение у поддержки Lesta. Прототип не должен содержать auto-aim, auto-fire, macros, автономные действия и прямые вызовы server methods.

## 5. Состояние decision gates

| Gate | Состояние |
|---|---|
| Metadata identity / relevance of public script snapshot | **Подтверждено** |
| Exact installed EXE identity | **Зафиксировано размером, version и SHA-256**; публичное побайтовое сравнение недоступно |
| Raw XInput hardware | **Основной ввод подтверждён**; disconnect/reconnect и slot change остаются |
| Windows C++ build и normalized runtime | **MSVC build и standalone preflight passed на Windows ПК**; DLL SHA-256 `B2B82536ED0420BDF80A7339C77E7B6D8AE9ECD8D069B5ABA67DA74FAC97F987`; ABI/exports/structures/normalization/edges/disconnect/reset/focus query passed; первый опрос видел `connected=False`, повторный из install kit после подключения контроллера — `connected=True`, `slot=0` |
| Native DLL load inside client | **FAILED / capability blocked**: repeated live runs produced `ImportError: No module named _ctypes` during `native.py` import before `_fail`; monitor recorded `EXCEPTION_ACCESS_VIOLATION`. Uninstall + clean launch now user-reported completed; do not reinstall before capability review |
| Camera / movement / hangar / battle integration | Alpha code и offline tests созданы; live behavior не проверено |
| In-game settings UI | Passive native panel реализована; font/render/input live не проверены |
| Automatic installer | **Первичная installation completed на Windows ПК** после исправлений `.Trim()` для `version.xml` и `$manifestData` для case-insensitive collision с `[string]$Manifest`. Внутренний preflight passed с `connected=True`, `slot=0`; package/DLL/default settings установлены в ожидаемые relative paths, post-copy hash проверены, EXE/PKG unchanged. Rollback/reinstall ещё не проверены; updated uninstall и clean launch без мода **user-reported completed** после краша. Независимой проверки файлов на ПК sandbox не выполнял |
| Deterministic `.mtmod` package | Live package `fa1d1e28af9b5c10dac6febc01b528305b7d0f6f61ad745b3c92216635cb644e` **отозван после краша**. Новый offline safety package после import/entry barriers: две byte-identical hash-bound сборки; package `e4547af6c802ce6b1d60ed574d5fcfa18ac73db02f0b4423f2dcd2ee7d7db010`, manifest `9d37fb73a23228fd9d646980ce2fc29ba8f10bf348ab3d314462683b93c64e33`, DLL `b2b82536ed0420bdf80a7339c77e7b6d8ae9ecd8d069b5aba67da74fac97f987`. Release/Python 2.7 import и packaged simulated-failure checks passed; **не для установки** без capability review |
| Offline client/native tests | Clean run: 12/12 C++ tests + C API smoke + Win32-stub syntax + 65/65 Python tests under Python 2.7.18 and 3.11; ранее ASan/UBSan passed; Windows/live behavior не доказаны |

Дополнительный offline check: Zig 0.17.1 cross-link дал `/tmp/wotgp-zig-final.dll` (x64 PE32+, 10 exports, SHA-256 `bc55c05cbbb751871146a3aa474a438fe33d07fef8772c8a5716f50f51d14c95`). Этот артефакт не входит в `dist`/package, не загружался в Windows и не используется для bound package. MSVC build и standalone preflight подтверждены отдельно; live client gate **failed/capability-blocked**, clean baseline без мода позднее user-reported passed.

## 6. Подтверждённый Windows native gate

На Windows 11 x64 первая MSVC-сборка остановилась на `LNK2019` для `GetForegroundWindow` и `GetWindowThreadProcessId`. В `Build-Native.ps1` добавлена явная линковка `user32.lib`; повторная сборка успешно создала x64 PE32+ DLL и проверила десять exports. SHA-256 этой DLL: `B2B82536ED0420BDF80A7339C77E7B6D8AE9ECD8D069B5ABA67DA74FAC97F987`.

Первый standalone preflight остановился на PowerShell reflection invocation: `Add-Type -PassThru` возвращает основной класс и вложенные types. После выбора основного типа по точному имени, проверки сигнатуры `Run(string, uint32)` и явных null-проверок повторный запуск сообщил:

- `PASS LoadLibrary and 10 C exports; ABI 1; sizes Config=24 RawState=40 Frame=44`;
- `PASS Windows C++ normalization, press/release edges, disconnect and reset`;
- `PASS read-only XInput poll via xinput1_4.dll; connected=False; slot=-1`;
- `PASS read-only foreground-focus query; focused=False` для standalone PowerShell.

Первый опрос вернул `connected=False; slot=-1`. После подключения контроллера повторный preflight из install kit с `-ExpectedAbi 1` вернул `PASS read-only XInput poll via xinput1_4.dll; connected=True; slot=0` при том же DLL SHA-256. Это подтверждает видимость контроллера через native bridge в standalone PowerShell, но **не** подтверждает reconnect, slot switching, focus loss или поведение в игре. После этих исправлений clean run прошёл с 12/12 C++ tests, C API smoke, Win32-stub syntax и 58/58 Python tests под Python 2.7.18 и 3.11 на тот момент; статический разбор PowerShell scripts plus embedded C# также passed. Две последующие hash-bound release-сборки были byte-identical по `cmp` для package и manifest.

## 7. Installer gate result

Ранние запуски installer безопасно остановились до изменений файлов: сначала на пробелах в `version.xml`, затем на case-insensitive collision между `[string]$Manifest` и `$manifest`. После `.Trim()` и переименования JSON object в `$manifestData` первичная installation завершилась успешно:

- внутренний preflight прошёл с `connected=True`, `slot=0` и тем же DLL SHA-256;
- установлены `mods\1.47.0.0\wsplrt.wotgp_0.1.0.mtmod`, `mods\wotgp\native\wotgp_x64.dll` и fail-closed `mods\configs\wotgp\settings.json`;
- installer сообщил о successful post-copy package/DLL hash checks, созданном `backup-manifest.json` и неизменных EXE hash/PKG metadata.

Это подтверждает **один first-time installation path**. Reinstall поверх существующих файлов, preservation существующих settings, отказ на stale/unbound inputs, искусственный rollback и uninstall остаются отдельными непроверенными gates.

## 8. Live crash и текущая остановка

При первом live запуске package `fa1d1e28…b644e` загрузился как mod package, после чего повторные запуски дали одинаковый traceback: `mod_wsplrt_wotgp.init` → import `runtime.py` → import `native.py` → `ctypes/__init__.py` → **`ImportError: No module named _ctypes`**. Ошибка возникает до `WotgpClient.init()` и его `_fail`, поэтому прежний entry point пробрасывал её в `gui/mods`. Monitor независимо зафиксировал `EXCEPTION_ACCESS_VIOLATION` с одинаковым callstack hash в двух crash reports. Без анализа minidump точный native-механизм access violation **не утверждается**; последующие `stopMusic`/messenger ошибки считаются secondary shutdown errors, не root cause.

Добавлены два барьера: missing ctypes теперь превращается в catchable `NativeError`, а entry `init/fini` логирует import/init exceptions через `traceback.print_exc()` вместо проброса в client. Clean run прошёл с 65/65 Python tests под Python 2.7.18 и 3.11, 12/12 C++ tests и остальными offline checks. Отдельный full-init regression simulates Windows lazy-ctypes settings fallback: init/fini contained, failed=True, initialized=False, disabled settings preserved and no temporary files leaked. Упакованные PYC нового safety package `e4547af6…d7db010` прошли simulated missing-_ctypes и runtime-import failure tests; две сборки package/manifest byte-identical.

**Это только offline safety evidence. Отсутствующий `_ctypes` по-прежнему не позволяет `ctypes.CDLL` bridge работать в этом клиенте.** Uninstall и clean launch теперь user-reported completed; повторная установка запрещена до capability review. Старый install kit нельзя использовать.

## 9. Clean baseline и подготовленный capability probe

Пользователь сообщил: updated uninstall завершился **и чистый клиент запустился без WOTGP**. Это закрывает requested clean-baseline gate на уровне user report. Результат подтверждает работоспособность клиента без мода, но не доказывает точный native-механизм прежнего `ACCESS_VIOLATION` и не является повторным разрешением на mod launch.

Подготовлен отдельный [capability probe](capability-probe.md), который не входит в основной release/install kit. Он использует только `sys`/`imp`/`os` discovery и собственный sanitized JSON report; не импортирует inspectable modules, не загружает native code, не запускает процессы, не опрашивает контроллер, не dispatches input и не использует network. Absolute paths, `sys.path`, environment и account data исключены.

Clean suite после добавления probe: 65/65 Python tests под Python 2.7.18 и 3.11. Две deterministic probe сборки byte-identical; package SHA-256 `84cd1985919b23986adf77636fd96451f7037b73d5a7bd29790c4a0c48eb1311`, manifest `03b90fb59f29cd49870f8a853d297a90da194931f578b4a52a8bd7ed2071a1a4`. Packaged PYC прошёл simulated full init/fini с import guard и missing `_ctypes`/`_socket`/`_subprocess`. Артефакт остаётся в игнорируемом `dist/`, не опубликован и **не разрешён к запуску без явного одобрения пользователя**.

Клиент исполнил предыдущие WOTGP PYC, что подтверждает bytecode magic compatibility, но не Python C ABI. Поэтому bundled `_ctypes.pyd` или IPC/helper architecture сейчас не выбираются вслепую.

## Вывод

Текущий live candidate **остановлен и не совместим с идентифицированным клиентом из-за missing native `_ctypes`**. Uninstall и clean launch user-reported completed. Следующий gate — явно одобренный non-invasive capability report и выбор поддерживаемого input/native route; текущий package, install kit и повторный live input по-прежнему запрещены.
