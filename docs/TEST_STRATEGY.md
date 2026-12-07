# Стратегия проверок Иван AI

Цель — не запускать ручные проверки после каждого мелкого изменения. Проверки делятся на три уровня.

## 1. Автоматическая быстрая проверка (каждая партия изменений)

Запускается одной командой из корня репозитория:

```bash
python -m compileall -q app tests
node --check ui/app.js
python -m unittest discover -s tests -v
```

Она проверяет:
- синтаксис Python и JavaScript;
- наличие обязательных файлов и элементов интерфейса;
- уникальность HTML id и локальность подключаемых ресурсов;
- ключевые элементы навигации, доступности и адаптивной вёрстки;
- базовые контракты отправки сообщения и запуска нового чата;
- корректный синтаксис desktop-host и путь к локальному интерфейсу.

## 2. Ручная проверка интерфейса (после заметного изменения UI)

Проводится один раз после завершения связанной группы изменений:
- интерфейс открывается без ошибок;
- боковая навигация переключает разделы;
- поле ввода принимает текст и отправляет сообщение;
- новый чат очищает текущий диалог;
- узкое окно не ломает компоновку.

Не нужно повторять этот список после изменения документации или не связанного с интерфейсом файла.

## 3. Проверка Windows (перед выпуском этапа)

Выполняется на Windows 10:
- запуск desktop-оболочки;
- проверка окна, размеров и локальных ресурсов;
- проверка установки и удаления;
- проверка обновления с сохранением пользовательских данных.

Облачная Linux-проверка не заменяет проверку Windows.

## Правила экономии ресурсов

- Не запускать Codespaces ради чтения/редактирования Markdown.
- Сначала собрать связанные изменения, затем выполнить один полный автоматический прогон.
- Не повторять успешный прогон без изменения кода или конфигурации.
- Перед выпуском выполнить полный набор проверок и отдельный Windows smoke-test.
- Результат каждого прогона записывать в WORK_LOG.md с фактическим статусом. Непроверенные проверки так и обозначать.

## Границы текущего набора

Эти проверки статические и быстрые. Они не доказывают, что окно реально открылось в Windows, что pywebview работает на целевом компьютере или что будущие функции уже реализованы.


## Последний подтверждённый Windows CI этап (2026-11-30)

Для исходного commit `ec4bc2a7c20632900bfcd4a1419c372891b936ad` успешно завершены:
- базовые проверки Python/JavaScript и полный набор тестов;
- Windows smoke и DXGI GPU probe;
- GUI recording smoke;
- сборка Windows x64 app folder и Inno Setup installer, проверка файлов, установка и удаление в чистом пользовательском окружении;
- CPU local-model smoke для Qwen3-1.7B Q4_K_M: 5/5 коротких русскоязычных проверок, loopback-only server, проверка API key и clean shutdown.

Эти результаты относятся к указанному commit. Любое последующее изменение исходников требует нового быстрого набора проверок. Пакетную сборку и real-model smoke не повторять после чисто документационных правок или небольших UI-переводов: запускать их снова только если изменение затрагивает packaging/runtime/model pipeline или выявлена соответствующая регрессия.


## Последний подтверждённый real-model Windows CI этап (2026-12-03)

Для test commit `9ab1b8472e8f6b0a8bfb4c7c4f8481cf4e23ff8e` успешно завершились Basic Checks #804, Windows Checks #770, Windows GUI Recording #206, Windows Package #252 и Local Model Smoke #222 (run `46900685557`). Exact PR branch head позже сдвинулся только документальными commits; сравнение подтверждает, что после test commit изменялись только PROJECT_NOTEBOOK.md и WORK_LOG.md.

Local Model Smoke #222: Qwen3-1.7B Q4_K_M прошла 5/5 коротких RU checks; IvanBridge natural planning 7/7; continuous RU→EN→RU 4/4; language reminder after correction 3/3; language/history isolation 27/27. Текущая production sampling конфигурация temperature 0.0 прошла natural planning 7/7 и explicit date replacement 4/4. Рекомендованные sampling варианты остаются диагностическими: thinking mode 34/35 и 18/20, non-thinking mode 20/21 и 12/12; не включать их как workaround.

Packaged desktop с SHA-256 verified Qwen3-1.7B успешно ответил 42 через LocalLlamaServerProvider, закрылся с exit code 0 и штатно остановил llama-server child. Реальная GUI видеозапись H.264 опубликована и проверена (1024×768, 13.416667 s). Artifacts: smoke `15618616184`, GUI evidence `15618850752`. Это облачная Windows runner проверка, не тест на физическом ПК пользователя.

Результат не означает автоматического перехода к TTS/UI: сначала оценить стабильность на более широком наборе естественных диалогов. Не включать SQLite, не менять ASUS и не сливать PR #3 без отдельного разрешения.


## Required execution order for model/prompt regressions

