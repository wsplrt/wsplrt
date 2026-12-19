# Live acceptance plan для WOTGP 0.1.0 alpha

> **СТОП: текущий live candidate отозван после `ImportError: No module named _ctypes` и client crash. Не выполняй sections 1–6 и не переустанавливай package/install kit.** Сейчас разрешены только uninstall и один clean launch без мода по section 7. Sections 1–6 сохранены как будущий план после отдельного capability review; offline safety tests не разблокируют их. Используй тестовый аккаунт и тренировочную комнату, не рейтинговые бои. Идентификация RU 1.47, сырой XInput и crash evidence задокументированы в [журнале](validation-ru-1.47.md).

## 0. Правила и остановка

Исследованные страницы Lesta не дают однозначного разрешения именно на controller input mod/native DLL bridge. При неоднозначности нужен запрос в поддержку. Не используй мод для достижения/наград и не обходи предупреждение защиты.

Немедленно закрыть клиент и удалить мод через `tools/Uninstall-Wotgp.ps1`, если появились краш, предупреждение защиты, залипший ввод, действие после потери фокуса или конфликт с другим модом. Сохрани только релевантный фрагмент `mods\configs\wotgp\wotgp.log`, без account data.

## 1. Сборка и installation transaction

> Исторический результат, **не разрешение на повторение**: MSVC build и standalone preflight ранее пройдены для DLL SHA-256 `B2B82536ED0420BDF80A7339C77E7B6D8AE9ECD8D069B5ABA67DA74FAC97F987`. Live package SHA-256 `fa1d1e28af9b5c10dac6febc01b528305b7d0f6f61ad745b3c92216635cb644e` и manifest `98081344460635a40cc06e71574bef4afd9293c79e357f4069d8e8984273472c` **отозваны после краша**. Первичная installation завершилась, но client loading failed из-за missing `_ctypes`; standalone `connected=True`, `slot=0` не доказывает совместимость с клиентом.

1. Закрой игру и убедись, что `version.xml` всё ещё описывает `1.47`; иначе установщик должен отказать без `-AllowUntestedVersion`.
2. Используй уже собранный hash-bound package из install kit. Повторный `Test-Native.ps1` уже passed с `connected=True`, `slot=0`; installer повторит preflight сам. Если DLL или sources изменились, повтори VS build и release с Python 2.7. Installer не должен собирать или подменять DLL сам; при отсутствии/несовпадении binding он обязан отказать. Проверь x64 PE32+ и exports через `dumpbin`.
3. Проверь, что установлены только:
   - `mods\1.47.0.0\wsplrt.wotgp_0.1.0.mtmod`;
   - `mods\wotgp\native\wotgp_x64.dll`;
   - `mods\configs\wotgp\settings.json` при первом запуске.
4. Сверь `backup-manifest.json`, SHA-256 package/DLL и hash `win64\Tanki.exe` до/после. PKG metadata не должна измениться.
5. Повтори установку поверх неё: старый package/DLL должны попасть в новый timestamped backup, а существующий `settings.json` — остаться без перезаписи.

**Gate:** MSVC build, standalone C# preflight, deterministic hash-bound release и первичная installation уже отработали. Остаются reinstall, refusal на unbound/stale inputs, искусственный rollback и uninstall; static parse и Zig cross-link их не заменяют.

## 2. Загрузка с безопасным default — FAILED / ЗАБЛОКИРОВАНО

Первый live запуск дал repeated `ImportError: No module named _ctypes` during `native.py` import; monitor также зафиксировал `EXCEPTION_ACCESS_VIOLATION`. Не запускай клиент с модом повторно. Новый entry/native barrier проходит simulated offline tests, но не добавляет отсутствующий `_ctypes` и не является client compatibility fix.

Следующие шаги сохранены только для будущего capability-reviewed candidate:

1. В `settings.json` оставь `"enabled": false` и запусти клиент.
2. В `wotgp.log` найди `ready`, XInput library name и synthetic-event probe result.
3. Нажимай стики/кнопки outside panel: игра не должна реагировать.
4. Отпусти все controls и нажми **Back + Start**. Панель должна открыться; underlying game UI не должен одновременно перемещаться.

**Gate:** `.mtmod` импортирован, внешняя DLL загружена через `CDLL`, font/DDS ресурсы читаются, `BigWorld.KeyEvent` и `MouseEvent` создаются. Если probe failed, не включай input и не обходи блокировку.

## 3. Панель и persisted settings

