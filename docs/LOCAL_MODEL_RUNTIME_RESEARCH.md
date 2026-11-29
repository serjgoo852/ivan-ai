# Исследование локального runtime и модели

Дата исследования: 2026-11-29  
Статус: техническая оценка; runtime, версия и модель не утверждены и не подключены.

## 1. Кандидат runtime

Основной кандидат для первого прототипа — llama.cpp. Это нативная C/C++ библиотека с C API, CLI и server tooling; официальный build guide описывает CPU сборку и Windows x64, а также отдельные GPU backends. Это делает проект подходящим для проверки local-first архитектуры, но не означает, что он уже принят для релиза.

Официальные источники:
- Build guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md
- CLI options: https://github.com/ggml-org/llama.cpp/blob/master/tools/cli/README.md
- Multi-GPU: https://github.com/ggml-org/llama.cpp/blob/master/docs/multi-gpu.md
- GGUF specification: https://github.com/ggml-org/ggml/blob/master/docs/gguf.md

## 2. Предлагаемая последовательность

1. Сначала собрать и проверить CPU-only Windows x64 runtime на GitHub-hosted Windows runner.
2. Зафиксировать точный upstream commit/release, build flags, лицензии, DLL/runtime dependencies, размер и контрольные суммы.
3. Провести smoke test на маленькой лицензированной GGUF-модели в отдельной CI/test environment. Не скачивать и не устанавливать модель/runtime на пользовательский ПК без отдельного согласованного шага.
4. Измерить фактическую загрузочную/пиковую RAM, время загрузки, скорость генерации, CPU features, устойчивость на Windows и качество русских ответов.
5. Только после CPU baseline изучать GPU backend bundles. NVIDIA CUDA, Vulkan, Intel SYCL/OpenVINO и AMD HIP/ROCm имеют разные требования к SDK/драйверам и должны оцениваться отдельно.
6. Для первой интеграции предпочесть контролируемый локальный runtime, управляемый приложением. Если используется loopback HTTP endpoint, он должен слушать только 127.0.0.1, стартовать/останавливаться самим Иваном и не обращаться в сеть; прямой C API предпочтительнее, если упаковка и жизненный цикл окажутся надёжнее.

## 3. GGUF metadata и оценка KV cache

GGUF содержит architecture metadata и tensor metadata. Спецификация описывает общие и архитектурно-специфичные значения, включая block_count, embedding_length, attention.head_count, attention.head_count_kv, key_length и value_length. Они помогают понять архитектуру и потенциальный размер KV cache, но одной формулы «размер файла / параметр» недостаточно.

Фактический KV cache зависит от:
- архитектуры и количества attention blocks;
- количества KV heads и размеров K/V head;
- выбранных cache types K и V (например, f16 или quantized types);
- context length;
- количества одновременно активных sequences;
- runtime/backend, размещения KV cache на CPU/GPU и alignment/буферов реализации.

Текущая модель данных Иван хранит явный kv_cache_bytes_per_token. Его значение должно быть рассчитано/измерено для точной пары model + runtime version + K/V cache types, а не угадано. ModelProfile.context_tokens трактуется как context length одной активной sequence; parallel_sequences умножает KV-cache requirement. В будущем metadata loader может читать GGUF, но должен строго валидировать архитектуру, типы и обязательные поля; неизвестные архитектуры не должны получать оценку по догадке.

## 4. Что влияет на память в llama.cpp

По текущей CLI документации важны следующие параметры:
- --ctx-size: размер контекста; значение 0 загружает значение из модели, поэтому для предсказуемого resource profile нужен явный размер.
- --parallel: число параллельных sequences; в CLI default 1. KV cache масштабируется с количеством активных sequences.
- --cache-type-k и --cache-type-v: независимые типы хранения K и V; текущий default в документации — f16.
- --kv-offload: управляет offload KV cache; default включён.
- --n-gpu-layers: число слоёв, хранимых в VRAM; поддерживает auto/all/число.
- --device и --split-mode: выбор GPU и способ разделения; layer split распределяет слои и KV по GPU, tensor split помечен experimental.
- --fit и --fit-target: runtime может автоматически подгонять unset parameters под device memory; текущий default fit включён, default target margin указан как 1024 MiB на устройство.

Эти значения меняются между версиями runtime. Перед pinning версии следует перепроверить CLI именно выбранного release. Runtime auto-fit можно использовать как дополнительную защиту, но не вместо аппаратного профиля и заранее заданного безопасного контекста/резервов.

## 5. Правила memory planning для Ивана