1. Run the existing local test stand first: targeted unit tests, then the full existing Python test suite and local-provider smoke where the pinned Gemma 3 4B runtime/model are available.
2. Only after local checks pass, run GitHub Actions cloud/Windows checks against the exact same commit SHA.
3. Compare local and cloud transcripts, model hash, prompt, and environment. If local passes and cloud fails, investigate environment/model/runtime differences; do not relax validators to force a green result.
4. A change is not verified until both local and cloud checks pass. Record the tested SHA and evidence in `PROJECT_NOTEBOOK.md`, `WORK_LOG.md`, `CONVERSATION_LOG.md`, and `ERROR_PREVENTION_REGISTER.md`.


## Ivan Learning Lab — единая точка запуска и хранения результатов

Для последовательного тестирования использовать `tools/learning_lab.py`:

```powershell
python tools/learning_lab.py run --suite unit
python tools/learning_lab.py run --suite all --runtime <llama-server.exe> --model <google_gemma-3-4b-it-Q4_K_M.gguf> --managed-root <managed-data> --sha256 <verified-sha256>
python tools/learning_lab.py run --suite unit --baseline <previous-report.json>
```

- `unit` выполняет полный существующий Python unittest suite.
- `real-model` вызывает production local-provider smoke с указанной Qwen3-4B моделью.
- Каждый запуск сохраняет JSON report с revision, timestamp, suite status, case outcomes, model SHA и диагностическим выводом в `artifacts/learning-lab/results/`.
- `--baseline` сравнивает результаты и поднимает ненулевой exit code при регрессии ранее PASS-кейса.
- Отсутствующий явный результат отдельного transcript case обозначается INCONCLUSIVE, а не PASS.
- Порядок обязателен: сначала unit suite локально, затем local real-model; cloud runner — только после локального PASS на том же SHA.
- Learning Lab — test/evidence harness, не механизм обучения весов модели. Smoke PASS сам по себе не означает полной оценки языкового качества.


## Последовательный экзамен знаний по образовательным уровням

Проверка возможностей модели проводится ступенчато: 3-й класс → 5-й → 7-й → 9-й → 11-й → училище/ГПТУ → институт. В каждый момент активен только один уровень; переход к следующему запрещён до подтверждённого зачёта предыдущего. На текущем этапе активен только третий класс. Экзаменационные задания, ответы и оценка выполняются на русском языке; иностранные языки, переводы и language-switching в школьный экзамен не входят.

Для третьего класса источник вопросов — `tests/fixtures/grade3_exam_31.json`. GUI recorder `tools/real_model_gui_recording.ps1` обязан отправить все 31 вопрос и сохранить ответы/видео. Автоматический валидатор — предварительный фильтр; итог требует проверки объяснений, смысла, логики, безопасности и отсутствия противоречий. Provider smoke — отдельный технический gate, а не оценка школьных знаний.

Порядок запуска: compileall → focused/full unit suite → provider technical smoke → packaged GUI grade-3 exam → ручная проверка полного transcript. К 5 классу переходить только после доказанного PASS третьего класса на текущей активной модели.


## Current model transition — 2026-12-07

The active model candidate is Gemma 3 4B IT Q4_K_M. Its immutable GGUF revision, file size, SHA-256, architecture metadata and license are recorded in `docs/MODEL_CATALOG.md`. The application starts with a 16,384-token context and 4,096-token output budget. Gemma-specific chat-template normalization is required for both managed-model selection and explicit model paths used by the packaged GUI.

### Forensic result: Local Model Smoke #422

- Run `47744940961`, job `146384489288`, tested SHA `ce1b7f1344f5f7bb43141315fe6553d0ede1d3d1`.
- Steps 1–13 succeeded; step 14 packaged GUI failed; artifact/report uploads 15–16 succeeded.
- The nine-section self-assessment did not reach inference. Context preflight rejected the full prompt at context 8,192 with 4,096 output reserved. Do not label this as a bad model answer.
- Provider diagnostics recorded an incorrect antonym («смелый» → «слабый») and a separate post-generation dictionary-guard refusal for missing vowels. These had been logged as diagnostic mismatches without failing the workflow.

### Required Gemma acceptance

1. Verify exact model bytes/hash and actual GGUF metadata.
2. Verify Gemma template rendering and system/turn normalization in provider and packaged GUI paths.
3. Require 8/8 repeated baseline raw-model Russian spelling/meaning probes to pass.
4. Separately require 8/8 final IvanBridge outputs to pass after the dictionary checker; preserve raw and final outputs in the transcript.
5. Verify arithmetic, memory/fact correction, multilingual turns, long-context extraction and the full nine-section self-assessment at 16K context.
6. Inspect the real GUI MP4 and both diagnostic/report artifacts; upload success alone is not content validation.
7. Treat hosted-runner RAM/speed as CI evidence only. Target-device compatibility remains unverified.

No Gemma runtime or packaged-GUI run has been executed after the migration. Source read-back/static consistency checks are not a runtime PASS. The next step is one user-launched manual Local Model Smoke run on the latest branch head; do not dispatch a duplicate.


## 2026-12-07 — Simplified school exam video cycle (supersedes prior school-assessment scope)

The user narrowed the real-model school check to one recorded GUI run only. The authoritative fixture is `tests/fixtures/school_exam_30.json`: exactly 30 Russian-language questions, in grade order 3, 5, 7, 9, 11; each grade has exactly two questions in Russian, mathematics, and history. No other subjects, multilingual tasks, memory probes, self-assessment, orthography training, or separate technical prompt suite are part of this school run.

