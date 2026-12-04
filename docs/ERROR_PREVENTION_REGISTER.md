# Реестр ошибок, причин, исправлений и регрессионных запретов

Последнее обновление: 2026-12-05  
Ветка: `integration/pr1-plus-ci-diagnostics`  
Назначение: постоянная карта уже обнаруженных проблем Ivan AI for Windows. Перед новым изменением и перед запуском теста сверять задачу с этим реестром. Не начинать расследование с нуля, если есть прежнее подтверждённое решение.

## Как читать статусы

- **FIXED + RETEST PASS** — исправление подтверждено повторной проверкой указанного сценария.
- **FIXED, BROADER GATE OPEN** — конкретный дефект устранён, но более широкий критерий ещё не пройден.
- **OPEN** — дефект или ограничение остаётся.
- **HYPOTHESIS** — правдоподобная причина, но причинность не доказана.
- **INFRA / OBSERVABILITY** — проблема запуска, отмены или видимости CI; не считать автоматически ошибкой приложения или модели.

## Текущая сводка

Последнее подтверждённое исполнение — Local Model Smoke #359, run `47369506639`, job `145168284391`, tested SHA `d37ad386e41d3f2ef33f79e68119d9bcc66c9057`: **FAILURE**. Технические проверки сборки llama.cpp, загрузки/метаданных Qwen3-4B, inference/resource, local HTTP/API key/shutdown и LocalLlamaServerProvider прошли. Packaged GUI выполнил 29 turns: 28 PASS / 1 FAIL; финальная проверка памяти ожидала «СЕВЕР», модель ответила «Русский язык». MP4 и smoke/GUI artifacts загружены.

Текущий code SHA до docs sync: `0691cce52c341a89777b4f380c2c42155e70e569`. Причина #359 установлена: local provider 24-message window сохранял первый и последний user turn и самые новые user turns, но при 29 user turns исключил второй turn с явной командой «Запомни ... СЕВЕР». В финальный запрос эта запись не попала; diagnostics system prompt содержал только языковую инструкцию. Это дефект выбора истории приложения, а не доказанная потеря факта моделью при наличии факта во входном контексте.

Внесён source fix: imperative remember/save turns и следующий assistant acknowledgement защищены как обязательные anchors при message-window selection и token-budget pruning. Если защищённые anchors не помещаются, запрос должен завершаться явной ошибкой вместо тихого удаления памяти. Добавлены три regression tests (overflow, exact 22-user-turn boundary, token-budget pruning); статус **SOURCE COMMITTED / RETEST PENDING**.

Подготовлен отдельный 22-turn Russian orthography training fixture (20 упражнений плюс начало/конец memory regression). Workflow manual-only запускает compileall + focused provider/workflow tests перед моделью и затем packaged GUI с `orthography-training`. Это не held-out orthography gate и не grade-three exam; grade3 остаётся заблокирован.

Статические проверки в текущей сессии: fixture JSON parse PASS; 22 questions / 20 orthography tasks; memory regex probe PASS; simulated message selection PASS. Полный Python tests, Windows/PowerShell runtime и реальный Qwen3 retest на новом SHA пока не выполнены. Текущий SHA не имеет нового workflow_dispatch run. PR #3 OPEN/DRAFT/NOT MERGED; main не изменён.
## E-035 — Learning Lab описан как готовый, но не реализован
- **Симптом:** в диалоге лаборатория называлась существующим инструментом, который можно запустить, однако recursive repository tree не содержит отдельного приложения/модуля/runner Learning Lab.
- **Причина:** концепция overlay была смешана с уже реализованными компонентами тестирования (TEST_STRATEGY, unit tests, local_provider_smoke, GitHub Actions).
- **Последствие:** потеря времени на поиск несуществующей точки запуска и ошибочные ожидания пользователя.
- **Предотвращение:** считать Learning Lab реализованным только после наличия проверяемого entry point, набора сценариев, evaluator, persistence результатов и сравнительного отчёта; проверять это по коду и тестам, а не по планам/записям.
- **Статус:** mismatch подтверждён аудитом recursive tree на HEAD `714c587fa8d8562e4b7d36fd5944e43c525bddbd`. Реализация ещё не начата. Следующий шаг — local checkout/runtime, исправление E-031/E-032/E-034, затем реализация и тестирование Lab.


