# Оценка клиентской интеграции геймпада — Мир Танков RU 1.47

## Вердикт

Запрос «полноценный клиентский мод, нативная поддержка Xbox, сразу ангар и бой, настройки внутри игры» **не подтверждён как реализуемый средствами штатного формата `.mtmod`**.

Можно исследовать гибридную архитектуру:

- нативное C++-ядро и XInput backend;
- минимальный клиентский bridge;
- внутриигровое окно настроек;
- подключение к существующим client input handlers.

Но даже для гибридного варианта загрузка native-кода, движение танка и навигация по всем типам интерфейсов требуют проверки на точной сборке. Изменение самого Core/BigWorld или `Tanki.exe` — отдельная engine-level задача вне стандартного mod API.

> **Update 2026-12-18:** ниже сохранён исторический research snapshot. После него в репозиторий добавлен alpha 0.1.0 candidate с client bridge, mapping, settings panel и installer; его фактический статус и открытые live gates см. в `README.md` и `validation-ru-1.47.md`. Ни один вывод ниже сам по себе не подтверждает живую совместимость.

## Исследованный snapshot

| Параметр | Значение |
|---|---|
| Публичный источник | `wotstat/wot-src`, ветка `mt-ru` |
| Commit | `7b3423eb87946480e751aec3b98ba7b0002a9b58` |
| `.version_name` | `1.47.0.8889` |
| Commit subject в `.publication.json` | `1.47.0.0 #2337` |
| Publisher | `lesta` |
| Client type | `sd` |
| Snapshot created | `2026-12-16T07:35:55.311682Z` |

Это публичные декомпилированные исходники, **не официальный SDK**. При проверке 2026-12-18 все поля установленного `version.xml`, включая `client 2395784` и `buildScriptsRevision 2381923`, совпали с `sources/version.xml` этого commit. Это подтверждает релевантность snapshot для скриптового исследования на уровне metadata, но не побайтовое совпадение EXE/PKG. FileVersion, размер и SHA-256 установленного `win64\Tanki.exe` зафиксированы в [журнале проверки](validation-ru-1.47.md).

## Что означает «не просто Python»

Актуальная документация описывает следующие факты:

- движок Core/BigWorld написан на C++, но через пользовательские моды изменяется «почти невозможно»;
- игровые скрипты используют Python 2.7;
- интерфейс смешанный: Scaleform/AS3, Coherent Gameface (HTML/CSS/JavaScript), Unbound и browser windows;
- `.mtmod` — ZIP-архив без сжатия, монтируемый в VFS;
- стандартная точка входа — импорт `mod_*.pyc` из `res/scripts/client/gui/mods`.

Следствия:

1. Можно вынести геймпадную логику в C++ и сделать native-looking UI. Это будет не «просто Python-скрипт».
2. Полностью убрать минимальный загрузчик из штатного `.mtmod` нельзя: клиент должен каким-то образом импортировать точку входа.
3. Расширение `.mtmod` само по себе не предоставляет API для загрузки DLL или изменения C++-движка.
4. Настройки можно добавить через custom view или ModsSettings API, но это не доказывает возможность управления каждым существующим экраном.

## Результаты анализа клиентского ввода

| Область | Что подтверждено исходниками | Текущая оценка |
|---|---|---|
| Чтение Xbox | XInput предоставляет кнопки, стики, курки и packet number; сырой ввод подтверждён на ПК через PowerShell | C++ core готов; Windows C++ backend ещё требует сборки и runtime-теста |
| Правый стик / камера | `AvatarInputHandler.handleMouseEvent(dx, dy, dz)` передаёт дельты текущему control mode | Перспективная точка интеграции, не проверена в живом клиенте |
| Кнопки боя | Есть `handleKeyEvent`, control modes и `CommandMapping` | Частично исследовано; синтетические события требуют отдельной проверки |
| Левый стик / движение | Штатный путь строит дискретные `MOVEMENT_FLAGS` и читает `BigWorld.isKeyDown` | Digital mapping возможен только после решения key state; плавный analog throttle не подтверждён |
| Выстрел | Control mode обрабатывает `CMD_CM_SHOOT`, далее используется штатная проверка выстрела | Нельзя заменять прямым вызовом server method; нужен ручной press/release path |
| Настройки мода | Возможны ModsSettings API или custom Scaleform/Gameface view | Технически перспективно, конкретный UI не реализован |
| Навигация по ангару | Интерфейс использует несколько UI technologies | Полная навигация не подтверждена |
| Browser windows | Документация относит их к немодифицируемым через обычные моды | Полное управление «абсолютно всем» не обещается |
| Native DLL/PYD | В snapshot есть `ctypes.CDLL`/`WinDLL` и native metadata `_ctypes.LoadLibrary`; официального native mod SDK не найдено | Правдоподобный C ABI candidate, но живая загрузка и стабильность не проверены |
| Изменение движка | Стандартный `.mtmod` его не предоставляет | Нужны SDK Lesta либо отдельный reverse-engineering проект |

