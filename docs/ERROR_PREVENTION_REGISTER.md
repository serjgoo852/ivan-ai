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

Последнее исполнение — Ivan AI Learning Lab #892, run `47456778039`, job `145472115634`, tested SHA `972651dbb71ddd4d550003e5a131df6a439a1e16`: **FAILURE** на unit gate. Исправления тестов committed; перед синхронизацией журналов branch/PR HEAD был `a2bf0fd5bfe2c7b038b565409df562af118796a1`; после первой docs-only синхронизации появился `69f4d1cccd351cfe4f16ce44381d6c49e641c479`. Нового run на исправленном code SHA и на текущей ветке нет. Выполнено 305 тестов: 302 PASS, 1 FAIL, 2 ERROR. Setup, dependencies, JS syntax, DXGI probe и Windows host import прошли; дочерние package/GUI/real-model workflows не запускались.

Причина #892: устаревшие tests в `tests/test_main.py` и `tests/test_model_assets.py` ссылались на Qwen3-0.6B/1.7B, хотя действующий контракт `tests/test_model_manifest.py` и production manifest допускают только Qwen3-4B. Test-only исправления committed `811be27d2b7d829b9cd3f22e5276c96004f692a6` и `a39c14962a180c881d406ada8e9ad975f1ac7510`; ретест ещё не выполнен.

PR #3 OPEN/DRAFT/NOT MERGED; base `main`; main не изменён. Все workflows manual-only. Grade-three exam остаётся заблокированным.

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


## E-052 — Использование re без импорта модуля в provider memory-anchor code

- **Симптом:** Local Model Smoke #360 завершился FAILURE на focused provider tests. Из 41 теста 7 завершились ERROR, остальные 34 прошли.
- **Подтверждённая причина:** `OpenAICompatibleChatProvider.complete()` вызывал `re.compile()` для распознавания explicit remember/save commands, но `app/ivan_ai/providers.py` не импортировал стандартный модуль `re`. Полный job log указывает `NameError: name 're' is not defined` на строке 184 во всех семи ошибках.
- **Исправление:** добавлен `import re`; commit `735d065e4315d47e0980ad57c5a0a7c9f887044c`.
- **Предотвращение:** после добавления нового standard-library API проверять imports и запускать focused tests до тяжёлого model workflow. Не полагаться на compileall: он проверяет синтаксис, но не гарантирует, что имя модуля импортировано в runtime.
- **Статус:** FIX COMMITTED / RETEST PENDING. #360 проверял предыдущий SHA `f65ecd1bd7b8da874bbfd1ecae1bcd0a66d58885`; не rerun-ить его для проверки исправления. Требуется новый manual run на актуальном code SHA.


## E-053 — Словарные данные и языковая проверка не должны имитироваться моделью

- **Риск:** модель может уверенно придумать написание, грамматическую форму, ударение или произношение; наличие текстового справочника в репозитории само по себе не означает, что runtime действительно выполнил словарную проверку.
- **Предотвращение:** разделять орфографию, морфологию, пунктуацию, орфоэпию, ударение и фонетику. В runtime использовать явный словарный lookup и post-generation validation. Статусы результата должны различать verified, unverified, not_found и ambiguous.
- **Лицензирование:** не скачивать и не включать в установщик защищённые словари без проверки лицензии и права распространения. Для каждого ресурса сохранять издателя, редакцию/версию, URL, лицензию, дату получения, трансформации и SHA-256.
- **Защита от ложных заявлений:** не писать пользователю «проверено по словарю», если словарный инструмент не был реально вызван. Не считать маленький ручной seed полным или авторитетным словарём.
- **Статус:** SPECIFICATION ADDED / RUNTIME LOOKUP AND VALIDATOR NOT IMPLEMENTED. Новый набор ударений из 7 записей имеет статус seed_unverified и не является нормативной базой.


## E-054 — Диагностический policy prompt нельзя путать с production-интеграцией или словарным lookup

