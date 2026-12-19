# WOTGP 0.1.0 alpha — Xbox controller candidate для Мир Танков RU 1.47

**СТОП: live candidate остановлен после краша клиента. НЕ устанавливай и НЕ запускай старый package/install kit.** В `python.log` подтверждён `ImportError: No module named _ctypes` при импорте `native.py` до fail-closed handler; monitor зафиксировал `EXCEPTION_ACCESS_VIOLATION`. MSVC DLL, standalone preflight и первичная installation ранее прошли, но клиентскому Python не хватает native `_ctypes`, поэтому текущий `ctypes.CDLL` bridge **не совместим с этим клиентом**. Добавлены import/entry fail-closed барьеры и offline-тесты, но они не добавляют `_ctypes` и не делают мод рабочим. Новый safety package собирается только для offline-проверки; переустанавливать его нельзя до отдельного capability review. Пользователь подтвердил завершение uninstall и успешный clean launch без мода; отдельный non-invasive capability probe подготовлен, но его запуск ещё НЕ разрешён.

## Что реализовано в коде

- read-only polling через системный `xinput1_4.dll`/`xinput1_3.dll`/`xinput9_1_0.dll`, нормализация осей, deadzone, response curve, button edges и XInput slot index;
- versioned C/cdecl API с явными `ctypes.argtypes/restype`; x64 processor handle передаётся как `c_void_p`, ABI mismatch отклоняется до создания processor;
- кандидат на синтетический ввод через `BigWorld.KeyEvent`/`MouseEvent` и штатный `game.handleKeyEvent`/`handleMouseEvent`, без injector и без изменения EXE/PKG;
- scoped расширение `CommandMapping.isActive` для удержания виртуальных movement keys; глобальный `BigWorld.isKeyDown` не подменяется;
- отдельные adapters: digital movement/camera/кнопки в бою и keyboard-style навигация в ангаре;
- passive native `GUI.Window`/`GUI.Text` settings panel без native focus/script callbacks; настройки сохраняются в JSON с `.bak`;
- release-all при disconnect, disable, смене контекста, потере foreground-фокуса и ошибке; neutral gate при старте, reconnect, смене XInput slot и возврате фокуса;
- deterministic uncompressed `.mtmod` с production entry `res/scripts/client/gui/mods/mod_wsplrt_wotgp.pyc`;
- установщик с проверкой manifest/SHA-256 и ABI, pin идентифицированного EXE, standalone native preflight, hash и `enabled=false` для default settings, timestamped backups, rollback, rehash установленных файлов и сверкой EXE/PKG metadata.

## Безопасный default и управление

`enabled=false` по умолчанию: после успешной загрузки доступны опрос и панель, но игра **не получает synthetic input**, пока ты сам не включишь управление. При старте и после reconnect требуется отпустить все кнопки, стики и курки (neutral gate).

| Контекст | Действие |
|---|---|
| Любой поддерживаемый контекст | **Back + Start** — открыть/закрыть панель и отпустить виртуальные клавиши |
| Панель | D-pad/левый стик — выбор; left/right — изменение; **A** — переключить/увеличить; **B** или **Start** — закрыть |
| Ангар, после enable | D-pad/левый стик — arrows с repeat; **A** — Enter; **B** — Escape |
| Бой, после enable | Левый стик/D-pad — дискретные forward/back/left/right через текущий `CommandMapping` |
| Бой | Правый стик — ручная камера с delta-time scaling |
| Бой | **RT** — manual fire; **LT** — alternate control mode; **A** — handbrake; **LB/RB** — zoom commands |

Движение танка **дискретное**, как W/A/S/D; аналоговый throttle `0…1` не реализован и не заявляется. Нет auto-aim, auto-fire, macros, автономных действий, keyboard/mouse virtual-device emulation и прямых вызовов `cell.vehicle_*`.

## Сборка и offline-проверка

Требуются C++17 compiler, `make`, Python 3 и Python 2.7. Из корня репозитория:

```bash
make clean
make test PYTHON27=/path/to/python2.7
make release PYTHON27=/path/to/python2.7
```

