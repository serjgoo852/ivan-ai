# Иван Windows — безопасный переход истории чатов на SQLite

**Статус:** этап A реализован; этап B Bridge API реализован; этап C frontend adapter подготовлен, но rollout отключён до полного CI/GUI/Package; этапы D–F ещё не выполнены.  
**Дата:** 2026-12-01  
**Текущий источник:** browser localStorage, ключ `ivan-ai.chat-state.v1`.  
**Целевое хранилище:** SQLite в отдельной пользовательской папке данных IvanAI.

## 1. Цель и ограничения

Перевести историю диалогов из браузерного localStorage в управляемую SQLite-базу, не теряя ни одного чата, сообщения, порядка, выбранного диалога или пользовательского состояния, которое уже сохраняется в текущем объекте состояния.

Обязательные свойства:
- не удалять и не перезаписывать исходный localStorage до полной проверки SQLite;
- создавать проверяемую резервную копию исходного JSON до первой записи;
- выполнять импорт одной транзакцией;
- проверять количество чатов/сообщений, порядок, значения и контрольные хеши;
- повторный запуск после сбоя должен быть безопасным и идемпотентным;
- иметь явный путь отката/экспорта;
- хранить базу и резервные копии вне каталога установки и временного PyInstaller bundle;
- не отправлять историю на сервер или в облако;
- не выполнять миграцию на компьютере пользователя без отдельного разрешения и готового релизного пакета.

## 2. Подтверждённая текущая модель

В `ui/app.js`:
- ключ хранения: `ivan-ai.chat-state.v1`;
- начальное состояние: `{ chats: [], activeId: null, compact: false }`;
- объект чата: `{ id, title, messages }`;
- объект сообщения: как минимум `{ role, text }`, а незавершённый запрос дополнительно имеет `pending: true`;
- история читается при старте через JSON.parse(localStorage.getItem(...));
- каждое изменение состояния сохраняется целиком через JSON.stringify(state);
- при старте незавершённые pending-сообщения превращаются в обычное сообщение «Запрос не был завершён. Отправьте сообщение повторно.»;
- порядок чатов и сообщений значим: список истории отображается в обратном порядке, а сообщения — в исходном.

В `app/ivan_ai/data_paths.py` уже есть `get_managed_data_root()`: Windows использует `%LOCALAPPDATA%\\IvanAI`, Linux/macOS используют пользовательский data directory. Эту функцию следует использовать, а не создавать параллельную папку.

Важно: в текущей модели чатов нет подтверждённых полей timestamp. Миграция не должна выдумывать даты создания/изменения. Порядок следует сохранить явными ordinal-полями.

## 3. Целевое размещение и схема

Файл базы: `<managed_data_root>/ivan-history.sqlite3`.  
Каталог резервных копий: `<managed_data_root>/backups/`.

Предлагаемые таблицы:

### chats
- `id TEXT PRIMARY KEY` — исходный chat.id без преобразования;
- `title TEXT NOT NULL` — исходное название;
- `position INTEGER NOT NULL UNIQUE` — исходный индекс в массиве chats;
- `extra_json TEXT NOT NULL DEFAULT '{}'` — дополнительные поля чата, если они появятся в старых/будущих версиях.

### messages
- `id INTEGER PRIMARY KEY`;
- `chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE`;
- `position INTEGER NOT NULL` — исходный индекс сообщения в чате;
- `role TEXT NOT NULL`;
- `text TEXT NOT NULL`;
- `pending INTEGER NOT NULL DEFAULT 0` — незавершённые сообщения нормализуются по текущему startup-поведению до импорта;
- `extra_json TEXT NOT NULL DEFAULT '{}'`;
- `UNIQUE(chat_id, position)`.

### app_state
- `key TEXT PRIMARY KEY`;
- `value_json TEXT NOT NULL`.

Сюда сохраняются `activeId`, `compact` и любые дополнительные верхнеуровневые поля состояния. Это не даёт потерять состояние при расширении UI-модели.

### metadata
- `key TEXT PRIMARY KEY`;
- `value TEXT NOT NULL`.

Хранит `schema_version`, дату миграции, источник миграции, количество импортированных объектов и версию формата. Версия схемы SQLite независима от версии приложения.

Включить SQLite foreign keys. Все SQL-запросы — параметризованные. Для записи использовать транзакции; включить безопасный режим синхронизации, не отключая durability ради скорости.

## 4. Миграционный протокол