### Обновление 2026-12-04 — E-031 / E-032 / E-034: source-level fix committed, runtime verification pending
- E-031: `tools/local_provider_smoke.py` теперь принимает `current trip city: Kazan` для Latin-script response и сохраняет кириллические варианты. Это устраняет ложное отклонение корректной транслитерации.
- E-032: диагностические поля оставшегося контекста используют null-safe расчёт; отсутствующая метрика не вызывает арифметическое исключение при формировании transcript.
- E-034: английские ожидания в `tests/test_main.py` приведены к production contract `Kazan`; запрет на кириллическое значение сохранён, native-script coverage не ослаблена.
- **Статус всех трёх:** source-level исправления закоммичены; focused/full test execution ещё не выполнен. Не закрывать ошибки до фактического PASS.


### E-035 — обновление статуса реализации (2026-12-04)
- Созданы `tools/learning_lab.py`, `tests/test_learning_lab.py`, `docs/LEARNING_LAB.md`; добавлен entry point с JSON persistence, baseline comparison и явным PASS/FAIL/INCONCLUSIVE.
- Исправлен обход local-first: модельный этап запускается только после успешного полного unit suite в режиме `--suite all`; при fail — SKIPPED.
- **Статус:** минимальный runner реализован на уровне исходников, но ещё не прошёл даже compile/focused tests. E-035 остаётся OPEN до runtime PASS и подтверждения реального Qwen3-4B прогона.


### E-035 — обновление 2026-12-04, checkpoint 0227
- Runner review дополнительно исправил разбор фактического unittest skipped output и предотвращает коллизии имён отчётов при быстрых повторах.
- **Статус:** минимальная реализация и unit tests присутствуют в ветке; runtime verification не выполнена. OPEN.


## E-035 — Смешение технического smoke и школьного экзамена
- **Риск:** произвольный длинный диалог о планировании поездки принимается за проверку школьных знаний; одновременно отдельный школьный fixture остаётся без полного GUI прогона.
- **Правило:** provider smoke проверяет только технический контракт, контекстное окно, API/auth и shutdown. Уровень знаний проверяется отдельным grade fixture через GUI recorder. Для текущего этапа только русский язык.
- **Контроль:** grade-3 fixture остаётся единственным источником вопросов; 31 вопрос должен быть отправлен и получен через IvanBridge 31/31, после чего каждый ответ оценивается по содержанию и объяснению. Не засчитывать по одному автоматическому regex PASS count.

## E-036 — Undefined multilingual failure gate after removing language probes
- **Риск:** удаление multilingual probe block оставляет ссылку на несуществующую переменную `multilingual_failures`, из-за чего smoke завершается NameError в конце.
- **Исправление:** удалить устаревший multilingual gate вместе с языковыми probe cases; проверять source references после изменения тестового scope.
- **Статус:** устранено статически в commit checkpoint 0228; runtime compile/execution ещё требуется.


## E-037 — Непреднамеренные автоматические повторные запуски CI
- **Риск:** push/path/pull_request triggers запускают несколько тяжёлых workflow при каждом изменении файлов, мешают последовательным экзаменам и расходуют runner time.
- **Правило:** в рабочей ветке Ivan AI все GitHub Actions workflow должны запускаться только вручную через `workflow_dispatch`, если пользователь отдельно не разрешил автоматизацию.
- **Контроль:** после изменения workflow проверить все файлы `.github/workflows/*.yml` и убедиться, что нет `push`, `pull_request`, `schedule`, `workflow_run` или других автоматических событий. Не удалять старую историю Actions как способ остановки: она не запускает jobs.
- **Статус:** устранено для всех шести workflow в рабочей ветке; #357 оставлен работать.