В текущем sandbox проверено:

- 12/12 C++ tests + C API smoke + Win32-stub syntax;
- 65/65 Python-тестов под Python 2.7.18 и те же 65 под Python 3.11;
- C++ tests также прошли с ASan/UBSan;
- release checker: 16 файлов, Python magic `03f30d0a`, ZIP_STORED, required paths/resources;
- live package SHA-256 `fa1d1e28af9b5c10dac6febc01b528305b7d0f6f61ad745b3c92216635cb644e` **отозван после краша — не использовать**;
- новый offline safety package после import/entry barriers: две byte-identical hash-bound сборки, package SHA-256 `e4547af6c802ce6b1d60ed574d5fcfa18ac73db02f0b4423f2dcd2ee7d7db010`, manifest SHA-256 `9d37fb73a23228fd9d646980ce2fc29ba8f10bf348ab3d314462683b93c64e33`; упакованные PYC прошли simulated missing-_ctypes/runtime-import tests, но package **не для установки** без capability review;
- отдельный capability probe: две byte-identical сборки, ровно meta.xml + один PYC, packaged simulated init/fini passed; package SHA-256 `84cd1985919b23986adf77636fd96451f7037b73d5a7bd29790c4a0c48eb1311`; артефакт не опубликован и **не разрешён к запуску**;
- Zig 0.17.1 cross-compile/link дал x64 PE32+ DLL с 10 unmangled C exports; этот `/tmp` артефакт не входит в release и **не загружался в Windows**;
- все 6 PowerShell scripts и embedded C# preflight прошли static tree-sitter parse; это **не исполнение, не компиляция C# и не PSScriptAnalyzer**.

Результаты сборки (каталог `dist/` игнорируется Git):

- `wsplrt.wotgp_0.1.0.mtmod`;
- `wsplrt.wotgp_0.1.0-manifest.json`;
- `settings.default.json`;
- `wotgp_x64.dll` после Windows build.

Font atlas и DDS уже лежат в `resources/`; Pillow нужен только для их пересборки:

```bash
python3 tools/build_assets.py --source /path/to/DejaVuSans.ttf
```

Лицензия DejaVu включена в package.

## Установка на Windows — ЗАБЛОКИРОВАНО

> Не выполняй эту историческую инструкцию для текущего candidate. Uninstall и clean launch уже подтверждены пользователем; повторная установка разрешена только для будущего отдельно одобренного capability-reviewed artifact.

1. **Закрой игру.** Используй тестовый аккаунт/тренировочную комнату, не рейтинговый бой. Отдельно оцени применимые правила Lesta: однозначного разрешения именно controller input mod/native bridge в исследованных страницах нет.
2. Для самостоятельной сборки из source нужны Visual Studio 2022 с **Desktop development with C++**, Python 3 и Python 2.7. Готовый install kit с уже связанными package/DLL их не требует.
3. Собери DLL и запусти standalone preflight. Он загружает её только в процесс PowerShell, проверяет C ABI/структуры и synthetic frames, затем делает read-only XInput/focus queries; в игру он не injectируется:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\Build-Native.ps1
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\Test-Native.ps1 -NativeDll .\dist\wotgp_x64.dll
```

4. Пересобери package, чтобы manifest содержал SHA-256 именно этой DLL и тот же ABI (замени путь к Python 2.7):

```powershell
py -3 .\tools\build_release.py --python27 "C:\Python27\python.exe"
```

5. Только после успешных предыдущих шагов запусти installer (замени путь на свой корень с `version.xml`):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\Install-Wotgp.ps1 -GameRoot "D:\Tanki"
```

Для Windows PowerShell 5 замени `pwsh` на `powershell.exe`. `Bypass` относится только к этому процессу; постоянная execution policy не меняется. Сначала открой scripts в редакторе и проверь их. **Если preflight failed или package не связан с exact DLL, installer не запускай.** Готовый install kit не требует Python на ПК; для самостоятельной пересборки нужен Python 2.7. DLL и вывод preflight можно передать для связанной пересборки здесь.

