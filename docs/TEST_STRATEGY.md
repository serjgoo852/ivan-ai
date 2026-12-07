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