1. **Preflight:** проверить, что bridge доступен, каталог данных доступен для записи, JSON существует/отсутствует, формат и размеры укладываются в установленные лимиты. Никаких изменений базы или localStorage на этом шаге.
2. **Снимок источника:** получить исходную строку localStorage без модификации; сохранить её в резервный файл с уникальным именем и метаданными (UTF-8). Рассчитать SHA-256 исходных байтов. Сброс/удаление ключа запрещены.
3. **Валидация:** разобрать JSON; проверить верхнеуровневую структуру, chats array, уникальность и непустоту chat.id, типы title/messages, допустимые роли и строковый message.text. Неизвестные дополнительные поля сохранять в extra_json/app_state, а не выбрасывать.
4. **Нормализация:** применить только уже существующее поведение восстановления pending-сообщений; зафиксировать это преобразование в migration report. Остальные поля/значения не переписывать.
5. **Импорт:** открыть SQLite, проверить версию схемы, выполнить schema creation/upgrade и вставку в одной транзакции. При любой ошибке выполнить rollback.
6. **Проверка:** перечитать записи из SQLite в детерминированном порядке; сравнить число чатов и сообщений, activeId/compact/дополнительные поля, каждый role/text и position. Рассчитать SHA-256 канонического нормализованного представления и сравнить с ожидаемым.
7. **Фиксация:** только после успешной проверки записать migration status = complete, source hash, imported counts и schema version. Исходный localStorage пока оставить нетронутым.
8. **Переключение приложения:** отдельным этапом перевести UI на bridge API чтения/записи SQLite. До прохождения отдельного набора тестов localStorage остаётся резервным источником. Не включать dual-write без чёткой стратегии разрешения конфликтов.
9. **Наблюдение и откат:** на первых версиях сохранять исходную копию localStorage. При ошибке SQLite показывать явное сообщение и предлагать экспорт/восстановление; не показывать пустую историю как будто она новая.

## 5. Резервные копии и восстановление

- Сохранять исходный localStorage JSON в отдельном backup-файле до импорта.
- Резервная копия должна иметь SHA-256 sidecar/manifest с датой, размером, версией приложения и исходным ключом хранения.
- Создание backup — атомарное: писать временный файл, flush/fsync, затем rename.
- Не перезаписывать существующие backup-файлы.
- Реализовать export в JSON и import/restore с предварительной проверкой формата и хеша.
- Восстановление из backup сначала создаёт копию текущей базы, затем импортирует в транзакции.
- Политика ротации backup будет отдельной настройкой; автоматически удалять единственную/последнюю проверенную копию запрещено.

## 6. Обработка сбоев и конфликтов

- Повреждённый localStorage: не перезаписывать, сохранить исходные байты, показать ошибку и оставить ручной путь восстановления.
- Недоступна папка данных/нет места: миграцию не начинать, продолжить только в безопасном режиме текущей сессии с заметным предупреждением.
- SQLite integrity check не проходит: не переключать UI на базу; сохранить диагностический отчёт без содержимого переписки.
- Сбой во время импорта: транзакция откатывается, исходный localStorage и backup остаются.
- База уже импортирована с тем же source hash: повторный запуск должен подтвердить завершённое состояние, не создавать дубликаты.
- Тот же migration marker, но иной source hash: остановиться и запросить безопасное разрешение конфликта; не перезаписывать базу автоматически.
- Ошибка записи после переключения на SQLite: не подменять историю пустым состоянием; показать статус ошибки и сохранить возможность экспорта/восстановления.

## 7. Тестовая матрица до подключения UI

Обязательные unit/integration tests:
1. пустое состояние;
2. один чат с несколькими сообщениями;
3. много чатов, точное сохранение порядка и activeId;
4. Unicode, русский текст, emoji, кавычки, переводы строк и длинные сообщения;
5. pending-сообщение восстанавливается так же, как в текущем UI;
6. неизвестные дополнительные поля сохраняются без потерь;
7. дублирующийся chat.id / некорректная роль / неверные типы — отказ без записи;
8. backup создан до транзакции и совпадает по SHA-256;
9. ошибка посередине вставки приводит к полному rollback;
10. повторный импорт с тем же hash идемпотентен;
11. конфликт другого source hash не перезаписывает данные;
12. экспорт → импорт round-trip сохраняет канонический hash;
13. SQLite integrity_check и foreign_key_check успешны;
14. путь базы находится в managed data root, а не в bundle/install directory;
15. параллельное чтение/запись не теряет последние сообщения;
16. Windows CI: создание базы, закрытие/повторное открытие, резервное копирование и restore.

## 8. Этапы реализации