### Checkpoint 0230 — актуальное CI состояние и ручная политика (2026-12-04)
- #357 (`47288130289`, job `144893673650`, SHA `e781c608acee3d08eb3bbd53e051fd0964fc55bd`) остаётся IN_PROGRESS на Provider E2E; steps 1–9 SUCCESS, 11–16 PENDING. Не дублировать и не отменять.
- Branch HEAD `3ce39a399cd8877733ff0dee811d928e9d9c9262`; PR #3 OPEN/DRAFT/NOT MERGED.
- Все шесть workflow проверены на единственный trigger `workflow_dispatch`; старые Actions runs не удалять.
- Learning Lab runtime verification остаётся OPEN; не считать реализацию исходников подтверждённой до выполнения тестов.


## E-038 — Попытка заменить обучение орфографии prompt self-check проверкой
- **Симптом:** Qwen3-4B выдаёт искажённые русские слова; в smoke test добавлялась инструкция «проверь орфографию», но она не обеспечила устойчивого улучшения.
- **Причина:** prompt-level self-check — только контекстная инструкция, а не изменение параметров модели. Learning Lab не выполняет fine-tuning; Q4_K_M GGUF используется как inference artifact.
- **Риск:** объявить модель обученной после добавления prompt/примеров или сразу перейти к экзамену знаний.
- **Правило:** отдельный Russian orthography training gate: аудит и расширение SFT corpus → обучение на совместимых исходных весах → экспорт/квантование → practice → held-out orthography evaluation. Только PASS разрешает grade-three knowledge exam.
- **Статус:** OPEN / TRAINING NOT STARTED. Добавлен seed corpus из 24 примеров и training specification; веса не изменялись. Не использовать ASUS или платный compute без разрешения.


### E-039 — Local-model smoke harness referenced an undefined diagnostic provider
- **Симптом:** Local Model Smoke #357 завершился сразу после Qwen3 template probe с NameError: DiagnosticChatProvider is not defined at tools/local_provider_smoke.py:1006.
- **Причина:** A/B loop вызывал DiagnosticChatProvider(mode), но в актуальном файле был определён только ProviderRequestCapture; диагностический wrapper был потерян при последовательных правках.
- **Классификация:** дефект тестового harness. Не является ошибкой llama-server startup или доказательством отказа LocalLlamaServerProvider.
- **Исправление:** добавлен DiagnosticChatProvider, оборачивающий уже прогретый LocalLlamaServerProvider, применяющий параметры каждого A/B режима к реальному HTTP payload и восстанавливающий sampling/urlopen в finally. Commit 9e7774d34c489d0eb0a9df7071f35081f3e04c07.
- **Статус:** FIX COMMITTED / RETEST PENDING. Не считать исправленным до ручного Local Model Smoke на этом или более новом code SHA.
- **Не повторять:** перед real-model CI проверять, что все используемые в конце smoke script классы/функции действительно определены; не полагаться на предыдущие комментарии Notebook, если полный job log показывает обратное.


## E-040 — Независимый аудит: зафиксировать входные материалы и не путать снимки с актуальным кодом
- **Риск:** аудитор может принять копию файла из audit folder за изменённый production source либо за live-версию после создания папки.
- **Предотвращение:** явно указать дату/ветку снимка и хранить исходники только внутри `GIPSY_AUDIT_2026-12-04/`; production-файлы не редактировать. При анализе расхождений сверять точный SHA/blob и primary run artifacts.
- **Статус:** пакет создан; проверка конечного каталога/HEAD ещё выполняется. Тесты не запускались.