## Камера: почему есть шанс, но ещё нет готового решения

В snapshot `AvatarInputHandler.handleKeyEvent(event)` преобразует client key event, а `handleMouseEvent(dx, dy, dz)` вызывает одноимённый метод текущего control mode. Arcade control mode передаёт дельты в `ArcadeCamera.update` и mouse vehicle rotator; sniper/strategic modes используют собственные камеры.

Это позволяет сформулировать гипотезу:

> Правый стик можно масштабировать по времени кадра и передавать как относительные `dx/dy` в существующий camera path, без вычисления цели и без автонаведения.

Обязательные условия будущей проверки:

- вызовы `BigWorld`/GUI выполняются только в главном клиентском потоке, не в XInput worker thread;
- используется `delta time`, иначе скорость зависит от FPS;
- отдельно настраивается чувствительность для arcade/sniper/SPG и zoom;
- при detached cursor, потере фокуса, паузе и disconnect дельты обнуляются;
- не вызываются server methods и не изменяется баллистика.

Пока это гипотеза, подтверждённая только чтением кода.

## Движение и кнопки: главная техническая проблема

В `Avatar.py` исследованного snapshot:

- `makeVehicleMovementCommandByKeys()` проверяет команды через `CommandMapping.isActive`;
- `CommandMapping.isActive()` читает физическое состояние через `BigWorld.isKeyDown`;
- результат — дискретные флаги `FORWARD`, `BACKWARD`, `ROTATE_LEFT`, `ROTATE_RIGHT`, `BLOCK_TRACKS`;
- `moveVehicle()` передаёт эти флаги в штатный client path.

Поэтому простого вызова `handleKey` может быть недостаточно: обработчик сработает, но последующее построение movement command может не увидеть синтетическую клавишу как зажатую. Кроме того, в этом пути не найден аналоговый параметр газа от `0…1`.

Недопустимый обходной путь — напрямую вызывать `cell.vehicle_moveWith` или `cell.vehicle_shoot` из мода. Прототип такого кода не содержит. Сначала нужно проверить поддерживаемый client input path; иначе полноценное движение нельзя считать реализованным.

## Интерфейс и настройки

Возможные варианты для следующего этапа:

1. **ModsSettings API** — быстрее добавить checkboxes, sliders, dropdowns и hotkeys, но появляется внешняя зависимость и зависимость от её совместимости.
2. **Custom Gameface view** — HTML/CSS/JS и ViewModel; подходит для отдельного окна настроек, требует регистрации ресурсов и проверки версии Gameface.
3. **Custom Scaleform/AS3 view** — вариант для старого интерфейса, но не решает навигацию по Gameface и browser windows.

Для будущего окна нужны как минимум:

- enable/disable и статус контроллера;
- deadzone для каждого стика и курков;
- response curve;
- чувствительность камеры по режимам;
- инверсия осей;
- переназначение кнопок;
- профиль «ангар» / «бой»;
- сброс к defaults.

Это проект UI, а не доказательство полной навигации по клиенту.

## Native bridge: граница прототипа

В прототипе определён C API с 32-битными полями, чтобы избежать зависящего от компилятора выравнивания структур. Он преобразует сырое состояние в нормализованный кадр и переходы кнопок.

В исследованном snapshot присутствуют стандартный `ctypes` с `CDLL`/`WinDLL` и native metadata `_ctypes.LoadLibrary`/`FreeLibrary`. Поэтому `ctypes.CDLL` с абсолютным путём к DLL, установленной вне VFS, является правдоподобным кандидатом для bridge **без внешнего injector**. Наличие interface в snapshot не доказывает его доступность и стабильность в embedded Python 2.7; живая загрузка остаётся отдельным gate. Подробности и вторичное предупреждение о native PYD — в [журнале проверки](validation-ru-1.47.md).

> **Фактический результат на установленном RU 1.47:** гипотеза `ctypes.CDLL` не прошла capability gate. Клиент исполнил наши PYC, но при импорте `ctypes` сообщил `ImportError: No module named _ctypes` до `CDLL`/загрузки DLL. Bytecode magic compatibility подтверждена косвенно, Python C ABI — нет. Uninstall и clean launch без мода позднее user-reported completed. Текущий in-process route остаётся stopped; подготовленный отдельный capability probe ещё не approved. См. `validation-ru-1.47.md` sections 8–9 и `capability-probe.md`.