A. Сначала реализовать независимый Python storage module и тесты SQLite/backup/migration без изменения UI.  
B. Добавить bridge API с узким контрактом: load_chat_state, save_chat_state, export_chat_backup, validate/restore backup. API не должен принимать произвольный SQL или пути от UI.  
C. Добавить frontend adapter с асинхронной загрузкой состояния до первого render и сериализацией операций записи.  
D. Добавить migration UX/status, который не блокирует приложение и не скрывает ошибку.  
E. Прогнать все базовые, Windows, GUI и local-model CI gates; проверить installer и clean install/update сценарии на hosted runner.  
F. Только после всех gate считать SQLite основным хранилищем. Исходный localStorage и backup не удалять в первом релизе перехода.

## 9. Условия приёмки

- Ни один чат/текст/порядок/выбранный чат не потерян.
- Хеш проверенного импорта совпадает с нормализованным источником.
- Ошибка на любой стадии не разрушает исходную историю.
- Повторный запуск безопасен.
- Backup реально восстанавливается тестом.
- UI не начинает отображать пустую историю при ошибке базы.
- SQLite и backup находятся в постоянной пользовательской папке, переживают обновление приложения и не попадают в установочный каталог.
- Все CI gates зелёные.
- На ПК пользователя не выполнять миграцию и не устанавливать сборку без отдельного согласия.

## 10. Текущий вывод

Подтверждена структура localStorage и наличие общей пользовательской папки данных. Реализован независимый `app/ivan_ai/chat_history.py`: схема SQLite, чтение/запись состояния, сохранение неизвестных полей, нормализация прерванных сообщений, резервная копия исходного JSON с SHA-256 manifest, транзакционный импорт, идемпотентность/защита от конфликтной перезаписи, экспорт, проверяемое восстановление и integrity/foreign-key checks. Добавлены unit-тесты; Basic Checks, Windows Checks и Local Model Smoke на commit `5c39d70a4727dfdd32145ef22018bffc5d11aef8` завершились успешно. Windows GUI Recording на `9707add` завершился успешно; Windows Package на `9707add` на момент последней проверки оставался `in_progress`.

Важно: SQLite пока не подключён к `IvanBridge` и `ui/app.js`; интерфейс продолжает читать/писать только localStorage. Пользовательская история не переносилась и компьютер пользователя не затрагивался. Следующий шаг — добавить узкий тестируемый Bridge API (без произвольного SQL и путей от UI), затем проверить его изолированными тестами до изменения frontend.

## Актуальный статус реализации — 2026-12-01

- **Этап A — выполнен:** изолированный SQLite storage module, резервные копии, SHA-256, транзакционный импорт/restore и тесты.
- **Этап B — реализован частично, базовый API добавлен:** IvanBridge предоставляет load_chat_state, save_chat_state, export_chat_backup, restore_chat_backup и одноразовый import_chat_state_json. Импорт принимает снимок JSON строкой, создаёт исходную резервную копию до разбора, защищён от повторного дублирования и от перезаписи уже заполненной базы конфликтующим источником. Restore принимает только имя файла внутри управляемой папки; проверяет symlink и разрешённые пути. Есть bridge-тесты для импорта, конфликтов, backup/restore и symlink.
- **Этапы C–F — не выполнены:** frontend по-прежнему использует localStorage; асинхронный адаптер, миграционный UX и переключение основного хранилища ещё не сделаны. Установщик с этим этапом не подтверждён.
- CI на b00692978b11706e479aca2dc5edf2de9fc37370: Basic Checks и Windows Checks — SUCCESS; Local Model Smoke — ещё выполнялся на момент фиксации. Windows GUI Recording/Package на этом SHA не подтверждены.
- Следующий безопасный шаг: дождаться CI для тестового коммита с проверкой symlink, закрыть возможные ошибки и только затем проектировать frontend adapter. localStorage не удалять и не перезаписывать; при сбое не показывать пустую историю. На компьютере пользователя ничего не запускалось и не мигрировало.


## Дополнение 2026-12-01 — первый frontend adapter

- Добавлен `ChatHistoryStore.initialize_from_json()` и Bridge `initialize_chat_state_json()`: browser snapshot импортируется только в ещё не инициализированную базу; при наличии сохранённого состояния SQLite возвращается как авторитетный источник. Это предотвращает повторный импорт устаревшего localStorage после первого запуска.
- `ui/app.js` ожидает успешную инициализацию до первого render. Ошибка чтения/импорта показывает явное сообщение и не превращается в пустую историю.
- Записи SQLite сериализованы Promise-очередью; localStorage читается только как исходный snapshot и не изменяется после чтения.
- Backend и frontend contract tests добавлены. На HEAD `71ed4fe` Basic Checks SUCCESS; Windows Checks и Local Model Smoke ещё выполняются.
- UI-переключение подготовлено, но не включено. Этап C не считается принятым до завершения Windows/Local Model CI и последующих GUI/Package gates. Миграция на компьютере пользователя не выполнялась.