### E-040 status update — 2026-12-04
- **Status:** AUDIT PACKAGE CREATED + DIRECTORY VERIFIED. GitHub listing confirms 16 files. No tests/workflows were run and no production code was changed.
- When sharing the package, provide the folder URL at the exact branch; do not imply that Gipsy has already read or audited it.

## E-041 — Слишком узкий evaluator создавал ложные ошибки в орфографическом A/B

- **Симптом:** #357 помечал `с**об**ака` как ошибку из-за Markdown-разметки внутри слова; `Корни` не принималось вместо `корень`; `минеральные соли` отклонялось вместо `минеральные вещества`.
- **Причина:** проверка regex выполнялась по сырой Markdown-строке и имела один узкий эталон без допустимых вариантов.
- **Исправление:** перед сравнением удаляются только маркеры Markdown bold; evaluator принимает `корень/корни` и `минеральные вещества/минеральные соли`. Ошибка «слабый» как антоним к «смелый» остаётся отрицательным примером.
- **Статус:** SOURCE FIX COMMITTED / RETEST PENDING. Не считать закрытым до выполнения текущего smoke и ручной проверки transcript.

## E-042 — Ошибочные или неоднозначные SFT seed examples

- **Симптом:** пример `ло_ка` раскрывал ответ в скобках; `моро_` допускал неоднозначность без контекста; исходное `гриб и ягоды` уже было грамматически допустимым, поэтому эталонная замена на `грибы` была неверной.
- **Причина:** недостаточная проверка task leakage, однозначности условия и грамматической корректности исходного предложения.
- **Исправление:** ответ убран из prompt, для `моро_` добавлен контекст «Зимой ударил сильный мороз», для множественного числа задано «три гриб» → «три гриба».
- **Статус:** DATA FIX COMMITTED `1eb209196b591e7ada54659b193fbd3ffbfc02bd`; требуется повторный аудит всего corpus перед расширением SFT набора.

## E-043 — Риск повреждения соседнего кода при текстовой замене блока

- **Симптом:** промежуточная правка A/B блока непреднамеренно удалила закрытие tuple и кейс antonym.
- **Причина:** замена текстового диапазона начиналась внутри tuple и заканчивалась перед mapping block; границы соседних структур были выбраны неверно.
- **Предотвращение:** при правке структурных блоков проверять весь enclosing block, количество кейсов/закрывающих скобок и полный diff до commit; не запускать workflow до статической проверки.
- **Исправление:** четыре диагностических кейса восстановлены; добавлен module-level `import re`. Commits `5ae8bc7d4d828ad592528485e0afdae30c43fb02` и `00cb7594ddf6b47ac77ac009dd741469b1c2e4b8`.
- **Статус:** SOURCE REVIEWED / SYNTAX AND RUNTIME RETEST PENDING.

 
## E-044 — Неподтверждённые объяснения качества языка и риск смешения sampling-параметров

- **Риск:** приписать русские ошибки конкретной доле токенов, «английскому внутреннему мышлению» или высокой temperature без измерений.
- **Почему это опасно:** неизвестная языковая статистика pretraining и неподтверждённая причинная модель могут привести к неверному выбору исправления; несколько одновременно изменённых параметров не позволяют установить, что именно повлияло на результат.
- **Правило:** отличать опубликованные факты, benchmark-сигналы и гипотезы. Не выдавать цифры языкового распределения за факт, если разработчик их не раскрыл.
- **Правило эксперимента:** менять по одному фактору (temperature, prompt, repetition penalty), использовать одинаковые запросы/seed и повторы, сохранять сырые ответы; оценивать орфографию, морфологию, смысл, следование инструкции и семантический дрейф.
- **Repetition penalty:** не считать средством исправления опечаток; не включать в production без отдельного A/B. Штраф за повторение токенов может затронуть повторяемые морфемы и законные слова.
- **Статус:** методологическое правило добавлено; production code unchanged.


## E-045 — Не путать неудачный запуск браузерного инструмента с запуском GitHub Actions