The only intended entry point is the manual GitHub Actions workflow **Ivan AI school exam video**. It provisions the pinned Gemma 3 4B model and llama.cpp runtime, packages the Windows app, runs all 30 questions in the real GUI, and uploads one MP4 artifact. The old 31-question grade-three fixture and broad multi-workflow Learning Lab are no longer the active school-assessment plan.

Source changes committed on `integration/pr1-plus-ci-diagnostics`: fixture `49b218c`; recorder simplification `642bcb7` and recording-time adjustment `586d863`; single-video workflow `ed51bca`. Current code head at the time of this note: `586d863948b143c7ce4d9cd4ddd11891e2def392`.

Read-back confirms the fixture contains 30 questions with the exact required distribution, the recorder accepts only `school-exam`, and the workflow contains only the provisioning/build steps needed for the real GUI recording plus one MP4 upload. No Windows workflow has yet been run for this new configuration. Do not mark the exam PASS until the run completes and the video is reviewed.


## 2026-12-07 — Очистка старого тестового контура и исправление блокирующих дефектов

После перехода на 30-вопросный экзамен удалён прежний параллельный контур: workflow `windows-checks.yml`, `windows-package.yml`, `windows-gui-recording.yml`; оркестраторы `tools/learning_lab.py` и `tools/learning_lab_dispatch.py`; относящиеся к ним тесты; 31-вопросный файл 3-го класса; сценарий самооценки и его тестовые файлы/валидаторы. Сохранены приложение, отдельный workflow проверки runtime bundle, Basic Checks и новый единственный workflow школьного видеоэкзамена. Исторические записи в журналах не удалялись.

В журнале Basic Checks run `47793028575` (job `146539769164`) на SHA `f43520bbe19164964679a7107ae43a6528acebc1` выявлены 12 устаревших assertions и 2 ошибки импорта. Две ошибки импорта имели общую фактическую причину: в `tools/local_provider_smoke.py` инициализация `bridge` и `bridge_history` оказалась склеена в одну строку; исправлено разделением строк (commit `b98a29329f00eed32b53920cb3d663e6cf196951`). В `app/ivan_ai/main.py` создание RussianOrthographyChecker находилось вне защитного try: отсутствие словаря могло превратить необязательную диагностику в отказ валидного ответа; инициализация перенесена внутрь try (commit `794812558624df50c426e8120a22d8fd237e55ea`).

Обновлены проверки текущего response-style guidance и добавлен `tests/test_school_exam_contract.py`, проверяющий 30 вопросов, пять уровней, точное распределение предметов, сценарий GUI и единственный MP4 artifact. Удалены старые тесты, которые требовали удалённые сценарии Learning Lab/self-assessment. Исправлен expected pattern для задания 3-го класса о проверочном слове, чтобы принимать оба корректных порядка формулировки (commit `ece778d6b12714269f561ff939423c2542ae29df`).

Во время очистки автоматические CI-триггеры временно приостановлены, чтобы серия последовательных записей не создавала десятки отменённых запусков. Перед итоговой проверкой восстановить push/PR-триггеры только для ветки `integration/pr1-plus-ci-diagnostics`, выставить `cancel-in-progress: false`, включить `compileall app tests tools run_ivan_ai.py` и затем один полный unittest запуск. До результата этого единственного запуска Basic Checks не объявлять PASS. Новый школьный Windows/Gemma workflow также ещё не запускался; PASS по 30 вопросам не заявлен.


## 2026-12-07 — Итоговая проверка упрощённого тестового контура

После очистки и исправления последнего дефекта выполнен один полный Basic Checks run: `47794505367`, job `146544758579`, commit `c8a98a1befc67e173c429f893afb56b84fd85546`. Результат: **SUCCESS**. Прошли Python compileall для `app`, `tests`, `tools` и `run_ivan_ai.py`; проверка JavaScript; полный `unittest discover`: 309 тестов, 1 пропущен, ошибок и падений нет. В процессе выяснилось, что необязательная диагностика ответа пыталась JSON-сериализовать Mock metadata; добавлен `default=str`, после чего multiline diagnostics contract test прошёл. Устаревший frontend contract заменён проверкой новой 30-вопросной лестницы.

Состояние на этом checkpoint: новый школьный workflow подготовлен, но **реальный Windows/Gemma запуск ещё не выполнен**. Следующий и единственный необходимый пользовательский шаг — в GitHub Actions выбрать workflow `Иван AI — школьный тест (30 вопросов, видеозапись)`, ветку `integration/pr1-plus-ci-diagnostics` и один раз нажать Run workflow. Не запускать удалённые старые workflows; они удалены. После окончания скачать единственный MP4 artifact и проверить ответы по всем 30 вопросам. Не объявлять качество модели PASS до просмотра записи.

PR #3 остаётся Draft/open, merge не выполнялся. Текущий кодовый checkpoint перед этим документальным обновлением: `c8a98a1befc67e173c429f893afb56b84fd85546`.
