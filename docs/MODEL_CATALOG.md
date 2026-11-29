# Preliminary local model catalog

This is an evidence register, not an approved installer manifest. A model must not be offered for automatic installation until its target-hardware memory, speed, and stability measurements are recorded.

## Candidates already exercised in CI

| Model file | Published file size | SHA-256 | License | Current evidence | Status |
|---|---:|---|---|---|---|
| Qwen3-0.6B-Q4_0.gguf | 429 MB | `da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4` | Apache-2.0 | 4/5 deterministic Russian checks in completed CI baseline; exact output-format check failed | Baseline only; not a production recommendation |
| Qwen3-1.7B-Q4_K_M.gguf | 1.28 GB | `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5` | Apache-2.0 | 5/5 deterministic Russian checks and real LocalLlamaServerProvider E2E on GitHub-hosted Windows runner | Leading technical candidate; not approved for target hardware |

Sources:
- [ggml-org/Qwen3-0.6B-GGUF model card](https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF) — repository license and model metadata.
- [Qwen3-0.6B-Q4_0.gguf file details](https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/blob/main/Qwen3-0.6B-Q4_0.gguf) — 429 MB file and SHA-256.
- [ggml-org/Qwen3-1.7B-GGUF model card](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF) — Apache-2.0 license and quantization sizes.
- [Qwen3-1.7B-Q4_K_M.gguf file details](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/blob/main/Qwen3-1.7B-Q4_K_M.gguf) — 1.28 GB file and SHA-256.
- [llama.cpp source repository](https://github.com/ggml-org/llama.cpp) — runtime source; its current LICENSE is MIT.

## Measurements deliberately not inferred

No model profile in this register claims a minimum or recommended system RAM, available RAM, CPU instruction-set requirement, generation speed, or ASUS X751SA compatibility. The previous CI peak working-set value was measured for a separate llama-cli process on a GitHub-hosted runner; it is not a full desktop-app memory measurement and must not be copied into a target-device profile.

Before an executable profile can be added to `app/ivan_ai/hardware.py`, collect and record:
- runtime + model + GUI peak working set during representative multi-turn chat;
- minimum available RAM and stable context size under memory pressure;
- CPU architecture and required instruction-set compatibility;
- model load time, first-token latency, and sustained token rate;
- disk space for download, temporary file, verified final file, and rollback;
- exact runtime release, model URL, file size, SHA-256, and license notices.

Qwen3-1.7B Q4_K_M remains the stronger CI candidate, not a final production model. No model is downloaded or installed on the user's ASUS X751SA by this catalog.