## Результаты CI gate — 2026-12-01

Все обязательные текущие CI gates завершились успешно:

| Gate | Run | Tested commit | Result |
|---|---:|---|---|
| Basic Checks | 46577634647 | d4b962d | SUCCESS |
| Windows Checks | 46577534599 | d4b962d | SUCCESS |
| Windows GUI Recording | 46577547075 | 2bac02a | SUCCESS |
| Windows Package | 46577547071 | 2bac02a | SUCCESS |
| Local Model Smoke | 46577552921 | d3da6a0 | SUCCESS |

Windows Package подтвердил сборку установщика и clean install/uninstall на hosted Windows runner. Local Model Smoke подтвердил Qwen3-1.7B Q4_K_M candidate: 5/5 тестов, peak working set 1,932,103,680 bytes. Qwen3-0.6B baseline: 4/5, ошибка точного формата в direction test. Реальный packaged desktop ответил 42 на арифметический prompt и корректно остановил дочерний llama-server. Все результаты относятся к CI runner, не к ПК пользователя.

**Решение по rollout:** SQLITE_HISTORY_ENABLED остаётся false. Полный CI зелёный, но перед переключением требуется отдельный audit startup race, write ordering, bridge unavailable, malformed snapshot, duplicate import, backup integrity/restore и миграционного UX. localStorage и пользовательскую историю не удалять и не переписывать. Не выполнять миграцию и не устанавливать приложение на ПК пользователя без отдельного согласия.


## Повторные проверки после SQLite hardening — 2026-12-01

Кодовый HEAD 8ffe892100fcf7de2783180eaeb68c537dd53f25.

| Gate | Run | Tested commit | Result |
|---|---:|---|---|
| Basic Checks | 46580538728 | 8ffe892 | SUCCESS |
| Windows Checks | 46580538802 | 8ffe892 | SUCCESS (179 tests) |
| Local Model Smoke | 46580539009 | 8ffe892 | SUCCESS |
| Windows Package | 46580517545 | 7897202 | SUCCESS |
| Windows GUI Recording | 46580517620 | 7897202 | SUCCESS |

Package and GUI runs used 78972023a926204d1927565652fedc0ba3640aca; comparison with current 8ffe892 confirms the only intervening change is the additional concurrency test in tests/test_chat_history.py, with no production-code difference.

Qwen3-1.7B Q4_K_M passed 5/5 deterministic Russian checks; peak working set 1,932,263,424 bytes. Qwen3-0.6B baseline passed 4/5 (direction exact-output assertion failed). The smoke report additionally verified loopback-only binding, API-key rejection for unauthenticated requests, authenticated chat success, and clean server shutdown. The packaged desktop answered 42 to 17 + 25; app and child server exited cleanly. The installer was built and its clean install/uninstall test passed on a hosted Windows runner.

**Rollout remains disabled.** SQLITE_HISTORY_ENABLED = false. Before any enablement, still audit Bridge-unavailable behavior, backup/restore integrity, malformed or partial snapshots, source conflicts, and recovery UX. Keep localStorage untouched; no migration or installation on the user's PC has occurred.


## Дополнение 2026-12-01 — защита манифеста резервной копии

Добавлен тест `test_bridge_restore_rejects_symlinked_manifest_without_changing_history`: восстановление должно отклоняться, если манифест JSON backup является символической ссылкой; сохранённое состояние остаётся неизменным. Проверка дополняет тест на symlink самого backup-файла.

На commit `99ef8e5eee847b5c59e62ad61817d8fae37a73d3` Basic Checks #661 и Windows Checks #627 завершились SUCCESS. Local Model Smoke #124 на момент фиксации ещё выполнялся, поэтому этот gate не засчитан.

Restore проверяет манифест (source key, schema version, размер, SHA-256), JSON и нормализованное состояние до резервирования текущей базы и применения нового состояния. Предварительная копия SQLite создаётся через SQLite online backup и проверяется `PRAGMA integrity_check`. Это не доказывает устойчивость ко всем TOCTOU/ancestor reparse-point сценариям; их ограничения сохраняются в аудите. `SQLITE_HISTORY_ENABLED` остаётся `false`; localStorage и пользовательская история не затрагиваются.