Но намеренно **не реализованы**:

- загрузчик DLL/PYD в процесс игры;
- извлечение native binary из `.mtmod`;
- выбор совместимого Python/runtime ABI;
- инъекция или обход защиты;
- вызовы клиентских handlers.

Для гибридного мода позднее придётся решить, как native binary попадёт на диск и будет загружен. Это должно проверяться открыто, на точной сборке и с учётом правил Lesta. При блокировке загрузки обходить её не следует.

## Предлагаемая архитектура следующего прототипа

```text
Xbox controller
      |
      v
Windows XInput backend (read only)
      |
      v
C++ Processor: deadzone / curve / transitions
      |
      v
C API
      |
      v
Minimal client bridge  ---- queue to main client thread ----
      |                                                   |
      |                                                   v
      |                                      Existing client input handlers
      |
      +---- Configuration <---- In-game settings view
```

Правила архитектуры:

- native worker только читает контроллер и пишет в thread-safe queue;
- клиентские вызовы выполняются на main thread;
- все действия инициируются физическим вводом пользователя;
- нет auto-aim, auto-fire, input macros и network functionality;
- disconnect/focus loss генерирует neutral frame и released buttons;
- каждый этап имеет остановку при краше, блокировке или залипшем вводе.

## Что реально проверено здесь

- `g++ 12.2`, C++17, флаги `-Wall -Wextra -Wpedantic -Werror`;
- 12/12 нативных тестов пройдено, включая повторный прогон с ASan/UBSan;
- `libwotgp.so` успешно собрана;
- отдельный smoke test через `ctypes` пройден: ABI, press, hold, disconnect;
- проверены deadzone, response curve, clamping, инверсия, курки, края кнопок, disconnect и C API.

Отдельно на Windows ПК подтверждены запуск collector schema 2 и сырой XInput: `xinput1_4.dll`, оба стика/курка и все 14 кнопок. Физическое отключение/переподключение ещё не подтверждено; детали — в [журнале проверки](validation-ru-1.47.md).

**Не проверено:** MSVC build, Windows C++ XInput backend, normalized runtime на физическом контроллере, загрузка в клиент, камера, движение, UI и совместимость с другими модами.

## Следующие decision gates

1. **Identity gate:** metadata `version.xml` совпали со snapshot, EXE зафиксирован по version/размеру/SHA-256; побайтовое сравнение EXE/PKG остаётся открытым.
2. **Hardware gate:** сырой XInput подтверждён; остаются disconnect/reconnect и Windows C++ normalized runtime.
3. **Rules gate:** явно оценить допустимость controller input mod и native bridge по правилам Lesta; при неоднозначности получить уточнение поддержки до in-client probe.
4. **Load gate:** read-only in-client probe без управления игрой.
5. **Camera gate:** только правый стик в тренировке/replay.
6. **Input gate:** кнопки и движение через штатные handlers.
7. **UI gate:** настройки и каждый тип интерфейсных окон по отдельности.

Только после этих этапов можно честно оценить сроки и возможность полного гибридного мода. Engine-level вариант требует отдельного решения о reverse engineering конкретного EXE либо официального SDK/участия Lesta.

## Первичные ссылки

- [Публикация и версия snapshot](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/.publication.json)
- [Сверенный `sources/version.xml`](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/version.xml)
- [`ctypes` в snapshot](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/common/Lib/ctypes/__init__.py)
- [AvatarInputHandler: key/mouse input](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/client/AvatarInputHandler/__init__.py#L353-L405)
- [ArcadeControlMode: shoot и mouse delta](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/client/AvatarInputHandler/control_modes.py#L551-L626)
- [Avatar: movement flags](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/client/Avatar.py#L1810-L1875)
- [CommandMapping: BigWorld.isKeyDown](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/client/CommandMapping.py#L198-L229)
- [Avatar: штатная shoot logic](https://github.com/wotstat/wot-src/blob/7b3423eb87946480e751aec3b98ba7b0002a9b58/sources/res/scripts/client/Avatar.py#L1959-L1994)
- [Документация: компоненты и `.mtmod`](https://docs.wotstat.info/guide/first-steps/introduction/)
- [Документация: Gameface](https://docs.wotstat.info/guide/scripting/gameface-theory/)
- [Документация: ModsSettings API](https://docs.wotstat.info/guide/integrations/mods-settings/)
