# Индекс приложенных файлов и назначение

Все копии ниже получены из ветки `integration/pr1-plus-ci-diagnostics` на момент подготовки пакета. Для каждого файла сохранено исходное содержимое; суффикс `.txt` используется только для удобной передачи текстового исходника. Сопоставляйте с оригиналом по пути в имени.

## Проектные документы
- `docs_PROJECT_NOTEBOOK.md` — инструкции, checkpoints и устойчивое состояние.
- `docs_WORK_LOG.md` — подробная история работ, тестов, run/job IDs и результатов.
- `docs_CONVERSATION_LOG.md` — пользовательские решения и ограничения.
- `docs_ERROR_PREVENTION_REGISTER.md` — каталог дефектов, причин, исправлений и регрессионных запретов.

## Основной код
- `source_app_ivan_ai_main.py.txt` — сборка prompt/context/history и основной путь диалога.
- `source_app_ivan_ai_providers.py.txt` — provider implementations и локальный HTTP/server path.
- `source_tools_local_provider_smoke.py.txt` — Local Model Smoke, диагностические A/B сценарии и проверки.
- `source_tests_test_main.py.txt` — unit/regression tests основного диалогового слоя.

## Обучение и runtime
- `data_ru_orthography_seed.jsonl` — текущие 24 seed-примера, не обученная модель.
- `docs_RUSSIAN_ORTHOGRAPHY_TRAINING.md` — спецификация обучения и gate.
- `docs_LEARNING_LAB.md` — границы Learning Lab и фиксация evidence.
- `workflow_local-model-smoke-test.yml` — реальный workflow smoke test.

Пакет — статический снимок файлов, а не исполняемая среда. Время подготовки и точные blob SHA каждого файла можно проверить в GitHub по соответствующему пути и ветке.