### CPU-only profile
Консервативная оценка system RAM должна учитывать:
- веса, реально resident в host RAM;
- runtime и compute/scratch buffers;
- KV cache для выбранных context length, cache types и parallel sequences;
- batch/ubatch и другие runtime buffers;
- Windows, desktop UI и запас безопасности.

Текущая функция ModelProfile.estimated_ram_mb покрывает явные weights_ram_mb + runtime_overhead_ram_mb + KV cache. Это только базовая CPU-side оценка; runtime_overhead должен включать известные scratch/batch buffers. Это не измерение фактического пика, пока не выполнен smoke test.

### GPU-offload profile
GPU оценка должна быть отдельной от CPU RAM:
- per-device weights, offloaded layers и возможное разделение по устройствам;
- KV cache, если он offloaded;
- compute/work buffers и runtime overhead;
- OS-provided local memory Budget и текущий CurrentUsage данного процесса;
- динамический safety margin и повторное чтение budget непосредственно перед загрузкой модели.

Dedicated video memory — физическая характеристика адаптера; DXGI Budget — динамический лимит, назначенный ОС процессу; CurrentUsage — использование памяти этим процессом. Они не взаимозаменяемы. На момент планирования остаток в пределах текущего бюджета можно оценивать ориентировочно как Budget минус CurrentUsage, но budget динамичен и может измениться. Не планировать GPU загрузку по одному значению dedicated VRAM.

Для multi-GPU llama.cpp layer split распределяет слои и KV между устройствами; tensor split остаётся experimental. Для первого прототипа multi-GPU не требуется.

## 6. Решения, которые пока не приняты

- Точная версия llama.cpp и способ поставки runtime.
- Прямой C API против управляемого дочернего процесса/loopback.
- Конкретная GGUF модель и квантование.
- CPU instruction baseline и матрица runtime binaries.
- GPU backend bundle policy, драйверные ограничения и per-device offload.
- Размер/тип тестовой модели и benchmark thresholds.
- Включать ли модель в установщик или загружать её во время предварительной установки.

До принятия этих решений не добавлять runtime/model в пользовательский пакет и не заявлять offline inference готовым.


## Existing CI smoke test workflow — audit 2026-11-29

- Already present: .github/workflows/local-model-smoke-test.yml. Trigger is workflow_dispatch only; no run was found/started during this work session. Do not create another copy.
- It pins llama.cpp tag v1.1.0 and builds Windows x64 CPU CLI with GGML_NATIVE=OFF and OpenMP enabled. The official v1.1.0 release was published 2026-11-26: https://github.com/ggml-org/llama.cpp/releases/tag/v1.1.0.
- It downloads ggml-org/Qwen3-0.6B-GGUF/Qwen3-0.6B-Q4_0.gguf to the GitHub-hosted Windows runner only, checks SHA-256 da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4, then blocks outbound traffic for llama-cli with Windows Firewall and checks for non-empty Cyrillic output. The CLI invocation explicitly sets --parallel 1, --n-gpu-layers 0, --single-turn and --offline: CPU-only, one sequence, one response then exit, and no runtime network access. Model page lists Apache-2.0 and Q4_0 file size around 429 MB: https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF ; file checksum details: https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/blob/main/Qwen3-0.6B-Q4_0.gguf.
- This is a smoke-test only. It does not validate Ivan AI integration, full offline app behavior, GUI, user-device speed, or final model quality. Do not describe the runtime as product-approved based on this workflow.
- Next: trigger the existing workflow manually in GitHub Actions and inspect the report; no model/runtime has been downloaded to the user's PC.


## Candidate decision — 2026-11-29

- User selected Qwen3-1.7B Q4_K_M as the primary candidate for the next Ivan AI prototype stage after smoke run 46244128649 passed 5/5 deterministic Russian checks. Model file SHA-256: `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5`.
- Same-run baseline Qwen3-0.6B passed 4/5; its direction answer missed the exact required output prefix. Candidate 1.7B peak working set was 1,933,103,104 bytes (~1,843.6 MiB) and total five-task elapsed time 24.498 s on a GitHub-hosted Windows CPU runner.
- Status is **selected for next prototype evaluation**, not product/release approval. Five deterministic prompts do not establish broad conversational quality. Do not add to installer or download to user's PC yet.
- Next gates: expand Russian conversational/instruction tests; inspect actual GGUF metadata and supported context; define runtime lifecycle, offline/network boundaries and memory budget; then, with separate user approval, test on ASUS X751SA. CI runner metrics are not device metrics.
- Artifact and logs: https://github.com/serjgoo852/ivan-ai/actions/runs/46244128649