- Риск: после ошибки внешнего браузерного сервиса ошибочно считать, что GitHub workflow был запущен или что упал сам workflow.
- Правило: если автоматизация не стартовала (run not started), не считать это GitHub Actions run; не придумывать run ID, не повторять dispatch вслепую. Проверить Actions list и сообщать точный блокер.
- Правило безопасности: не инициировать оплату внешнего инструмента без явного согласия пользователя. Предпочесть доступный ручной dispatch через GitHub UI.
- Статус: применено 2026-12-04; GitHub Actions run не создан.


## E-046 — Запуск smoke на устаревшем SHA маскирует уже внесённое исправление

- **Симптом:** Local Model Smoke #357 упал с `NameError: DiagnosticChatProvider is not defined`, хотя этот класс присутствует в текущей рабочей ветке.
- **Причина:** workflow выполнялся на SHA `e781c608acee3d08eb3bbd53e051fd0964fc55bd`, тогда как текущий HEAD `f5a7dd35f28e50efcb9e6961ee445b221e26f427` уже содержит диагностический wrapper. Старый run не проверяет новый код.
- **Предотвращение:** перед запуском и перед интерпретацией результата сверять run.head_sha с актуальным branch HEAD; в отчёте всегда указывать оба SHA. Не rerun-ить старый job, если нужно проверить новый commit: rerun сохраняет старый tested SHA.
- **Статус:** SOURCE FIX PRESENT ON CURRENT BRANCH / RETEST PENDING. Не закрывать до нового ручного workflow_dispatch и успешного прохода шага LocalLlamaServerProvider end to end.



## E-047 — workflow_dispatch недоступен для нового workflow-файла только в feature branch

- **Симптом:** новая лаборатория могла быть создана в integration branch, но кнопка Run workflow не появлялась бы или GitHub отклонял бы dispatch.
- **Причина:** GitHub требует, чтобы файл workflow с событием `workflow_dispatch` уже существовал в default branch.
- **Предотвращение:** прежде чем добавлять отдельный ручной workflow, проверить наличие файла на default branch. Не объединять PR #3 только ради кнопки запуска и не добавлять автоматические триггеры.
- **Решение:** использовать существующий путь `.github/workflows/windows-checks.yml`, который уже присутствует в default branch; в рабочей ветке его имя отображения изменено на Ivan AI Learning Lab, а trigger оставлен только `workflow_dispatch`. Пользователь должен выбрать integration branch.
- **Статус:** SOURCE UPDATED / END-TO-END DISPATCH PENDING. Проверить реальный запуск через GitHub после подготовки всех файлов.

## E-048 — повторный package dispatch может отменить активный запуск

- **Риск:** исходный `windows-package.yml` имел `cancel-in-progress: true`; повторный запуск на той же ветке мог отменить уже работающую сборку.
- **Предотвращение:** parent и package workflow должны использовать `cancel-in-progress: false`. Перед dispatch получать активные runs на целевой ветке: тот же SHA переиспользовать, другой SHA блокировать как BLOCKED_ACTIVE_RUN.
- **Решение:** в integration branch `windows-package.yml` изменён на `cancel-in-progress: false`; parent Lab также использует `cancel-in-progress: false`. `tools/learning_lab_dispatch.py` реализует `find_active_run`, повторное использование того же SHA и блокировку другого SHA.
- **Статус:** SOURCE FIX + 25/25 ISOLATED TESTS PASS / GITHUB RUNTIME VERIFICATION PENDING.

## E-049 — обычный real-model GUI smoke не должен запускать grade-three exam