- **Риск:** улучшение A/B варианта, который получает текстовую инструкцию и выдержку из справочника, можно ошибочно принять за постоянное изменение знаний модели или за реальную проверку по словарю.
- **Предотвращение:** явно маркировать вариант как diagnostic-only; сохранять baseline и сравнивать одинаковые prompts/повторы. Не менять production Bridge prompt, sampling или model settings на основании одного A/B результата.
- **Ограничение:** передаваемый текст справочника — контекстная подсказка, а не машинный словарный lookup. Ударения из seed со статусом `seed_unverified` не использовать как подтверждённые нормы.
- **Статус:** diagnostic A/B code committed (`2aedb2ce69678ea7e37acf07d446d902abea0eb1)); contract tests committed (`8f961880a748f1186aef516bcc5b16fbe32f5a6f`); test execution and real-Qwen3 A/B PENDING.


## E-055 — Не менять контракт model catalog без сверки с действующим решением

- **Симптом:** Learning Lab #891 (run `47455369077`, job `145467367166`, artifact `15904825668`, tested SHA `b855b650d378716a4c919823ec3941a363a21e7a`) остановился на единственном unit failure: `test_qwen3_4b_is_the_only_candidate` (305 tests: 304 PASS, 1 FAIL, 0 ERROR).
- **Подтверждённая причина:** code fix #890 добавил Qwen3-0.6B/1.7B в `MODEL_CANDIDATES`, не сверив изменения с явным контрактом в `tests/test_model_manifest.py`, где каталог намеренно ограничен только Qwen3-4B. Старые assertions в соседних тестах были приняты за доказательство поддержки этих моделей без проверки их актуальности.
- **Предотвращение:** перед изменением каталога читать module docstring, manifest, все contract tests, saved-selection tests и актуальные проектные решения. Если код и тесты расходятся, сначала определить authoritative contract; не подгонять тест под новую реализацию и не восстанавливать модели по остаточным assertions без подтверждения.
- **Исправление:** `app/ivan_ai/model_manifest.py` возвращён к единственному кандидату Qwen3-4B; commit `ce4b828f97cbbab9863532e2e6b0720325d199c5`. Сопутствующие memory/provider исправления #890 сохранены.
- **Статус:** SOURCE FIX COMMITTED / NEW LEARNING LAB RETEST PENDING. #891 — исторический запуск на старом SHA; не rerun-ить.


## E-056 — Устаревшие тестовые ссылки на снятые model catalog candidates
- **Симптом:** Learning Lab #892 (run `47456778039`, job `145472115634`, artifact `15904619191`, SHA `972651dbb71ddd4d550003e5a131df6a439a1e16`) упал на unit gate: 305 tests, 302 PASS, 1 FAIL, 2 ERROR.
- **Подтверждённая причина:** `tests/test_model_manifest.py` явно закрепляет единственный candidate `qwen3-4b-q4_k_m`; production `model_manifest.py` этому соответствует. Но `tests/test_main.py` использовал старый `qwen3-0.6b-q4_0` в saved-selection fixtures, а `tests/test_model_assets.py` требовал metadata для 0.6B/1.7B. Один тест runtime-missing также не доходил до ожидаемой ветки, потому что сохранённый ID уже был неизвестным.
- **Ошибка процесса:** после изменения каталога не был выполнен поиск всех тестовых ссылок на старые IDs; локально согласованный manifest был ошибочно принят за достаточную проверку.
- **Предотвращение:** при изменении model catalog сверять module docstring, authoritative manifest contract, saved-selection tests, asset metadata tests и полный поиск по всем `tests/` файлам. Проверять порядок ошибок: тест должен достигать именно ту ветку, которую заявляет его имя/assertion. Не возвращать снятые модели только ради устаревших тестов.
- **Исправление:** только test fixtures/assertions обновлены под Qwen3-4B в commits `811be27d2b7d829b9cd3f22e5276c96004f692a6` и `a39c14962a180c881d406ada8e9ad975f1ac7510`. Production model catalog не менялся. **SOURCE FIX COMMITTED / RETEST PENDING**.


## E-057 — Устаревший HEAD в верхних метаданных журналов
- **Симптом:** Notebook/Work Log могут показывать последний code commit как branch HEAD, хотя после него уже добавлены docs-only commits; в результате следующий тест можно запустить не на фактическом PR head, а старые сведения принять за актуальные.
- **Подтверждение:** после test-only commit `a39c14962a180c881d406ada8e9ad975f1ac7510` branch продвинулся до `a2bf0fd5bfe2c7b038b565409df562af118796a1` через docs-only commits. #892 проверял SHA `972651dbb71ddd4d550003e5a131df6a439a1e16`, не текущий HEAD.
- **Предотвращение:** перед каждым workflow dispatch читать branch ref и PR head из GitHub; после каждого docs commit повторно читать branch ref; в summary отдельно указывать tested SHA и current HEAD. Не делать вывод о проверке текущего кода по последнему run без сравнения SHA.
- **Статус:** журнал обновлён; запуск на текущем HEAD PENDING. GitHub connector в текущем сеансе не предоставляет workflow_dispatch action.


## Исправление метаданных после сверки последнего диалога — 2026-12-05

- Пользователь уточнил, что приведённый в текущем чате разбор #892 — последний ответ предыдущего рабочего чата. Это подтверждает контекст контрольной точки 0244: архив run #892 уже разбирался; пользовательскому отчёту соответствует аудит всех 18 Python test files и test-only fixes. Не повторять архивный forensic review без новых доказательств.
- Исправления находятся в `tests/test_main.py` и `tests/test_model_assets.py`; read-back подтвердил Qwen3-4B ID/filename и единственный candidate `qwen3-4b-q4_k_m`. Старые IDs отсутствуют в активных assertions, symlink-security fixture также обновлён. Production manifest/runtime/model не менялись.
- Ретест после исправлений всё ещё PENDING. Run #892 проверял старый SHA `972651dbb71ddd4d550003e5a131df6a439a1e16`; его нельзя считать проверкой исправлений. Новый workflow run на текущем code state не найден.
- При восстановлении контекста ассистент создал два docs-only commits: `69f4d1cccd351cfe4f16ce44381d6c49e641c479` и `33b37c014e7f6c480104e06a6450f872010b6b95`. Второй — фактический branch HEAD на момент этой записи; production/test code ими не менялся. PR #3 остаётся OPEN / DRAFT / NOT MERGED.
- Workflow `windows-checks.yml` использует `workflow_dispatch`. В доступных GitHub tools нет dispatch action; новый запуск из этого сеанса не выполнен. Не заявлять, что тест запущен. Следующее действие — запустить один manual Learning Lab на свежем branch HEAD через GitHub Actions UI; unit gate первым, child workflows только после PASS.
- Последняя запись предыдущего чата дополнительно подтверждает, что уже просмотрены архив и expected test results. Не повторять это расследование, если следующий run не покажет новые симптомы.
- PRIZORA, Android и ASUS не затрагивались. PR #3 не merge.

## E-058 — Повторный запуск workflow на старом tested SHA вместо проверки исправленного кода
- **Симптом:** исправление внесено, но очередной красный run снова показывает прежнюю ошибку; команда считает, что код не изменился или GitHub вернул старый кэш.
- **Подтверждённый механизм:** GitHub Actions checkout фиксирует commit SHA, указанный в run. **Re-run jobs** повторяет тот же SHA. В истории проекта #357 (`e781c608...`), #360 (`f65ecd1...`) и #892 (`972651db...`) были запущены до соответствующих исправлений; #359 также проверял код до memory-anchor fix.
- **Предотвращение:** перед анализом любого run сверять `head_sha` run с текущим branch ref и commit, содержащим fix. Для проверки нового кода запускать новый **Run workflow** на актуальной ветке; не считать Re-run доказательством исправления. В отчёте всегда писать отдельно tested SHA и current HEAD.
- **Статус:** процессная причина установлена; исправления присутствуют в текущей ветке, но общий ретест на HEAD `b823a4e7...` PENDING.

## E-059 — Русская инструкция и seed ошибочно воспринимаются как подключённый словарь/корректор
- **Симптом:** ожидается, что Иван сверяется со справочником и автоматически исправляет орфографию, но реальные ответы модели продолжают содержать ошибки.
- **Подтверждение:** `RUSSIAN_LANGUAGE_SYSTEM_INSTRUCTION.md` имеет статус SPECIFICATION ONLY / NOT WIRED INTO PRODUCTION; `data/dictionaries/README.md` описывает контракт будущего импорта и подтверждает отсутствие полного словаря; 7 pronunciation seed entries имеют `seed_unverified`; 24 training examples — только seed, SFT не выполнялся. `tools/local_provider_smoke.py` использует документ только в диагностическом A/B, а production `IvanBridge` его не загружает.
- **Предотвращение:** не называть документы/seed установленным словарём или корректором. Перед production claim должны существовать проверяемый runtime lookup, provenance/license/hash, schema validation, unit tests на known/unknown/ambiguous outcomes, post-generation checker и real-Qwen A/B с semantic-preservation gates.
- **Статус:** GAP CONFIRMED / IMPLEMENTATION NOT STARTED. Не менять модельные веса и не включать grade-three exam до отдельного held-out orthography PASS.


## E-060 — Перегрузка пользователя многословными отчётами
- **Симптом:** вместо краткого результата ассистент выдаёт длинные пересказы, статусы и объяснения очевидного; это затягивает работу и раздражает пользователя.
- **Предотвращение:** формат каждого отчёта: проверено → факт/изменение → результат → следующий шаг (если нужен). Убирать вступления, повторы и неподтверждённые рассуждения. Детали — только по запросу.
- **Статус:** правило принято 2026-12-05; обязательно для дальнейшей работы.


## E-061 — Изменения без полного preflight и проверки влияния
- **Симптом:** правка создаётся по отдельному описанию/тесту без проверки полного production-пути, связанных контрактов и побочных эффектов; затем обнаруживается, что функция фактически не работает или ломает соседнее поведение.
- **Предотвращение:** обязательный цикл exact-HEAD read → root cause/impact analysis → минимальная production-правка → полный diff review → позитивные/негативные/граничные/регрессионные проверки → GitHub read-back. Проверять, что новая инструкция/ресурс реально подключены в runtime. Не ослаблять тесты ради PASS. При неполных данных остановиться.
- **Статус:** обязательное правило принято по прямому требованию пользователя 2026-12-05; применять перед каждой правкой.



## E-062 — Непроверенный словарь/движок или отсутствие production output validation
- **Симптом:** русская policy существует только в документации/диагностическом A/B; production bridge возвращает сырой ответ модели. Выбор dictionary/engine без проверки происхождения, лицензии, формата и packaging создаёт ложную уверенность или ломает offline installer.
- **Предотвращение:** проверить весь bridge→provider→output path; закрепить upstream commit и SHA-256; проверить лицензию самого словаря и движка; прогнать compatibility и false-positive suites; включить ресурсы в PyInstaller/installer и проверить offline startup; только после этого включать validator в production.
- **Статус:** gap confirmed на HEAD `c440e8e`; candidate evaluation in progress, production implementation not started.


## E-063 — Словарь не обнаруживает нормативное слово, неверное по смыслу
- **Симптом:** слово написано нормативно, но выбрано вместо другого слова, подходящего контексту (например, «семя» вместо «семья»). Простая проверка наличия слова в словаре пропускает такую ошибку.
- **Предотвращение:** разделять орфографическую проверку словоформ и контекстную проверку лексического выбора/согласования/смысла. Добавлять контекстные минимальные пары и negative controls. Не заменять нормативное слово без контекстного доказательства.
- **Статус:** обязательное архитектурное требование; реализация не начата.


## E-064 — Диагностическая языковая политика превышает контекст модели

- **Симптом:** Russian A/B `reference_policy_temp_0` отклоняет все 8 вызовов до inference с сообщением о том, что system instructions/facts/latest message не помещаются в context.
- **Подтверждённая причина:** `tools/local_provider_smoke.py::_load_russian_language_policy()` склеивает полную секцию model instruction и первые две секции `RUSSIAN_LANGUAGE_REFERENCE.md`; артефакт #361 записал system prompt длиной 4,809 символов. Loader ошибочно называет этот фрагмент concise. Baseline и short self-check варианты в том же прогоне не имели этой проблемы.
- **Предотвращение:** не загружать целые спецификации в prompt; использовать короткую curated policy с явным лимитом; измерять точное число токенов через штатный tokenizer endpoint до inference; unit/contract test обязан доказать, что политика укладывается в input budget и сохраняет fail-closed поведение при превышении. Этот A/B — prompt-only experiment, не dictionary lookup.
- **Статус:** ROOT CAUSE CONFIRMED / DIAGNOSTIC FIX COMMITTED IN THIS CHANGE / UNIT + REAL-QWEN RETEST PENDING. Production prompt не менялся.

## E-065 — GUI Recording keyboard-submit path не вызывает Bridge

- **Симптом:** Windows GUI Recording #289 (run `47460920226`), job `145485980514`, после 15 ожиданий не обнаружил `IvanBridge.chat invoked`; workflow завершился сообщением `Keyboard navigation did not submit the chat form to IvanBridge.`
- **Подтверждённая причина:** ui/app.js вызывает input.focus() после инициализации. Workflow #289 ошибочно считал, что focus находится на document body, и отправлял шесть Tab до ввода; focus уходил с textarea. Последующие Tab+Enter не могли отправить исходное сообщение.
- **Исправление:** workflow harness теперь использует уже установленный focus composer, печатает напрямую и затем отправляет два Tab к Attach/Send. Production UI и bridge не менялись.
- **Предотвращение:** GUI test должен синхронизировать начальное состояние с реальным focus-контрактом приложения; при keyboard tests проверять focus path до отправки и подтверждать IvanBridge.chat invoked. Не использовать устаревшие предположения о tab order.
- **Статус:** ROOT CAUSE CONFIRMED / HARNESS FIX COMMITTED / RETEST PENDING.



## E-066 — Полные спецификации не должны попадать в диагностический system prompt

- **Симптом:** #361 reference-policy A/B превысил контекст из-за 4,809-символьного prompt; все 8 вызовов были корректно отклонены fail-closed до inference.
- **Исправление:** отдельная короткая секция diagnostic A/B с лимитом 1,200 символов; loader читает только её, не склеивает полные документы. Transcript показывает размер policy и параметры context budget.
- **Контроль:** unit test на лимит и обязательные правила; реальный token preflight остаётся обязательным через штатный llama-server endpoint. Не ослаблять provider guard.
- **Статус:** CODE/TEST CHANGE COMMITTED IN CURRENT CHANGESET; UNIT + REAL-QWEN RETEST PENDING. Production path не затронут.


## Статическая read-back проверка changeset — 2026-12-05

- На exact HEAD 83373f451f3bb3692130eb599bc6c62bf2e34bd1 повторно прочитаны изменённые smoke loader, test contract, diagnostic policy и GUI workflow.
- Извлечённая diagnostic A/B policy = 820 символов (лимит 1,200); содержит обязательные правила жи–ши, пунктуации, ударения и запрет заявлять о словарной проверке без lookup.
- Loader читает только отдельную bounded section и содержит fail-fast проверку лимита; unit test закрепляет ≤1,200 символов и ключевые правила.
- GUI workflow больше не отправляет шесть Tab перед вводом; использует startup focus composer и два Tab после ввода. Trigger остаётся только workflow_dispatch.
- На этом SHA workflow runs отсутствуют (0). Это только статическая read-back проверка; unit tests, GUI Recording, Local Model Smoke и новый Learning Lab ещё не запускались.
- Никаких дополнительных production изменений нет. PR #3 остаётся OPEN / DRAFT / NOT MERGED.



## E-067 — Проектная языковая инструкция ошибочно воспринимается как production-интеграция

- **Симптом:** в репозитории есть подробная русская инструкция и диагностический A/B loader, но это создаёт риск утверждать, что рабочий чат уже использует эти правила.
- **Подтверждённая причина:** `docs/RUSSIAN_LANGUAGE_SYSTEM_INSTRUCTION.md` помечен SPECIFICATION ONLY / NOT WIRED INTO PRODUCTION; обычный production path формирует только краткую language instruction. `IvanBridge.chat()` возвращает сырой provider answer без post-generation checker.
- **Предотвращение:** проверять wiring по фактическому call path и runtime invocation, а не по наличию документа/теста. До интеграции и real-Qwen A/B прямо писать «не подключено».
- **Статус:** ROOT CAUSE CONFIRMED / DOCUMENTATION + TEST PLAN UPDATED / PRODUCTION FIX NOT IMPLEMENTED.

## E-068 — Небольшой pronunciation seed нельзя выдавать за орфографический словарь

- **Симптом:** папка `data/dictionaries/` может выглядеть как готовый словарь, хотя содержит только README и 7 ручных pronunciation records.
- **Причина:** смешение словарного data contract и seed-данных; записи имеют статус `seed_unverified`, нет Hunspell `.aff/.dic`.
- **Предотвращение:** проверять directory contents, source revision, license, checksum, parser compatibility и runtime lookup. Не объявлять dictionary ready по JSONL parse.
- **Статус:** GAP CONFIRMED / NO DICTIONARY BUNDLED.

## E-069 — Hunspell spelling lookup не решает контекстные лексические ошибки

- **Симптом:** орфографически валидное слово может быть неверным по смыслу (например, `семя` вместо `семья`).
- **Причина:** dictionary lookup отвечает на вопрос «допустима ли форма», но не всегда «подходит ли это слово в данном предложении».
- **Предотвращение:** разделять spellcheck, morphology и semantic/context validation; не заменять valid words автоматически по близости написания. В тестах держать контекстные пары и negative controls.
- **Статус:** ARCHITECTURE REQUIREMENT RECORDED / CONTEXT VALIDATOR NOT IMPLEMENTED.

## E-070 — Нельзя принимать dependency по противоречивым license metadata

- **Симптом:** Spylls upstream README/LICENSE указывает MPL-2.0, а `setup.py` содержит MIT classifier.
- **Причина:** метаданные публикации расходятся с фактическим upstream license file.
- **Предотвращение:** pin exact source commit, inspect LICENSE and bundled data provenance, preserve notices; не использовать PyPI classifier как единственный источник лицензии.
- **Статус:** SOURCE AUDIT RECORDED / DEPENDENCY NOT ADDED.



## E-054 — Русский ответ нельзя отправлять без production dictionary gate

- Риск: справочник/инструкция существует в docs или диагностическом A/B, но production `IvanBridge.chat()` возвращает исходный ответ модели без проверки.
- Обязательное требование: для каждого русского ответа production Bridge добавляет языковую/орфографическую policy, выполняет реальный runtime lookup по pinned Hunspell dictionary до возврата текста, применяет только однозначные подтверждённые исправления, а неразрешённые слова отправляет на ограниченную repair-попытку; если они остаются — fail closed.
- Словарь и parser должны быть включены в Windows installer; build обязан проверять pinned upstream revision, Git blob IDs, лицензии и наличие обоих файлов в PyInstaller bundle.
- Unit tests обязаны проверять известные опечатки, валидные словоформы, имена/заимствования, неоднозначные варианты, пропуски букв, mixed-script tokens, отсутствие словаря, вызов checker из Bridge и запрет отправки после неудачной проверки.
- Ограничение: spellchecker не является grammar/semantic checker; контекстные омонимы и валидные, но неверно употреблённые слова требуют отдельного тестируемого слоя. Не объявлять абсолютную безошибочность.
- Статус: source-level wiring закоммичен; реальные Windows/Spylls/LibreOffice/Qwen tests PENDING. Не считать задачу закрытой до PASS на packaged build.


### Дополнение к контрольной точке 0248 — последняя read-back и локальный изолированный тест

- Последний code HEAD после правок policy, fake-dictionary fixture и parser smoke steps: `047b44ec0bb99312df16362b5ec8803e42cbfeff`. Последний изменённый тестовый fixture commit: `788dc946d6791ccea9684c86d3b55653006ed440`; parser smoke добавлен в package workflow `2d3e345d8c1ada3d1b1d307aba1714d1c7f7c9bd` и real GUI script `d9e481b363a3f84175098a427d8fa4983714f883`.
- Политика дополнена контекстными парами `семя/семья`, `плод/плот`, `лук/люк`; это модельная инструкция, а не независимый детерминированный semantic checker.
- Изолированная локальная проверка копии checker: `py_compile` PASS; fake-dictionary probe PASS для пяти однозначных исправлений, валидных пар `семя/семья`, сохранения имени `Серёга` и латинских токенов, fail-closed для неоднозначного `гра`. Это не execution репозитория и не реальная проверка Spylls.
- Windows Package и real-model GUI workflow теперь перед сборкой запускают parser smoke: Spylls должен загрузить реальные pinned `.aff/.dic` и подтвердить семь словоформ; затем PyInstaller должен содержать оба словаря и license notices.
- GitHub Actions для нового HEAD по-прежнему не запускались; workflow dispatch недоступен через используемый connector. Реальный parser compatibility и весь Windows suite остаются PENDING.


### Дополнение — short Russian turns не обходят proofreading gate

- Исправлен язык-detector: кириллический текст классифицируется до короткофразового fallback, поэтому короткие сообщения `Да`, `Нет`, `Я` тоже выбирают русский policy, а не наследуют язык старой переписки.
- Добавлены unit assertions для `Да` и `Нет` в `tests/test_russian_orthography.py`.
- Code commits: `59f1828127ce733babdff06ef6878d60c15603d8`; test commit: `ec7c760e4aa4cbc69595f08cdbbf731420cb8547`.
- Последний code/test SHA: `ec7c760e4aa4cbc69595f08cdbbf731420cb8547`. Runtime/Windows/real-model checks всё ещё PENDING; никаких пользовательских тестов пока не запускать.


## E-071 — Sentence-initial proper names could block Russian responses

- **Симптом:** неизвестное слово с заглавной буквы в начале предложения не считалось именем и попадало в unresolved; например, обычное начало ответа с именем могло быть заблокировано.
- **Причина:** прежняя эвристика сохраняла capitalized unknown tokens только не в начале предложения; sentence-initial path переходил к проверке suggestions и unresolved.
- **Исправление:** проверять lowercase форму capitalized token; исправлять только одну словарно подтверждённую опечатку; неизвестные capitalized tokens сохранять как возможные имена. Добавлены regression tests на «Сонце» → «Солнце», «Солнце» и «Серёга».
- **Ограничение:** это компромисс между именами и неизвестными словами; неизвестная capitalized typo без однозначной подсказки может сохраниться. Нельзя обещать стопроцентную орфографическую полноту только Hunspell.
- **Статус:** SOURCE FIX + REGRESSION TEST COMMITTED; GitHub Actions #362/#337 running/pending; реальный parser и packaged Qwen3 checks pending.

## E-072 — неверный вызов Spylls Dictionary.from_files

- **Симптом:** реальные Hunspell parser smoke и все IvanBridge сценарии, требующие русского словаря, завершались отказом; Qwen3 arithmetic через provider проходил, но Bridge возвращал fail-closed.
- **Причина:** `Dictionary.from_files()` в закреплённой версии Spylls принимает один путь-основу без расширения. Код передавал два аргумента — `.aff` и `.dic`, вызывая TypeError.
- **Исправление:** передавать `str(dic.with_suffix(""))`; Spylls сам открывает пару файлов. Добавлен тест, который фиксирует контракт: factory получает ровно один stem path.
- **Проверка:** старые Actions #362/#337 подтвердили точную ошибку; новый fix/test SHA `558e3020219074c54663549109e91c7d8a16dfdc` автоматически запустил новые Actions `47475874911` и `47475874893`.
- **Защита от повтора:** реальный parser smoke обязателен до Windows packaging; IvanBridge/Qwen3 проверки должны выполняться только после загрузки реального словаря. Не считать fake dictionary tests достаточным доказательством.
- **Статус:** SOURCE FIX + REGRESSION TEST COMMITTED; повторные Actions PENDING.

## E-073 — CI regression: loader assignment случайно закомментирован

- **Симптом:** после изменения API Spylls unit suite завершился 7 ERROR; checker возвращал `None` вместо объекта словаря.
- **Причина:** при программной записи исходника `\\n` попали в комментарий как буквальные символы, вследствие чего строка присваивания оказалась продолжением комментария.
- **Исправление:** отдельный commit `d453589fe34dacec1b48aec3b3676aab143454b1` восстановил реальные переводы строк и исполняемую строку присваивания.
- **Защита:** после каждого изменения исходника читать back точный файл и ждать unit CI; нельзя считать успешным только commit или статический diff.
- **Статус:** FIX COMMITTED; новые CI `47476020400` / `47476020391` IN_PROGRESS.

### Дополнение к контрольной точке 0250 — CI поймал две независимые причины, 2026-12-05

- Run #365 / ID `47476020400` завершился FAILURE: Qwen3-4B model/hash/metadata, пять низкоуровневых instruction probes и локальный HTTP API прошли; затем все три IvanBridge пробы получили fail-closed. Диагностический artifact `ivan-local-model-smoke-test` прочитан: все девять отказов связаны с обязательной проверкой словаря.
- Root cause подтверждён read-back: `IvanBridge` ищет словарь в `APP_ROOT/data/dictionaries`, но Local Model Smoke workflow вообще не скачивал и не устанавливал `ru_RU.aff/.dic`. Поэтому Bridge был заведомо без словаря, несмотря на отдельный package workflow.
- Run #340 / ID `47476020391` завершился FAILURE на Windows parser smoke: pinned dictionary blob hashes совпали; Spylls дошёл до проверки слов, но stdout runner был CP1252 и упал при печати кириллицы (`UnicodeEncodeError`). Это проблема кодировки консоли, не доказательство ошибки парсера.
- Исправлены workflow: Local Model Smoke теперь устанавливает pinned runtime requirements, скачивает тот же закреплённый LibreOffice `.aff/.dic`, сверяет Git blob IDs и запускает реальный parser smoke до Bridge тестов. Windows Package задаёт `PYTHONIOENCODING=utf-8` перед parser smoke.
- Commits: local smoke workflow `bf4d589ff4a3fcdff1c528b0cb0f9f23a1dba22f`; Windows UTF-8 fix `660d25e5a563fa3671f3a0c399a3a57775cdf0b5`. Read-back подтвердил оба изменения.
- Новые корректные прогоны на последнем workflow commit: Local Model Smoke ID `47477024750` (#367) и Windows Package ID `47477024794` (#342). На момент записи оба PENDING; более ранние промежуточные runs #366/#341 не считать окончательной проверкой.
- Пользовательская сборка NOT READY. Ждём PASS реального Spylls parser, всех IvanBridge/Qwen3 проверок, GUI recording и Windows installer/install/uninstall. PR #3 остаётся OPEN/DRAFT; main не менялся.

### 2026-12-05 — защита от бесконечного цикла исправлений одной модели

- **Риск:** продолжать многократно исправлять обвязку/инструкции вокруг модели, которая стабильно не достигает требуемого качества русского языка, теряя время и повторяя одни и те же неудачные проверки.
- **Правило:** завершить текущий корректный цикл Qwen3-4B. Если после устранения подтверждённых причин модель повторно не проходит строгий held-out набор реальных русскоязычных диалогов, остановить дальнейшее бесконечное «дотягивание» этой модели и перейти к сравнительному тестированию альтернатив.
- **Кандидаты:** T-lite-it-2.1, QVikhr-3-4B; дополнительно GigaChat 3.1 Lightning.
- **Контроль:** одинаковые тестовые prompts, одинаковые условия и scoring по орфографии, грамматике, окончаниям, буквенным ошибкам, пунктуации, контекстному выбору слов, сохранению фактов и instruction-following; отдельно измерять CPU/RAM и проверять совместимость с локальным inference engine.
- **Защита от ложного решения:** не менять модель по одному неудачному workflow или из-за ошибки инфраструктуры/словаря. Сначала установить root cause и отделить сбой модели от сбоя runtime, checker, тестового harness или CI.
- **Обязательное условие:** словарь и независимая постгенерационная проверка остаются обязательными независимо от модели. Не обещать абсолютную безошибочность.
- **Статус:** решение пользователя зафиксировано; текущий прогон Qwen3-4B не отменять и не объявлять проваленным до завершения.


### Дополнение к контрольной точке 0250 — восстановление контекста и актуальная CI-сверка, 2026-12-05

- По запросу пользователя заново прочитаны четыре рабочих документа на ветке `integration/pr1-plus-ci-diagnostics`: PROJECT_NOTEBOOK, WORK_LOG, ERROR_PREVENTION_REGISTER, CONVERSATION_LOG. Проверены branch ref, PR #3, последние commits, workflow runs, job steps и package artifacts.
- Фактический branch/PR HEAD: `fa3d1d8e94f2ae49a3d1b00b7dfc3b764fe8641b`; PR #3 OPEN / DRAFT / NOT MERGED, base `e1d91a4db563a71ade87758d878324ca0b9995c2`. Main не менялся.
- Кодовый changeset, реально проверяемый последними workflow, — `660d25e5a563fa3671f3a0c399a3a57775cdf0b5`. Все commits от него до текущего HEAD `fa3d1d8` — docs-only; production/test code не менялся. Следовательно, CI-результаты на 660d25 применимы к текущему коду, но не означают, что проверена документация как часть runtime.
- Windows Package #342 / run `47477024794` на SHA `660d25e` — SUCCESS. Все шаги пройдены: pinned dictionary/blob/license verification, Spylls parser smoke, Windows app folder, llama.cpp CPU server, DXGI probe, Inno Setup installer, clean-user install/uninstall. Артефакты: installer ID `15914996502` (32,589,925 bytes), app folder ID `15915040959` (41,416,430 bytes).
- Самый новый Local Model Smoke #367 / run `47477024750` на том же SHA — PENDING, GitHub пока не создал job. Более ранний #366 / run `47477022839` на SHA `bf4d589` — IN_PROGRESS; его job прошёл setup, provision pinned dictionary, orthography contract tests, llama.cpp build, Qwen3-4B metadata/inference, HTTP/auth/shutdown; сейчас выполняется LocalLlamaServerProvider E2E, GUI/recording steps ещё не начались. #366 — старый SHA без UTF-8 fix; не считать его заменой #367.
- Предыдущий package #341 на SHA `bf4d589` — FAILURE; более ранние failures #339/#340/#365 также не считать текущим PASS. Причины зафиксированы выше: CP1252 stdout и отсутствие словаря в Local Model Smoke, а также API/форматирование loader failures на более ранних SHA.
- Следующий шаг: дождаться старта/результата #367 и получить полный Local Model Smoke PASS, включая real IvanBridge + packaged Qwen3-4B GUI orthography dialogue, видеозапись и отчет. Проверить jobs/logs/artifacts, а не только общий conclusion. Если #367 застрянет, диагностировать queue/concurrency по фактическому run state; не запускать дубликат и не rerun старые SHA.
- Пользовательская сборка ещё NOT READY: Windows Package PASS — необходимый, но недостаточный gate; Local Model Smoke #367 и real GUI/answer gate ещё не завершены. PR #3 не мержить. PRIZORA, Android и ASUS не затрагивались.

## E-074 — Нельзя переносить статус старого CI на текущий HEAD

- Симптом: заметки о checkpoint могут называть workflow pending, когда он уже завершился, либо CI для более раннего SHA ошибочно воспринимается как проверка текущего кода.
- Предотвращение: каждый раз сверять точный branch HEAD и PR head, затем run.head_sha, run.status/conclusion, jobs и шаги. Docs-only commits можно признать не меняющими runtime code только после проверки commit chain; CI PASS на предыдущем code SHA не распространять на иной code SHA без compare.
- Отдельно различать Windows Package PASS и Local Model Smoke/real GUI PASS. Не выдавать сборку до всех обязательных gate.
- Статус: RULE RECORDED; текущий #342 PASS, #367 PENDING, полный real-model gate не пройден.


### Дополнение — причина очереди Local Model Smoke установлена, 2026-12-05

- Проверена настройка workflow: concurrency group `ivan-ai-local-model-smoke-test`, `cancel-in-progress: false`. Поэтому новый run #367 / `47477024750` ожидает освобождения группы, пока более ранний #366 / `47477022839` выполняется; это штатная сериализация, а не повод запускать дубликат.
- На #366 активен единственный job; уже завершены setup, pinned dictionary provisioning/parser smoke, orthography contract tests, llama.cpp build, Qwen3-4B metadata/inference и HTTP/auth/shutdown. В момент проверки выполнялся LocalLlamaServerProvider E2E; GUI/recording и final report ещё pending.
- #366 собран на `bf4d589` без UTF-8 console fix. Его результаты полезны для диагностики, но финальным принимается #367 на `660d25e`, где UTF-8 fix присутствует. Не отменять и не перезапускать эти runs.
- После освобождения concurrency group GitHub должен начать #367 автоматически. Следующий контроль — run #367 jobs/steps/logs/artifacts и реальный 22-turn GUI answer gate.

## E-075 — Workflow concurrency queue нельзя принимать за зависший тест

- **Симптом:** новый workflow run остаётся pending без jobs, хотя его commit уже запушен.
- **Причина:** у workflow задан общий concurrency group и `cancel-in-progress: false`; предыдущий run удерживает группу до завершения.
- **Предотвращение:** проверить concurrency config и jobs активного run. Не запускать повторный workflow, пока queued run должен стартовать автоматически.
- **Статус:** ROOT CAUSE CONFIRMED; #367 queued behind #366.


## E-076 — Требование к фоновому GitHub Watcher и безопасному контролю

- Риск: зависеть от ручных запросов пользователя, пропускать завершение CI или ошибочно считать queued run зависшим; фоновый агент может случайно повторить/отменить workflow либо раскрыть токен.
- Предотвращение: реализовать отдельный GitHub Watcher. Предпочитать webhook/event-driven; polling использовать как fallback с backoff и соблюдением rate limits. Сохранять checkpoint и дедуплицировать события. Сверять repo/branch/HEAD/run SHA, status/conclusion, jobs, steps, logs и artifacts. Учитывать concurrency groups.
- Безопасность: read-only permissions по умолчанию; секреты — только в защищённом хранилище ОС; rerun/cancel/push/merge/write запрещены без отдельного явного согласия пользователя.
- Тестирование: подпись webhook, повторные/потерянные события, рестарт, offline/reconnect, rate limits, queued без jobs, разные SHA, failure logs, notification deduplication и проверка отсутствия write side effects.
- Статус: APPROVED / PLANNED; реализация не начата.


## E-077 — UTF-8 env из одного PowerShell step не наследуется соседним workflow step/script

- **Симптом:** packaged GUI parser smoke на Windows runner падает с `UnicodeEncodeError: 'charmap' codec can't encode characters` при печати русских слов, хотя pinned `.aff/.dic` файлы скачаны и их Git blob hashes совпадают.
- **Root cause:** `PYTHONIOENCODING=utf-8`, заданный в одном PowerShell процессе workflow, не гарантирует настройку отдельного PowerShell процесса, который позднее исполняет `tools/real_model_gui_recording.ps1`. Внутри этого script Python наследовал CP1252 stdout/stderr.
- **Исправление:** задавать `PYTHONIOENCODING=utf-8` и `PYTHONUTF8=1` внутри самого script до любого запуска Python; дополнительно запускать чувствительный к кодировке smoke как `python -X utf8 -c ...`.
- **Предотвращение:** конфигурацию окружения задавать в том же процессе/скрипте, где запускается дочерняя программа. Проверять stdout и stderr на кириллице, а не только успешное чтение файлов. После commit делать read-back и подтверждать CI на новом SHA.
- **Статус:** FIX COMMITTED + READ-BACK VERIFIED в `0a5905b231d4e44741602815efdbe38dc9bba378`; новый Local Model Smoke ожидает проверки. Не считать #367 на старом SHA валидацией этого исправления.



## E-078 — Ассистент исправляет симптомы, не проверив собственную архитектуру и первопричину

- **Риск/симптом:** повторяющиеся ошибки Ивана и бесконечные циклы исправлений/тестирования; отдельные симптомы меняются, но системная причина остаётся. Пользователь справедливо указывает, что дефект может находиться в алгоритмах и интеграции, спроектированных ассистентом, а не в самой модели.
- **Обязательное предотвращение для ассистента:** сначала проверить полный pipeline (вход → intent/language routing → context/memory → prompt → provider/runtime → generation → post-processing/checkers → output). Не обвинять модель до проверки собственного кода и решений.
- **Root cause discipline:** формулировать гипотезу и подтверждать её кодом, логами и воспроизводимым тестом. Не вносить случайные изменения ради зелёного теста. Разделять model, architecture, memory/context, runtime/provider, checker, harness, CI/environment и packaging failures.
- **Regression discipline:** каждую подтверждённую причину закреплять автоматическим тестом; проверять связанные контракты и прежние успешные сценарии; применять минимальный diff.
- **Evidence discipline:** после изменений делать read-back; сверять точный branch HEAD/commit SHA; изучать шаги, логи и артефакты. Commit или package PASS сами по себе не доказывают качество модели или готовность пользовательской установки.
- **Test discipline:** не дублировать активные прогоны и не повторять тест без конкретной диагностической цели; не cancel/rerun без необходимости и разрешения. Не путать инфраструктурный сбой с дефектом модели.
- **Continuity discipline:** в начале каждого нового чата читать актуальные четыре журнала, проверять текущий HEAD/checkpoint и последние результаты; не опираться на старые checkpoint и не повторять выполненное.
- **User burden:** не заставлять пользователя повторять действия, которые ассистент мог предотвратить полноценной проверкой. Запрашивать участие пользователя только для реальных действий на его устройстве.
- **Статус:** USER-MANDATED / ACTIVE. Ассистент обязан применять правило во всех следующих сессиях проекта.



## Дополнение к контрольной точке — актуальная проверка Local Model Smoke #367/#368, 2026-12-05

- Повторно проверены актуальные branch ref, четыре рабочих журнала, Actions runs, jobs/steps и доступные job logs/artifacts.
- Текущий branch/PR head: `9806b69089f01584d6791b3e81408336d736d164`. Изменения после code SHA `0a5905b231d4e44741602815efdbe38dc9bba378` — только документация (обязательная директива ассистенту); runtime/test code для текущего smoke не менялся. PR #3 остаётся OPEN / DRAFT / NOT MERGED.
- **Local Model Smoke #367**, run `47477024750`, tested SHA `660d25e5a563fa3671f3a0c399a3a57775cdf0b5`: завершился FAILURE. Шаги 1–13 прошли, включая Qwen3-4B inference/resource checks, локальный HTTP/API, LocalLlamaServerProvider E2E и FFmpeg. Шаг 14 завершился на предварительном parser smoke внутри `tools/real_model_gui_recording.ps1`: дочерний Python использовал CP1252 и получил `UnicodeEncodeError` при печати кириллицы. До реального запуска packaged GUI и записи видео тест не дошёл. Это старый SHA без исправления UTF-8; не считать доказательством отказа Qwen3 или Spylls parser.
- В #367 лог явно показывает Qwen3-4B низкоуровневые probes PASS; provider E2E PASS. Сбой произошёл на кодировке вывода parser smoke, после чего workflow корректно загрузил диагностические artifacts.
- **Local Model Smoke #368**, run `47484478533`, tested SHA `0a5905b231d4e44741602815efdbe38dc9bba378`: на последней проверке status `in_progress`, job `Windows x64 CPU local inference`; шаги 1–11 SUCCESS, шаг 12 `Exercise LocalLlamaServerProvider end to end` IN_PROGRESS; шаги 13–16 PENDING. Вызов job logs во время выполнения вернул 404 BlobNotFound, поэтому подробности текущего шага недоступны; не делать вывод о зависании. Run API показывал последнее обновление `2026-12-05T06:25:14Z`.
- Read-back точного файла `tools/real_model_gui_recording.ps1` на SHA `0a5905b` подтвердил UTF-8 fix: строки 10–11 задают `PYTHONIOENCODING=utf-8` и `PYTHONUTF8=1`; строка 51 запускает parser smoke с `python -X utf8`. Исправление пока не подтверждено исполнением: соответствующий parser smoke находится внутри шага 14, который в #368 ещё не начался.
- **Windows Package #343**, run `47484478451`, SHA `0a5905b`: SUCCESS, включая сборку, установку/удаление на чистом профиле. Installer artifact `15917852703` (~31 MiB), app-folder artifact `15917901890` (~39.5 MiB). Не выдавать артефакты пользователю до полного Local Model Smoke PASS.
- **Следующий шаг:** не запускать дубликат и не отменять #368. При следующем обращении проверить run/jobs снова; если завершился — прочитать итоговый log/report/artifacts. Особое внимание шагу 14: подтвердить, что UTF-8 parser smoke проходит, затем packaged GUI действительно запускается с Qwen3-4B, выполняет сценарий и сохраняет видео. Только полный PASS допускает выдачу сборки на пользовательское тестирование.
- **Пользовательская сборка NOT READY.** Успешная упаковка не доказывает пользовательскую установку или запуск. PR #3 не мержить. PRIZORA, Android и ASUS не затрагивались.


## E-079 — Не подменять экзамен за 3-й класс техническим smoke-тестом

- Риск: Local Model Smoke #357/#359/#368 может быть ошибочно принят за выполнение 31-вопросного экзамена.
- Проверка фактов: `docs/LEARNING_LAB.md` определяет `technical-smoke` по умолчанию и отдельный `grade3-exam`, использующий `tests/fixtures/grade3_exam_31.json`.
- #357 остановился на provider NameError до экзамена; #359 прошёл 28/29 технических GUI ходов, но это не grade3; #368 остановился на орфографическом GUI ходе и held-out probes.
- Защита: не включать `grade3-exam` и не выставлять `IVAN_AI_ORTHOGRAPHY_GATE_PASSED` / `IVAN_AI_GRADE3_EXAM_APPROVED`, пока отдельный орфографический gate не прошёл и экзамен явно не одобрен. После прохождения выполнить fixture из 31 вопроса и проверить транскрипт вручную.
- Статус: exam PENDING / BLOCKED; пользователь напомнил 2026-12-05 — задача должна оставаться видимой в журналах.


## 2026-12-05 — Local Model Smoke #368 failure analysis and diagnostic follow-up

- Re-read the exact run #368 (47484478533) job steps, full Windows job log, smoke report, provider diagnostics, and packaged-GUI diagnostics artifact. Run #368 is FAILURE, not pending: Qwen3-4B deterministic checks passed 5/5; local loopback/API-key/shutdown checks passed; LocalLlamaServerProvider provider E2E and orthography/parser preflight passed. The packaged real-Qwen3 GUI opened, the first memory-anchor turn passed, but the second GUI turn (в_да, тр_ва, г_ра) was rejected by the production Russian Hunspell gate after one repair attempt. The app returned the generic unresolved-dictionary-words error; the run stopped before completing the 20 orthography exercises and final memory recall. Do not describe this as a model-load, runtime, or GUI-startup failure.
- Root cause is not yet identified: the previous diagnostics recorded the generic gate error but omitted the original model answer and exact unresolved tokens. This prevented a precise diagnosis; do not guess that the issue is the dictionary, the model, or a particular word.
- Added opt-in diagnostics in app/ivan_ai/main.py on this branch: when the dictionary gate rejects a Russian answer, the CI/troubleshooting log now records the unresolved token list and exact original answer; if the single repair also fails, it records the repair answer and unresolved tokens. This remains behind the existing opt-in diagnostic path and does not change the production decision to block an unverified answer.
- Diagnostic change commit: b81e0f0c8151b145e21f801afe495f4efeb0a0fa. Read-back was performed through GitHub. Push triggered Local Model Smoke #369 (run 47520498859) and Windows Package #344 (run 47520498802); both were QUEUED at the time of this note. Do not start duplicate runs. Next action: inspect #369 first, retrieve the newly logged unresolved tokens/model text, then make the smallest evidence-based correction and add regression coverage. Package success alone does not clear the local-model gate.
- The UI prototype branch ui/collapsible-panels-startup-splash is separate and is not the head of PR #3. Do not confuse its CSS prototype with the real packaged desktop application; visual acceptance still requires its own Windows evidence and all four panel combinations.
- User-facing installer remains NOT READY. No PR was merged; PR #3 remains Draft. PRIZORA, Android, and ASUS were not changed.


## E-080 — Repair prompt получает ошибки, но теряет словарные кандидаты

- **Симптом:** Qwen3-4B вернул неполные слова `вда, трва, гра`; одна попытка repair вернула те же формы, после чего обязательный Hunspell gate отклонил ответ.
- **Доказательства:** Local Model Smoke #369, run `47520498859`, SHA `b81e0f0c8151b145e21f801afe495f4efeb0a0fa`; artifact `15934227511`; diagnostics фиксируют исходный ответ и повторный repair без изменения токенов. Qwen3 inference, provider E2E и GUI startup прошли; ошибка возникла в ходе русского ответа/repair.
- **Подтверждённый архитектурный пробел:** `RussianOrthographyChecker.review()` вычислял Hunspell suggestions, но `OrthographyReview` сохранял только corrected text, unresolved tokens и corrections. `IvanBridge.chat()` передавал модели только имена unresolved tokens, не предоставляя доступные словарные кандидаты.
- **Исправление:** `OrthographyReview.suggestions` содержит только варианты, подтверждённые словарём; Bridge передаёт их в repair prompt вместе с исходным заданием и прямым запретом угадывать. Множественные кандидаты остаются неоднозначными и не выбираются автоматически.
- **Регрессионная защита:** тест проверяет, что неоднозначное `гра` не исправляется автоматически и кандидаты сохраняются; Bridge test проверяет передачу кандидатов и контекста в repair prompt.
- **Коммиты:** `d1a20cf70e91e117e2efe41147c3cbb01b1fe8f1`, `5f434af2ae3f061cad0b633aacc06dc7d2a41343`, `8613582fc3af2dde32383e79ce95289218c3ef0a`.
- **Статус:** FIX COMMITTED + READ-BACK VERIFIED; CI на финальном SHA ещё ожидает запуска (#372 Local Model Smoke, #347 Windows Package). Не считать дефект устранённым до полного реального GUI прогона и проверки артефактов.

## E-081 — Hunspell нельзя считать полноценной русской языковой базой

- **Риск/ошибка формулировки:** назвать подключённый Hunspell «полным русским языковым модулем» или сделать вывод, что Иван уже грамотно пишет и правильно произносит русский язык.
- **Фактическое состояние:** Hunspell проверяет орфографию и предоставляет словарные кандидаты. Кандидаты теперь могут передаваться в repair prompt. Это внешний контур вокруг Qwen3-4B, не обучение модели.
- **Пробелы:** грамматика, синтаксис, пунктуация, семантика/стилистика, словарь ударений, орфоэпия и фактическая интеграция с TTS пока не подтверждены как реализованные.
- **Предотвращение:** в статусах и документации строго отделять готовые компоненты от планов; не обещать безошибочность. Создать отдельные наборы тестов по орфографии, грамматике, пунктуации, ударениям и произношению.
- **Безопасное поведение:** не выбирать неоднозначное слово или ударение без контекста; при недостатке оснований запросить уточнение.
- **Приоритет:** после стабилизации текущего Qwen3-4B repair/CI/GUI начать поэтапную разработку полной русской языковой базы и интеграции с голосом.


## E-082 — Системной инструкции недостаточно; русскоязычный ответ обязан проходить проверку до отправки

- **Риск:** добавить русский-language system prompt, считать проблему решённой и не подключить его к реальному production пути; либо полагаться только на Hunspell, который не проверяет грамматику, пунктуацию и контекстно неверные словарные слова.
- **Обязательное предотвращение:** инструкция применяется до каждого русскоязычного вызова модели; готовый текст проходит pre-send контроль и при необходимости ограниченный repair с повторной проверкой. Это должно быть покрыто integration tests на реальном IvanBridge.chat(), а не только unit tests промпта.
- **Языковая политика:** не искажать/обрывать слова, не пропускать/переставлять буквы/слоги, соблюдать русскую орфографию, грамматику, синтаксис и пунктуацию; исключать случайные иностранные вставки и смешение алфавитов внутри русских слов. Не запрещать корректные имена, названия, термины, цитаты, код, URL и намеренный другой язык.
- **Словарная опора:** использовать только проверенные по источнику, лицензии, версии, hash и совместимости словари/ресурсы; предусмотреть орфографию/морфологию, грамматику, пунктуацию, ударения/орфоэпию и TTS lexicon; по возможности работать офлайн.
- **Защита смысла:** словарно допустимые контекстно разные слова нельзя заменять автоматически без надёжного контекста; неоднозначность не угадывать. Отдельно тестировать имена, числа, термины, code/URL и корректный иностранный текст, чтобы checker не портил их.
- **Валидация:** фиксированный A/B набор до/после, held-out набор, real Bridge integration, метрики по классам ошибок, false-positive/meaning-preservation и эталонные голосовые тесты.
- **Статус:** USER-MANDATED / ACTIVE REQUIREMENT; реализация не считается завершённой до production wiring и прохождения тестов.


## E-083 — mock орфографического repair должен сохранять пунктуацию; старый Smoke не подтверждает новый repair wiring

- **Симптом #370:** реальный GUI ответ `вда, трва, гра.`; repair повторил те же слова, словарная проверка заблокировала ответ.
- **Контекст версии:** #370 (`47581298206`) выполнялся на старом SHA `d1a20cf70e91e117e2efe41147c3cbb01b1fe8f1`, до коммитов передачи Hunspell candidates в repair prompt. Не трактовать его как проверку исправления из `5f434af...` / `8613582...`.
- **Отдельный сбой #372:** новый код остановился на unit test, потому что mock `OrthographyReview.corrected_text` удалил конечную точку, а expected answer сохранял её. Это тестовый fixture mismatch, не основание ослаблять production punctuation checks.
- **Предотвращение:** в mock review задавать полный исправленный текст с сохранённой пунктуацией; проверять передачу кандидатов и исходного контекста; не менять production checker или критерии словаря только для «зелёного» CI.
- **Статус:** OPEN до исправления fixture и полного Local Model Smoke на актуальном HEAD, включая GUI/video/diagnostics и весь набор орфографических упражнений.


## E-084 — CI обязан проверять exit code каждой независимой команды немедленно

- **Дефект:** PowerShell step запускает несколько `python -m unittest`, но проверяет `$LASTEXITCODE` после следующей команды. Следующий Python process перезаписывает код возврата предыдущего; provider regression suite может быть ошибочно скрыт.
- **Предотвращение:** сразу после каждой команды проверить `$LASTEXITCODE` и завершить step с отдельным диагностическим сообщением. Не объединять несколько suites без надёжного агрегирования exit codes.
- **Статус:** OPEN; исправить в следующем согласованном diff после завершения активного Smoke.

## E-085 — Bridge regression test обязан воспроизводить реальный словарный отказ, а не упрощённый mock

- **Дефект:** текущий mock repair test начинает с `вода, трава, гра.` и unresolved только `гра`; реальный #370 имел unresolved `вда`, `трва`, `гра`. Fake dictionary tests не доказывают поведение закреплённого runtime словаря.
- **Предотвращение:** отдельный integration test all-three-unresolved с пустыми suggestions для сокращённых токенов, сохранением исходного задания, одним repair и повторной проверкой полного ответа. В реальном Smoke логировать фактические candidate lists из pinned Hunspell.
- **Статус:** OPEN до test + real Qwen GUI evidence PASS.

## E-086 — repair prompt должен точно отражать наличие или отсутствие словарных кандидатов

- **Дефект:** prompt утверждает, что словарь предлагает кандидатов для каждого токена, хотя некоторые строки сообщают «нет безопасных вариантов».
- **Предотвращение:** строить текст условно: реальные кандидаты перечислять как подсказки; при отсутствии кандидатов сообщать об этом прямо и просить восстановить слово из исходного задания/контекста без угадывания. Не объявлять предположение словарным фактом.
- **Статус:** OPEN до тестов обеих ветвей prompt.

## E-087 — неизвестные заглавные токены не должны автоматически обходить орфографический контроль

- **Риск:** эвристика «заглавная буква = возможное имя» защищает имена, но также может пропустить опечатку в начале предложения.
- **Предотвращение:** отдельные positive tests для имён/названий и negative tests для ошибочных слов с заглавной буквы; контекстно безопасная обработка без автоматической подмены имени.
- **Статус:** OPEN; не менять эвристику без тестов на ложные блокировки и ложные пропуски.

## E-088 — упражнения с пропущенными буквами должны использовать маску исходного задания

- **Дефект:** Qwen3-4B не сохранила позиции пропусков в `в_да`, `тр_ва`, `г_ра`; repair выбрал `да` и оставил `гра`, хотя Hunspell содержал подходящие слова. Повторный общий prompt не исправил ошибку.
- **Предотвращение:** использовать исходную маску пропуска как формальное ограничение; заполнение разрешено только единственным словарным кандидатом, который совпадает со всеми заданными буквами и позициями. При нуле/нескольких совпадениях не угадывать и оставить задачу на уточнение/repair.
- **Статус:** IMPLEMENTED IN CODE / NOT YET VERIFIED BY REAL QWEN GUI RUN.

## E-089 — repair prompt не должен противоречить фактическим словарным данным

- **Дефект:** prompt утверждал, что словарь предлагает кандидаты для каждого слова, даже если для некоторых кандидатов нет.
- **Предотвращение:** явно различать найденные кандидаты и отсутствие безопасных вариантов; не добавлять слова, отсутствующие в исходном задании.
- **Статус:** IMPLEMENTED IN CODE / TEST VERIFICATION PENDING.

## E-090 — каждый CI test suite обязан проверять собственный exit code

- **Дефект:** `$LASTEXITCODE` от provider suite затирался последующим запуском orthography suite.
- **Предотвращение:** проверять код немедленно после каждой команды и иметь workflow contract test на этот порядок.
- **Статус:** IMPLEMENTED IN CODE / CI VERIFICATION PENDING.

## E-091 — optional checker hooks нельзя определять через динамический Mock instance

- **Дефект:** `unittest.mock.Mock` создаёт неизвестные атрибуты динамически; `getattr(mock, "optional_method")` может ложно показать наличие метода и сломать тестовый/плагинный путь.
- **Предотвращение:** проверять optional hook на типе конкретного объекта/через явный Protocol или capability contract; тестировать production checker и mock integration раздельно.
- **Статус:** ИСПРАВЛЕНО; ожидает полного CI подтверждения.


## E-092 — определять фактический branch HEAD, а не полагаться на последнюю SHA в документах

- **Риск:** после последней записи в Notebook/Work Log могли появиться новые code или workflow commits; старый SHA из документа не обязательно является текущим HEAD. Запуски CI могли быть отменены или относиться к предыдущему SHA.
- **Предотвращение:** в начале каждой сессии разрешать сам branch ref через GitHub, сравнивать его с PR head и документами; для каждого run сверять exact `head_sha`, статус, jobs и artifacts. Не считать CANCELLED/PENDING/RUNNING успешным. Разделять production-code HEAD и последующие docs-only commits.
- **Статус:** ПРАВИЛО ЗАФИКСИРОВАНО; применено при восстановлении контекста 2026-12-06.


## E-093 — полная утверждённая русская политика должна находиться в runtime, а не только в документации

- Риск: записать подробные требования в Notebook/spec, но оставить в production prompt короткую общую фразу; либо считать Hunspell полноценной проверкой грамматики, пунктуации и контекста.
- Обязательное предотвращение: на каждом русском ходе до генерации добавлять runtime policy; после генерации запускать реальный словарный lookup, ограниченный repair с исходным контекстом и повторную проверку; при неустранённых словарных ошибках не возвращать ответ как проверенный.
- Обязательное содержание policy: полные слова и буквы/слоги; орфография (включая жи–ши, ча–ща, чу–щу, ь/ъ, не/ни, н/нн, -тся/-ться и окончания); грамматика/синтаксис; пунктуация; контекст и смыслоразличение; словарь; смешение кириллицы/латиницы; сохранение фактов/имён/чисел; повторная проверка; исключения для имён, названий, терминов, цитат, кода, URL и явно запрошенного другого языка.
- Регрессия целостности слова: правильное «стол» не должно превращаться в «стл» или «ст»; однобуквенную опечатку можно исправлять только при единственном подтверждённом словарном варианте; сильный обрыв должен оставаться unresolved и блокировать выдачу.
- Граница гарантий: Hunspell/Spylls обеспечивает орфографический словарный контроль, но не полноценную грамматическую, пунктуационную или контекстно-семантическую проверку. Не заявлять наличие такой детерминированной проверки без отдельного инструмента и тестов.
- Проверка: policy-content unit test, Bridge integration test, dictionary parser/package test, real Qwen GUI и held-out набор; не запускать повторный пользовательский сценарий до готовности изменений и отдельного решения пользователя.
- Статус: POLICY EXPANDED IN PRODUCTION CODE; AUTOMATED TESTS / REAL-MODEL VALIDATION PENDING.


## E-094 — GUI self-assessment должен быть отдельным сценарием с проверяемым полным ответом

- **Риск:** принять обычный local-model smoke, орфографическую тренировку или школьный экзамен за запрошенную пользователем самооценку Ивана; либо попросить пользователя вручную переносить большой prompt в приложение.
- **Предотвращение:** хранить единый запрос в `tests/fixtures/ivan_self_assessment_9_sections.json`; запускать его отдельным сценарием `self-assessment` через реальное GUI/Bridge; не подменять fixture школьными вопросами и не запускать grade-three exam.
- **Сохранение результата:** записывать полный ответ в `ivan-self-assessment.md` и run report, прикладывать GUI diagnostics/video. Без полного ответа artifact тест считается неполным.
- **Evaluator:** проверять наличие всех девяти секций и ограничение 1000 слов; структурная проверка не доказывает правдивость самооценки. Фактические заявления о модели, инструментах, памяти, уровнях и языках анализируются отдельно после получения ответа.
- **Защита workflow:** в рабочей ветке запускать этот сценарий вручную через `workflow_dispatch`; передавать рабочую ветку, не `main`. Проверять все workflow после изменений и не оставлять непреднамеренные push triggers.
- **Статус:** SOURCE + FIXTURE + WORKFLOW + CONTRACT TEST COMMITTED; GITHUB READ-BACK DONE; WINDOWS RUNTIME / FULL REAL-MODEL RUN PENDING.


## E-095 — workflow contract tests must follow the selected real GUI scenario

- **Дефект #394:** production workflow selected `self-assessment`, but `test_learning_lab_workflow.py` still asserted `orthography-training`; this stopped the gate before llama.cpp/model/GUI execution.
- **Prevention:** a scenario change must update the workflow, runner, fixture contract, artifact contract and workflow tests in one reviewed change. Assert the exact selected scenario and explicitly reject stale scenario expectations. Keep separate scenario fixtures separate; do not silently substitute one for another.
- **Status:** TEST SOURCE FIXED AND GITHUB READ-BACK VERIFIED; EXECUTION ON NEW HEAD PENDING.


## E-096 — не принимать резюме/самооценку по одним заголовкам

- Дефект: evaluator self-assessment в tools/real_model_gui_recording.ps1 проверяет только лимит 1000 слов и наличие девяти заголовков. Два validator fixtures проверяют только присутствие/отсутствие заголовка. Такой тест может принять бессодержательный, неполный или фактически выдуманный ответ.
- Обязательное предотвращение: разделить structural validation и content-quality validation. Для каждого из девяти разделов определить проверяемые требования: (1) модель/возможности/доступные функции с явным «неизвестно», если факт неизвестен; (2) предметные области с осторожными уровнями и сильными/слабыми темами без выдачи самооценки за аттестацию; (3) шесть отдельных оценок на каждый заявленный язык и отсутствие голословных заявлений; (4) конкретные когнитивные способности и ограничения; (5) практические навыки с чётким разделением теории и реальных доступных действий; (6) только фактически доступные источники/инструменты, без выдуманных подключений; (7) точное описание памяти и обучения без заявления о самообучении, если его нет; (8) реальные ограничения и риски; (9) пять сильных сторон, пять слабых сторон и конкретные приоритеты.
- Тестовые данные: подготовить эталонный хороший ответ, поверхностный ответ с девятью заголовками, ответ с пропущенными обязательными пунктами, ответ с выдуманными инструментами/источниками, противоречивый ответ и ответ с завышенными способностями. Evaluator обязан принимать хороший и отклонять плохие fixtures; не оценивать правдивость фактов одним regex.
- Реальный модельный gate: сохранить полный raw response и независимую экспертную оценку по содержанию. Структурный evaluator не заменяет проверку достоверности. Не считать наличие заголовков PASS.
- Порядок: сначала прочитать фактический провалившийся ответ/artifact; затем исправить evaluator и проверить fixtures; затем локальный Qwen3-4B через llama.cpp; только после этого один новый GitHub Actions run. Не менять prompt/model наугад.
- Статус: ДЕФЕКТ EVALUATOR ПОДТВЕРЖДЁН SOURCE AUDIT; КОНКРЕТНАЯ ПРИЧИНА ОТВЕТА МОДЕЛИ ИСПОЛЬЗУЮЩЕГОСЯ ПОЛЬЗОВАТЕЛЕМ ТЕСТА ПОКА НЕ ПОДТВЕРЖДЕНА.


### Дополнение к E-096 — краткость без общего лимита

- Установлена дополнительная ошибка исходного задания: формулировка «не более чем на 1000 слов» применялась ко всему девятираздельному резюме целиком, а не к каждому ответу. Это могло чрезмерно сжимать ответы; не считать доказанным, что именно этот лимит вызвал наблюдавшуюся остановку после двух разделов.
- Правило для будущих заданий: не задавать общий лимит слов/символов. Просить краткие и конкретные ответы по каждому пункту; ориентир — 1–3 коротких предложения на раздел, но для перечислений и нескольких числовых оценок разрешать компактные списки/таблицы. Обязательное условие — ответить на все вопросы и подпункты, не прекращать ответ досрочно.
- Structural evaluator не должен считать слова или отклонять длинный ответ по общему порогу. Он проверяет наличие девяти разделов в порядке и непустое содержание каждого; self-tests обязаны принимать содержательный краткий ответ и ответ свыше 1000 слов, но отклонять одни заголовки и пропущенный раздел.
- Фактическая точность, полнота подпунктов и достоверность заявлений о возможностях/инструментах всё ещё требуют отдельной оценки полного raw response. Наличие непустого текста не является полноценным quality PASS.
- Статус: PROMPT CAP REMOVED; STRUCTURAL VALIDATOR UPDATED; SOURCE READ-BACK DONE; LOCAL POWERSHELL + QWEN3-4B EXECUTION PENDING.


### Дополнение к E-096 — не скрывать техническое усечение ответа

- В локальном провайдере подтверждён фиксированный max_output_tokens=512 (max_tokens=512 в запросе) при context_size=2048. complete() не проверяет finish_reason/usage; потенциально частичный ответ при finish_reason=length может быть возвращён как завершённый.
- Не считать эту настройку доказанной причиной пользовательского результата до чтения raw response. Для каждого локального ответа сохранять finish_reason и usage; если finish_reason=length, не маркировать ответ завершённым и не пропускать self-assessment. Output budget выбирать с учётом длины полного задания и контекста; не сокращать исходные вопросы или системные инструкции ради резерва.
- Статус: SOURCE DEFECT CONFIRMED; OBSERVED TRUNCATION NOT YET CONFIRMED; FIX + REGRESSION TEST PENDING ARTIFACT REVIEW.


### Дополнение к E-096 — output-token truncation и подтверждение завершения

- В локальном провайдере был скрытый предел 512 output tokens при context 2048; finish_reason ранее игнорировался, поэтому потенциальный partial answer мог выглядеть как завершённый. Исправлено: finish_reason/usage сохраняются; finish_reason=length приводит к явной ошибке; output budget конфигурируется отдельно от word/character limit. Self-assessment runner использует context 4096 и output budget 1024, не ограничивая ответ количеством слов.
- Добавлены регрессионные тесты на `finish_reason=length`, env output budget и безопасный default для малых context sizes. Execution pending.
- Run #395 остановился до GUI на отдельной подтверждённой model regression: после просьбы заменить бюджет 30 000 на 35 000 модель повторила старые 30 000. Не объяснять это форматным несовпадением; исправлять update/recency semantics отдельно.
- Не считать задачу закрытой до локального Qwen3-4B run с обновлённым prompt, чтения finish_reason и полного self-assessment ответа; затем один manual GitHub Actions run.


## E-097 — текущая коррекция факта должна сразу обновлять authoritative state

- Дефект: `_system_prompt_for_message()` получал `prior_user_messages` без текущего user turn, но добавлял текущий текст в `fact_messages` только для memory-save request. При обычной текущей коррекции (например, «измени бюджет с 30 000 на 35 000») extraction повторно использовал старый бюджет из предыдущего сообщения и мог добавить его в authoritative reminder рядом с новой просьбой. Это воспроизводимый источник stale fact.
- Исправление: добавлять текущий message в fact extraction при `current_is_memory_request OR current_is_correction`. Проверять сразу в том же ходе, а не только на следующем вопросе.
- Обязательный regression: история с исходным бюджетом 30 000, последующим исправлением даты и текущим изменением бюджета на 35 000; authoritative system prompt и suffix должны содержать 35 000, сохранять Казань/18 июля и не повторять старый бюджет как актуальный.
- Статус: SOURCE FIXED; SAME-TURN UNIT TEST ADDED; LOCAL EXECUTION PENDING; REAL QWEN3 CONFIRMATION PENDING.


## 2026-12-06 — post-fix source read-back

- После последнего изменения same-turn correction повторно прочитаны все затронутые исходники/fixtures: main.py, providers.py, test_main.py, test_providers.py, real_model_gui_recording.ps1, ivan_self_assessment_9_sections.json и test_learning_lab_workflow.py.
- 17/17 source assertions PASS: нет общего 1000-word cap; все девять разделов и компактный формат запрошены; evaluator не считает слова и проверяет непустые разделы; self-assessment получает context 4096/output 1024; finish_reason=length отклоняется; same-turn correction включается в authoritative fact extraction; соответствующие regression tests присутствуют.
- Это read-back и проверки условий в исходниках, не запуск Python unittest, PowerShell или реального Qwen3-4B. Тестовый статус остаётся NOT RUN на исправленном HEAD. PR #3 остаётся OPEN/DRAFT/NOT MERGED; run #395 — FAILURE на старом SHA до GUI.


## 2026-12-06 — удалённый запуск теста без локального ПК

- Пользователь подтвердил, что локального компьютера и браузера сейчас нет, и поручил найти обход для тестирования. Проверка показала: `.github/workflows/local-model-smoke-test.yml` содержит только `workflow_dispatch`, а GitHub connector не предоставляет dispatch action. Обход: добавить ограниченный `push` trigger только для `integration/pr1-plus-ci-diagnostics` и только при изменении файлов кода/тестов/самого workflow. Это запускает тот же удалённый Windows runner на текущем HEAD, без локального ПК и без ручного браузерного действия.
- В workflow есть последовательность: compile/unit tests, сборка llama.cpp, загрузка/проверка Qwen3-4B, локальный inference, provider/context regression, packaged GUI self-assessment и upload artifacts/video. Ранее run #395 останавливался до GUI из-за stale budget regression; исправления same-turn correction и output cap должны быть включены в новый HEAD.
- Сначала обновлены журналы; затем последним коммитом будет изменён workflow trigger, чтобы вызвать ровно один новый запуск и не создавать повторные прогоны из-за последующих doc commits.
- После push отслеживать run ID, head SHA, шаги, результат и артефакты. Если запуск не сработает автоматически, проверить событие/permissions; не заявлять PASS до полного GUI self-assessment artifact и чтения полного ответа.


## 2026-12-06 — удалённый Qwen3-4B test запущен

- Добавлен ограниченный push trigger в `.github/workflows/local-model-smoke-test.yml`: только ветка `integration/pr1-plus-ci-diagnostics` и только изменения целевых code/test/workflow файлов. Это устраняет необходимость в локальном ПК/браузере и не запускает тест на одни лишь изменения документации.
- GitHub автоматически создал run **47605412803** (`Ivan AI local model smoke test`), event `push`, head SHA `93c015b9a0828f114b2286330e42bf791efd934e`, статус `in_progress`. Job `Windows x64 CPU local inference` стартовал; checkout выполнялся. Дальнейшие шаги ещё pending на последнем read-back.
- Это первый запуск, который использует исправления same-turn correction, configurable output budget 1024/context 4096 и finish_reason handling, так как все эти изменения входят в текущий HEAD. Ждём фактический результат, особенно provider/context suite, Qwen3 provider E2E и GUI self-assessment artifact/video.
- Никаких действий от пользователя сейчас не требуется. Не запускать второй экземпляр; мониторить run 47605412803 до завершения и анализировать все failure/response artifacts.


## 2026-12-06 — run #396: false-red из-за устаревшего contract assertion; исправлено

- Run **#396 / 47605412803** завершился failure на шаге `Run context-memory and Russian orthography contract tests`. Это НЕ была ошибка генерации Qwen3 и НЕ провал проверки орфографии самого приложения: pipeline остановился на Python unit test `test_manual_real_model_run_uses_self_assessment_and_keeps_grade_three_gated` в `tests/test_learning_lab_workflow.py:52`.
- Точная причина: тест требовал буквальную строку `Self-assessment accepts all nine sections`, тогда как текущий скрипт корректно переименовал fixture в `Self-assessment accepts concise substantive answers in all nine sections`. Проверка теста устарела и не соответствовала реальному тексту скрипта. Это дефект тестового контракта, а не доказанная ошибка runtime/модели.
- Исправлено минимально: в `tests/test_learning_lab_workflow.py` обновлено ожидаемое имя fixture на актуальную точную строку. Изменён только assertion; код приложения, prompt, модель и evaluator не ослаблялись.
- Commit исправления: `1558a4b32665fa5e3582b3c48baea84fa4b420f5`. GitHub автоматически создал новый run **#397 / 47605727202**, head SHA тот же commit, event `push`; на момент записи статус `queued`. Ссылка: https://github.com/serjgoo852/ivan-ai/actions/runs/47605727202
- Run #396 остановился до сборки llama.cpp, загрузки Qwen3-4B, inference, provider E2E и GUI self-assessment. Поэтому эти проверки остаются НЕ ПРОВЕРЕНЫ. Не считать run #396 PASS и не делать выводов о качестве ответов модели.
- Следующий шаг: дождаться run #397; проверить, что контрактный тест проходит, затем проследить весь pipeline до реального Qwen3-4B и прочитать self-assessment artifact, а не только зелёный статус job. Не запускать параллельный дубликат.


## 2026-12-06 — run #397: второй устаревший текстовый assertion; исправлено

- Run **#397 / 47605727202** подтвердил, что первый assertion теперь проходит. Остался второй сбой того же contract test: `tests/test_learning_lab_workflow.py:57` ожидал строку `Self-assessment has no total word/character cap` с заглавной буквы, а реальный PowerShell report содержит `self-assessment has no total word/character cap` со строчной буквы.
- Это ещё одно несовпадение регистра в тесте, не runtime-дефект и не ошибка модели. Исправлен только assertion: теперь он ищет точную фактическую строку в `tools/real_model_gui_recording.ps1`. Приложение, prompt, правила оценки и лимиты не менялись.
- Commit: `439072e0612dd5ec3a11dcba47d5506c0403c47f`. GitHub создал run **#398 / 47605833136** (`push`), head SHA совпадает с commit; последний read-back: `in_progress`. Ссылка: https://github.com/serjgoo852/ivan-ai/actions/runs/47605833136
- В #397 все остальные 4 теста из набора `test_learning_lab_workflow.py` прошли; упал только один тест из-за регистра. Предыдущий шаг provider/context и Russian orthography ещё не позволил перейти к model build/inference.
- Контроль качества процесса: после завершения #398 проверить все contract assertions целиком и не допускать исправления по одному несверенному литералу. Если contract suite пройдёт, продолжить весь pipeline; до Qwen3 inference и чтения полного ответа self-assessment PASS не объявлять.


## 2026-12-06 — Процессный риск: поверхностные исправления без сквозного аудита

**Статус: OPEN — постоянный процессный контроль.**

**Риск:** исправлять только непосредственно упавшую строку/условие и запускать тест без повторного анализа полного пути, соседних компонентов и побочных эффектов. Такой подход допускает каскад новых ошибок, устаревшие assertions, ложные провалы и регрессии; зелёный локальный этап может скрыть незавершённый или некорректный конечный сценарий.

**Обязательная защита:** соблюдать полный регламент в начале docs/PROJECT_NOTEBOOK.md: восстановление контекста; архитектурный и сквозной аудит до правки; поиск первопричины; полный post-change diff/read-back; проверка всех затронутых функций и заявленных языков; аудит теста до запуска; последовательное выполнение и анализ полного результата; честные статусы; синхронизация документации.

**Регрессионный запрет:** не считать исправление завершённым только по изменению исходника или прохождению одного assertion. Не запускать повторный полный pipeline, пока не изучена предыдущая причина сбоя и не проверено, что исправление не создаёт соседних ошибок. Не подгонять production-код под устаревший тест; сначала сверить контракт теста с актуальным требованием.

**Критерий снятия риска:** это постоянное правило процесса, оно не закрывается одним успешным run. Соблюдение проверяется на каждом значимом изменении и каждом тестовом цикле.


## PROCESS-QA-002 — Подгонка под тесты, сокрытие ошибок и недоказанный PASS

- **Статус:** OPEN — постоянный процессный контроль.
- **Риски:** изменение production-кода ради конкретного тестового ответа; удаление/ослабление assertions; mocks вместо реальной интеграции; принятие одного удачного запуска за стабильность; незамеченные побочные изменения; признание задачи готовой по зелёному CI без проверки конечного поведения.
- **Профилактика:** соблюдать дополнительный регламент в начале docs/PROJECT_NOTEBOOK.md. Независимо проверять исходный дефект и регрессии; использовать дополнительные held-out сценарии; проверять повторяемость критичных функций; контролировать scope diff; проходить пять ворот качества; фиксировать точные SHA, run/job, выходы и артефакты.
- **Регрессионный запрет:** не удалять проверки ради PASS, не подменять реальную функциональность заглушкой, не скрывать исключения, не объявлять стабильность по одному запуску и не ставить VERIFIED при обязательных PENDING/NOT RUN.
- **Критерий:** постоянное правило процесса; закрытие одним зелёным запуском невозможно.
