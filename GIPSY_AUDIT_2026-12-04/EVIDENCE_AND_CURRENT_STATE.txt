# Evidence / текущее состояние на 2026-12-04

## Источники
Основные источники — приложенные копии четырёх проектных документов, исходников и workflow в этой папке. Текущие файлы получены из ветки `integration/pr1-plus-ci-diagnostics`. PR #3 проверен через GitHub: OPEN, DRAFT, NOT MERGED; base `main` SHA `e1d91a4db563a71ade87758d878324ca0b9995c2`; PR head SHA `0f52b4fc1ff07cbd35cb2ec6f3edaa709e80ddad`. Не путать PR head SHA с последним упомянутым в Notebook code commit `9e7774d34c489d0eb0a9df7071f35081f3e04c07`.

## Последняя контрольная точка в Notebook
Notebook указывает checkpoint 0232 IN PROGRESS: восстановление/проверка diagnostic harness и безопасная квалификация орфографического корректора. Следующий шаг в последних записях: разобрать полный #357 artifact/transcript, проверить seed corpus, затем отдельно проверить совместимость qwen35 с runtime. Grade-three knowledge exam остаётся заблокирован до PASS на отдельной отложенной орфографической выборке.

## Зафиксированные наблюдения
- Local Model Smoke #357: run `47288130289`, job `144893673650`, tested SHA `e781c608acee3d08eb3bbd53e051fd0964fc55bd`; в актуальных записях Work Log и Error Prevention Register указан FAILURE.
- Work Log / Error Prevention Register описывают ошибку `NameError: DiagnosticChatProvider is not defined` в `tools/local_provider_smoke.py`, около line 1006, после первых девяти успешных шагов. GUI steps были пропущены.
- В тех же документах записаны ошибки модели при temperature 0.0: искажённые «с**к**бака», «тр**ё**ва»; замена «минеральные вещества» на «минеральные соли»; антоним «смелый» → «слабый». Self-check не устранил все ошибки.
- Work Log говорит, что DiagnosticChatProvider был добавлен в commit `9e7774d34c489d0eb0a9df7071f35081f3e04c07`; реальный retest этого фикса не подтверждён.
- В конце Notebook присутствует более позднее утверждение, что в скрипте не было доказательств отсутствия класса и что причиной мог быть только ProviderRequestCapture. Это противоречит Work Log и Error Prevention Register. Аудитор должен разрешить конфликт по фактическому файлу на tested SHA и полному raw log, а не выбирать удобную версию.
- Candidate `loqira/Qwen3.5-0.8B-GEC-KAZ-RUS-ENG`: модель-корректор RU/EN/KK, GGUF Q4_0 около 563 MB, заявлена Apache-2.0. Runtime pin llama.cpp v1.1.0; поддержка архитектуры qwen35 не подтверждена. Не интегрирована.
- `data/training/ru_orthography_seed.jsonl` содержит 24 примера и является только seed corpus. Fine-tuning не проводился; веса Qwen3-4B не менялись.
- Никаких оснований объявлять grade 3 PASS или начинать grade 5 нет.

## Ограничения
- Не подтверждены текущий локальный runtime retest commit 9e7774d, unit suite, полный новый Qwen inference, совместимость qwen35, качество расширенного SFT и held-out orthography score.
- Не запускать workflow, не скачивать модель, не менять код/веса, не использовать платные ресурсы или ASUS в рамках этого аудита.
- Не трогать PRIZORA и Android; не менять voice UI/TTS/ASR; не объединять PR #3.

## Противоречия и вопросы к источникам
1. Notebook поздняя запись оспаривает NameError; Work Log и Error Prevention Register утверждают, что NameError был фактически зафиксирован в raw log.
2. Notebook указывает code commit 9e7774d..., а PR metadata head на момент подготовки — 0f52b4f...; проверить ancestry и точный tested SHA.
3. Разные старые сводки в документах содержат более ранние run/checkpoint статусы; приоритет отдавать последним датированным записям и первичным артефактам.
4. Не считать 24 seed examples обучением модели.
