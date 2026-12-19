# WOTGP capability probe 0.1.0 — подготовлен, запуск НЕ разрешён

## Зачем нужен

После подтверждённого `ImportError: No module named _ctypes` нельзя обоснованно выбрать между bundled Python extension, in-process DLL и out-of-process helper. Публичные `.pyi` metadata и наличие pure-Python `socket.py`/`subprocess.py` не доказывают доступность native `_ctypes`, `_socket`, `_subprocess` или Python C ABI в установленном клиенте.

Отдельный probe собирает только факты о runtime. **Он не является новой версией мода и не разблокирует WOTGP package/install kit.**

## Текущий gate

- Пользователь сообщил: updated uninstall завершился и чистый клиент запустился без WOTGP. Это user-reported clean-baseline result, не независимая проверка sandbox.
- Запуск capability probe требует отдельного явного разрешения пользователя. До него ничего не устанавливать и не запускать.
- Основной WOTGP candidate остаётся остановленным; controller input и synthetic dispatch запрещены.

## Что probe делает

- читает `sys.version`, `sys.hexversion`, platform, byteorder, maxint и bytecode magic;
- через `imp.find_module` выясняет origin/suffix для ограниченного списка modules, **не импортируя и не исполняя их**;
- через `hasattr` проверяет наличие `os.spawnv`, `os.P_NOWAIT`, `os.system`, `os.popen`, **не вызывая их**;
- проверяет существование фиксированного списка относительных candidates для `python27.dll`/`_ctypes.pyd` только на filesystem;
- пишет собственный `mods/configs/wotgp-capability/capability.json` либо выводит JSON в stdout, если report записать нельзя.

## Чего probe не делает

- не загружает DLL/PYD и не вызывает `LoadLibrary`/`CDLL`;
- не импортирует inspectable modules (`ctypes`, `socket`, `subprocess` и другие из списка);
- не запускает процессы и не вызывает process APIs;
- не опрашивает контроллер, не создаёт и не отправляет key/mouse events;
- не использует network, injector, обход защиты или server methods;
- не включает основной WOTGP package, resources, settings или native DLL;
- не записывает absolute paths, `sys.path`, environment values, tokens или account data.

Filesystem result не доказывает отсутствие файла внутри VFS/PKG. Bytecode magic compatibility не доказывает C ABI compatibility.

## Offline evidence

- Clean suite: **65/65 Python tests под Python 2.7.18 и 3.11**, 12/12 C++ tests, C API smoke и Win32-stub syntax.
- Четыре probe tests проверяют import guard, sanitization, confinement report и containment ошибок.
- Поля `design`/`design_limits` декларируют кодовую границу probe; это не runtime measurements. Import-guard tests — отдельное offline evidence.
- Packaged PYC прошёл полный simulated `init/fini`: target imports blocked, `_ctypes`/`_socket`/`_subprocess` simulated missing, report sanitized.
- Две deterministic сборки совпали по `cmp`; package contains exactly `meta.xml` и один entry PYC, без native binaries.
- Локальный offline package SHA-256: `84cd1985919b23986adf77636fd96451f7037b73d5a7bd29790c4a0c48eb1311`.
- Локальный offline manifest SHA-256: `03b90fb59f29cd49870f8a853d297a90da194931f578b4a52a8bd7ed2071a1a4`.

Эти artifacts находятся в игнорируемом `dist/` и **не опубликованы как install kit**. Offline success не является Windows/client acceptance.

## Решения после report

1. Если будет идентифицирован совместимый `_ctypes`/Python C ABI, любое bundled PYD потребует отдельного hash binding и ABI review; автоматически подсовывать его нельзя.
2. Если доступен asynchronous process launch, out-of-process helper будет новой архитектурой с отдельными IPC, focus, lifetime, manifest и Lesta-rules gates; он не считается уже одобренным.
3. Если поддерживаемого route нет, native candidate останавливается; injector или обход ограничения не используются.

## Разработка

```bash
python3 tools/build_capability_probe.py --python27 /path/to/python2.7
```

Build script компилирует только `diagnostics/capability/mod_wsplrt_capability.py`; основной `tools/build_release.py` не включает probe в WOTGP package.