- D-pad/левый стик меняет selected row с repeat; left/right меняет numeric value; A переключает bool; B/Start закрывает.
- Измени deadzone, sensitivity и poll interval; закрой панель и перезапусти клиент — значения должны сохраниться, `.bak` должен появиться.
- Включи master input только после успешного probe. При неудачном apply master должен остаться/стать `false`.
- Повреди копию `settings.json` в отдельном эксперименте: load не должен молча принять partial values или перезаписать corrupt file до явного save.

**Gate:** русский font atlas отображается без missing glyphs, selection highlight совпадает с Rows, нет native GUI callback crash.

## 4. Ангар

После explicit enable проверь по отдельности:

1. D-pad и левый стик: arrows, начальная задержка и repeat.
2. A → Enter, B → Escape.
3. Scaleform windows, Gameface/Unbound views, popups/context menus — каждый тип отдельно; успех одного не переносится на остальные.
4. Текстовый input и embedded browser: полное управление не обещается; не считаются пройденными без отдельного результата.
5. Физическая клавиатура и мышь продолжают работать; при virtual key совпадает с physical key не должно быть двойного press или преждевременного release.

## 5. Бой — только training room

Проверяй по одному действию и после каждого отпускай все controls:

| Действие | Ожидаемый ручной путь |
|---|---|
| Левый стик/D-pad | Дискретные forward/back/rotate через текущий `CommandMapping`; без analog throttle |
| Правый стик | Camera dx/dy с delta-time scaling; без вычисления цели и auto-aim |
| RT | Один manual press → штатный `CMD_CM_SHOOT`; удержание не должно превращаться в auto-fire |
| LT | Ручное переключение alternate control mode |
| A | Handbrake через `CMD_BLOCK_TRACKS` |
| LB/RB | Zoom commands через текущий mapping |

Дополнительно:

- измени keyboard binding в игре и проверь, что resolver выбирает новый primary key; chord/satellite bindings могут быть unsupported и должны быть отключены для action, а не угаданы;
- проверь arcade/sniper/SPG отдельно, dual-gun/auto-shoot/siege/respawn/postmortem — отдельные неподтверждённые случаи;
- открой игровой GUI-курсор и observer mode: battle mapping должен быть suspended;
- не должно появиться прямых вызовов `cell.vehicle_moveWith`, `cell.vehicle_shoot` или других server methods из мода.

## 6. Fail-closed и coexistence

1. Удерживай movement, затем отключи USB/Bluetooth: virtual keys должны быть released.
2. Переподключи с зажатой кнопкой/стиком: до neutral никакого action; после neutral работает только новое ручное действие. Если доступен второй контроллер, проверь переключение XInput slot с зажатой кнопкой.
3. Удерживая ввод, переключись на другое окно и вернись: до neutral никакого action. Повтори для open/close панели, disable, ангар↔бой и `fini`.
4. Зажми физическую W и одновременно virtual W: mod не должен отправить key-up за физическую клавишу.
5. Проверь чистый клиент и профиль с другими модами отдельно; scoped `CommandMapping` wrapper должен восстановиться, если другой mod ещё не обернул его поверх.

Offline tests покрывают логику этих случаев, но живой client может вести себя иначе.

## 7. Удаление и restore — единственный текущий Windows шаг

Сейчас, с полностью закрытой игрой, выполни уже выданный updated uninstaller из существующего kit:

```powershell
cd D:\doawnloadsi\wotgp-alpha-install-kit\wotgp-alpha-install
$root = (Get-Location).Path
pwsh -NoProfile -ExecutionPolicy Bypass -File "$root\tools\Uninstall-Wotgp.ps1" -GameRoot "D:\Tanki"
```

Затем **один раз запусти чистый `D:\Tanki\win64\Tanki.exe` без WOTGP**, не подключай controller input и не переустанавливай мод. Пришли результат uninstall и результат clean launch. Если чистый клиент тоже крашится, пришли только новый relevant error fragment; не пытайся чинить это переустановкой мода.

После подтверждённого clean launch: `Uninstall-Wotgp.ps1` должен был удалить только own `.mtmod`/DLL и по default сохранить settings/backups; EXE/PKG остаются untouched. Восстановление предыдущего package/DLL из timestamped backup и остальные live gates остаются заблокированными до capability review.

## Что прислать сейчас

Только: (1) завершился ли uninstall и его итоговые строки, (2) запустился ли чистый клиент без мода, (3) при новом чистом краше — relevant error fragment. Не присылай токены, ник, пароли, полные account data или повторный live-controller result.