- **Симптом:** `tools/real_model_gui_recording.ps1` сначала формировал технический набор prompts, но затем безусловно заменял его 31-вопросным `grade3_exam_31.json`. Обычный Local Model Smoke тем самым запускал экзамен, который ещё заблокирован до held-out orthography PASS.
- **Предотвращение:** routine Lab должен запускать только технический GUI smoke. Grade-three exam разрешён только после PASS отдельного held-out orthography gate и отдельного явного разрешения.
- **Решение:** добавлен параметр `Scenario`, по умолчанию `technical-smoke`; Local Model Smoke передаёт этот сценарий явно. `grade3-exam` дополнительно требует `IVAN_AI_ORTHOGRAPHY_GATE_PASSED=1` и `IVAN_AI_GRADE3_EXAM_APPROVED=1`. При technical-smoke fixture экзамена не загружается.
- **Статус:** SOURCE UPDATED / STATIC CONTRACT TEST ADDED / POWERSHELL RUNTIME CHECK PENDING.


## E-050 — Явный запрос пользователя «запомни» теряется при ограничении окна истории

- **Симптом:** в Local Model Smoke #359 модель сначала подтвердила кодовое слово «СЕВЕР» и правильно повторила его на следующем ходу, но после длинного диалога на финальный вопрос ответила «Русский язык».
- **Подтверждённая причина:** `OpenAICompatibleChatProvider.complete()` ограничивал локальный запрос 24 сообщениями (одна system-инструкция + 23 conversation messages). При 29 user turns selection сохранял первый и последний user turn и самые новые user turns. Запрос «Запомни ... СЕВЕР» был вторым user turn и исключался до отправки в модель. Сырой GUI diagnostic transcript подтверждает: финальный system prompt содержал только «Отвечай по-русски», а в последнем user prompt не было значения «СЕВЕР». Значит, модель не могла извлечь удалённый факт из входного контекста.
- **Исправление:** в `app/ivan_ai/providers.py` добавлены durable memory anchors для императивных команд `запомни`, `сохрани`, `не забудь`, `remember`, `memorize`, `save this/that/the following`. Следующий assistant acknowledgement также сохраняется. Anchors защищены как при 24-message selection, так и при token-budget pruning. Если обязательные anchors не помещаются, запрос завершается fail-closed ошибкой, а не теряет память незаметно.
- **Регрессии:** добавлены тесты для message-window overflow и token-budget pruning; второй тест требует сохранить и исходную команду, и подтверждение ассистента.
- **Статус:** SOURCE COMMITTED / STATIC SIMULATION PASS / FULL UNIT + REAL QWEN3 RETEST PENDING. Не считать исправление подтверждённым до workflow run на новом SHA и успешного финального recall.
- **Дополнительная граничная регрессия:** при ровно 22 user turns и одном обязательном assistant acknowledgement provider обязан сохранить все 22 user turns и acknowledgement в 23 conversation slots. Selection logic изменена: сначала резервируются mandatory anchors, затем добавляются самые новые user turns. Статическая симуляция — PASS; тест `test_local_message_window_preserves_memory_ack_at_exact_user_turn_limit` добавлен. Полный unittest ещё не запускался.

## E-051 — Проверка ответа по одному ожидаемому токену пропускает ложные объяснения

- **Симптом:** #359 засчитал ответ о завершении войны, потому что в нём присутствовал 1945, хотя пояснение ошибочно утверждало, что капитуляция Германии произошла в марте 1945 года. Также засчитал ответ о 476 годе, хотя имя последнего императора Западной Римской империи было выдумано («Романовилл»).
- **Причина:** текущий GUI evaluator в техническом smoke проверял presence expected regex (год), но не валидировал дополнительные фактические утверждения в объяснении.
- **Предотвращение:** для ответов с пояснениями оценивать каждое ключевое утверждение/сущность и противоречащие факты; либо просить краткий ответ без необязательного пояснения, если проверка рассчитана только на один expected token. Не считать один правильный токен доказательством корректности всего ответа.
- **Статус:** OPEN / EVALUATOR HARDENING REQUIRED. Не менять ожидаемые ответы grade-three exam без отдельного аудита исходного вопроса и эталона.
