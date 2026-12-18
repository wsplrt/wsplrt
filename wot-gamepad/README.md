# WoT Gamepad — технический прототип для Мир Танков RU 1.47

**Статус: research prototype, не готовый мод и не установщик.**

Проект проверяет техническую основу для будущего клиентского мода с Xbox-контроллером. Сейчас реализованы только чтение XInput, нормализация аналоговых осей, события кнопок и C API. Интеграции с `Tanki.exe`, внутриигрового меню и управления ангаром/боем **пока нет**.

## Что уже есть

- портируемое C++17-ядро без сторонних зависимостей;
- radial deadzone, response curve, инверсия осей и нормализация курков;
- отдельные события `pressed` / `released`;
- сброс нажатых кнопок при отключении контроллера;
- stable C API для будущего моста с клиентом;
- read-only Windows-диагностика XInput;
- 12 нативных тестов и отдельный C API smoke test;
- скрипт сбора точной версии RU-клиента без загрузки данных куда-либо.

## Что намеренно не реализовано

- нет инъекции DLL, патчей `Tanki.exe` и обхода защиты;
- нет эмуляции клавиатуры/мыши и виртуального геймпада;
- нет автонаведения, автострельбы, макросов и прямых вызовов серверных методов;
- нет сетевого кода, телеметрии и доступа к account data;
- нет заявления, что полный мод уже возможен штатными средствами `.mtmod`.

## Сборка и тесты на Linux

Требуются C++17 compiler, `make` и Python 3 (только для C API smoke test):

```bash
cd wot-gamepad
make clean
make test
make shared
```

Результаты:

- `build/wotgp-tests` — нативные тесты;
- `build/libwotgp.so` — пример shared library с C API (на Windows будет DLL).

## Read-only диагностика Xbox-контроллера на Windows

Открой **x64 Native Tools Command Prompt for VS 2022** в корне `wot-gamepad` и выполни:

```bat
if not exist build\windows mkdir build\windows
cl /nologo /std:c++17 /EHsc /W4 /I native\include native\src\gamepad.cpp native\src\c_api.cpp native\windows\xinput_backend.cpp native\windows\diagnostic.cpp /Fo:build\windows\ /Fe:build\windows\wotgp-diagnostic.exe
build\windows\wotgp-diagnostic.exe
```

Программа только печатает состояние контроллера. Она **ничего не отправляет в игру**. Остановка — `Ctrl+C`. Нужны установленный Xbox-драйвер и контроллер, видимый Windows через XInput.

## Сбор данных о твоём клиенте

В обычной PowerShell (без администратора):

```powershell
& .\tools\Collect-ClientInfo.ps1 -GameRoot "C:\Games\Tanki"
```

Замени путь на свою папку, где непосредственно лежит `Tanki.exe`. Рядом с местом запуска появится `wotgp-client-info.json`. Скрипт записывает только имя/version/размер/SHA-256 EXE, имена PKG/MTMOD и строку `Build:` из первых строк `python.log`. Он ничего не отправляет в сеть и не меняет игру. Перед отправкой проверь JSON самостоятельно.

## Документы

- [Оценка интеграции с RU 1.47](docs/research-ru-1.47.md) — главный результат исследования, ограничения и дальнейшие этапы.
- [План проверки на ПК](docs/testing-plan.md) — что тестировать и какие логи нужны.

## Текущая проверка в sandbox

- C++ core: собран с `g++ 12.2`, все 12 тестов пройдены, повторный прогон с ASan/UBSan тоже прошёл.
- Shared library: собрана; C API smoke test через `ctypes` пройден.
- PowerShell collector: **не запускался**, в sandbox нет PowerShell.
- Windows XInput backend: исходник добавлен, но **не скомпилирован и не запущен в Linux sandbox**.
- Живой клиент Мир Танков 1.47: **не тестировался**.