## Дополнение 2026-12-01 — cleanup резервной копии и повторный полный CI gate

В `_backup_database_before_restore` исправлен порядок закрытия ресурсов при неуспешном создании snapshot текущей SQLite базы перед restore. Target connection закрывается до удаления частичного файла (важно для Windows); source connection закрывается гарантированно даже при исключении во время закрытия target. Snapshot считается завершённым только после успешного `PRAGMA integrity_check`. HEAD: `8fb86a6eebc238bff95431f49551b1fe51d1596c`.

На этом HEAD все CI gates завершились SUCCESS: Basic Checks #668 (46612009498), Windows Checks #634 (46612009432), Local Model Smoke #128 (46612009348), Windows Package #167 (46612009352), Windows GUI Recording #125 (46612009501). Package/GUI/model проверки прошли на hosted runners; пользовательский компьютер не затрагивался.

**Rollout не включать:** `SQLITE_HISTORY_ENABLED = false`. localStorage не очищать и не переписывать. До обсуждения rollout продолжить негативный аудит backup/restore: ошибки backup и integrity_check, частичный snapshot, DB/WAL consistency, атомарность restore и ограничения TOCTOU/ancestor reparse points. Миграция истории и установка на ПК пользователя не выполнялись.


## Дополнение 2026-12-01 — checkpoint 0117: restore failure atomicity tests

На HEAD `0e440e0b9fa030a82138697730949e698b9abb9f` добавлены два regression tests в `tests/test_chat_history.py`: ошибка создания pre-restore snapshot не должна менять текущую историю; ошибка записи после частичного удаления должна приводить к rollback с сохранением прежнего состояния и проверяемой резервной копии. Basic Checks #672 (run 46616649487), Windows Checks #638 (46616649484) и Local Model Smoke #129 (46616649468) завершились SUCCESS на этом SHA.

Qwen3-1.7B Q4_K_M прошла 5/5 детерминированных русскоязычных smoke checks; peak working set 1,932,173,312 bytes. Qwen3-0.6B прошла 4/5 (direction exact-output assertion). Smoke также подтвердил loopback-only listener, отказ запросу без API key, успешный authenticated chat и clean shutdown. Это ограниченный smoke gate на hosted Windows CPU runner, не полная оценка качества модели.

Windows Package #167 и Windows GUI Recording #125 успешны на родительском HEAD `8fb86a6`; они не запускались на `0e440e0`, поэтому не считаются gates этого SHA. `SQLITE_HISTORY_ENABLED = false`; localStorage остаётся нетронутым, миграция и установка на ПК пользователя не выполнялись.

Следующий аудит: отказ backup и `integrity_check`, частичный snapshot, DB/WAL consistency, атомарность restore и ограничения TOCTOU/ancestor reparse points. Не включать SQLite до завершения всех проверок.


## Дополнение 2026-12-01 — checkpoint 0118: snapshot integrity exception и packaged model GUI smoke

На HEAD `8d88ef19638ecb1592323c7d217a6c1315a44e01` добавлен regression test для случая, когда сам SQL-вызов `PRAGMA integrity_check` выбрасывает исключение после online backup. Проверяется, что оба SQLite connection закрыты, а частичный snapshot удалён.

На этом SHA все три проверки завершились успешно: Basic Checks #678 (run `46622758824`, 192 tests), Windows Checks #644 (run `46622758636`) и Local Model Smoke #132 (run `46622758716`). Последний собрал packaged Ivan AI и выполнил реальный Qwen3-1.7B Q4_K_M запрос через desktop GUI; ответ получен от LocalLlamaServerProvider, приложение завершилось с кодом 0, llama-server child остановился. GUI evidence video прошёл валидацию и был загружен как artifact. Проверка выполнялась на hosted Windows x64 CPU runner, не на устройстве пользователя.

Отдельные Windows Package #167 и GUI Recording #125 были успешны на старом HEAD `8fb86a6`, а не на `8d88ef1`; не считать их gates текущего SHA. При этом run #132 включает собственную packaged real-model GUI smoke-проверку.

`SQLITE_HISTORY_ENABLED = false`. Rollout не включать; localStorage не очищать/не переписывать; миграция пользовательской истории и установка на ПК не выполнялись. Следующий аудит: транзакционный restore, close/cleanup exceptions, reparse-point и ancestor/TOCTOU ограничения. Абсолютную защиту от файловых гонок не заявлять.