Installer сам не компилирует DLL и не игнорирует отсутствующий/старый hash. Он повторно запускает `Test-Native.ps1` до изменений файлов, сверяет package/DLL после preflight, проверяет x64 PE32+ и требует закрытый клиент. Полный номер игры выводится из `version.xml`: для твоей установки пакет попадёт в `mods\1.47.0.0`, а не в `mods\1.47`; при другом патче нужен `-AllowUntestedVersion` и отдельная проверка. Существующий `settings.json` сохраняется. Старые файлы только своего мода копируются в `mods\configs\wotgp\backups\<timestamp>\`; туда же пишется `backup-manifest.json`. `-AllowUntestedVersion` предназначен только для осознанного эксперимента.

Удаление без удаления настроек/backups:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\Uninstall-Wotgp.ps1 -GameRoot "D:\Tanki"
```

## Первый запуск и live acceptance

> **Сейчас этот план заблокирован.** Он относится только к будущему capability-reviewed package. Текущий live candidate отозван после missing-_ctypes crash. Uninstall и clean launch без мода уже подтверждены пользователем; это не открывает повторный mod launch.

1. Запусти клиент и открой `mods\configs\wotgp\wotgp.log`. Ищи `WOTGP ... ready`, имя XInput DLL и результат synthetic-event probe.
2. Отпусти все controls, нажми **Back + Start**. В панели выбери **«Включить управление»** и нажми **A**, затем **B**. Если probe/DLL failed, enable не включится; обходить блокировку нельзя.
3. Сначала проверь только навигацию в ангаре. Затем в тренировочной комнате по одному проверь движение, камеру, handbrake и **одиночный ручной выстрел RT**.
4. Во время удержания движения отключи контроллер/Bluetooth: движение должно прекратиться. После повторного подключения ничего не должно нажаться, пока ты не вернёшь controls в neutral. Повтори со сменой XInput slot, если доступен второй контроллер.
5. Удерживая движение, переключись на другое окно: ввод должен отпуститься; после возврата в игру снова требуется neutral. Проверь физическую клавиатуру/мышь, открытие игрового GUI, смену ангар↔бой и выход из клиента. В логе не должно быть повторяющихся errors.

Нужны только строку `ready`/probe result и фрагменты ошибок из `wotgp.log`; не присылай токены, ник, пароли или полный `python.log`.

**Немедленно остановись и удали мод** при краше, предупреждении защиты, залипшем движении/выстреле, вводе после потери фокуса или конфликте с другим модом. Python exception handler не может гарантировать безопасность нативного краша или блокировки загрузки DLL.

## Открытые live gates и ограничения

- не проверены фактический `.mtmod` loader, внешний DLL path, embedded `_ctypes`, конструкторы `BigWorld.KeyEvent`/`MouseEvent`, dispatch и native foreground-focus check в установленном RU 1.47;
- не подтверждены movement/fire/camera/hangar navigation, mixed Scaleform/Gameface/Unbound/browser UI и совместимость с другими модами;
- Windows MSVC build, standalone C# preflight и первичная installation ранее пройдены, но первый live запуск завершился крашем из-за missing `_ctypes`; uninstall и clean launch теперь user-reported completed. Required остаются capability review и явное разрешение на отдельный probe; offline tests не доказывают совместимость;
- digital mapping не даёт аналогового газа; полноэкранный/оконный режим, разные FPS и special vehicles требуют отдельной проверки;
- fail-closed/release-all — реализованный design и offline-тестированное поведение, не гарантия против любого native crash.

Нет DLL injection, EXE/PKG patching, protection bypass, telemetry, network functionality или доступа к account data. Installer не записывает в игровой EXE или PKG и проверяет их состояние до/после.

## Документы

- [План live-проверки](docs/testing-plan.md)
- [Журнал идентификации RU 1.47 и текущие gates](docs/validation-ru-1.47.md)
- [Исходное исследование client input](docs/research-ru-1.47.md)
- [Подготовленный capability probe — запуск не разрешён](docs/capability-probe.md)
