# Preliminary local model catalog

This is an evidence register, not an approved installer manifest. A model must not be offered for automatic installation until its target-hardware memory, speed, and stability measurements are recorded.

## Candidates already exercised in CI

| Model file | Published file size | SHA-256 | License | Current evidence | Status |
|---|---:|---|---|---|---|
| Qwen3-0.6B-Q4_0.gguf | 428,970,080 bytes (429 MB) | `da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4` | Apache-2.0 | 4/5 deterministic Russian checks in completed CI baseline; exact output-format check failed | Baseline only; not a production recommendation |
| Qwen3-1.7B-Q4_K_M.gguf | 1,282,439,264 bytes (1.28 GB) | `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5` | Apache-2.0 | 5/5 deterministic Russian checks and real LocalLlamaServerProvider E2E on GitHub-hosted Windows runner | Leading technical candidate; not approved for target hardware |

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

## Additional verified CI measurements (2026-11-30)

The completed real-model run `46278931754` recorded the peak working set of the separate `llama-cli` inference process on a GitHub-hosted Windows runner:

| Candidate | Peak llama-cli working set | Short Russian instruction checks |
|---|---:|---:|
| Qwen3-0.6B Q4_0 | 820,506,624 bytes | 4/5 |
| Qwen3-1.7B Q4_K_M | 1,931,599,872 bytes | 5/5 |

These figures are **not** whole desktop-application memory measurements, minimum system RAM requirements, or measurements on the user's ASUS X751SA. They must not be used as device compatibility claims. The 1.7B model also passed the real packaged-GUI arithmetic smoke test, local provider lifecycle, loopback-only server binding, API-key rejection/acceptance, and clean shutdown. This remains a smoke gate, not a full language-quality approval.


## Pinned download manifest

The exact file sizes and hashes are pinned in `app/ivan_ai/model_manifest.py`. The two entries are still candidates only; importing the manifest does not download anything, and no UI currently invokes the downloader.

The source is the ggml-org Hugging Face repository. The redirect allowlist follows the current official Hub download documentation and includes the documented US/EU Xet and CDN hosts. Hugging Face explicitly notes that these hosts may change; update the allowlist from the official documentation / machine-readable metadata before a future release rather than silently broadening it to arbitrary hosts.

- Qwen3-0.6B pointer metadata: size 428,970,080 bytes and SHA-256 `da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4`.
- Qwen3-1.7B pointer metadata: size 1,282,439,264 bytes and SHA-256 `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5`.
- Official download redirect host guidance: `https://huggingface.co/docs/hub/models-downloading`; machine-readable metadata: `https://huggingface.co/.well-known/meta.json`.



Both model source URLs are pinned to immutable Hugging Face revisions, not the moving `main` branch:
- Qwen3-0.6B: `a41486f827d17edd055fe6b3b0ba3f8d427c0519`
- Qwen3-1.7B: `daeb8e2d528a760970442092f6bf1e55c3b659eb`

This makes the manifest's URL, expected byte count, and SHA-256 a single immutable file identity. A future model update must be a reviewed manifest change with new metadata and tests.


## Qwen3-4B Q4_K_M — exploratory candidate (not approved)

- Source: [ggml-org/Qwen3-4B-GGUF](https://huggingface.co/ggml-org/Qwen3-4B-GGUF)
- Immutable revision: `2f3b082b1356a6123f7ed71e65aea340da25d53c`
- File: `Qwen3-4B-Q4_K_M.gguf`
- Size: 2,497,280,640 bytes (about 2.50 GB)
- SHA-256: `ab27b9bfa375a178d6cba48f3ad892b94b7739659dcc7aae8058ce0ffed6b328`
- License: Apache-2.0
- Evidence source: [immutable file record and checksum](https://huggingface.co/ggml-org/Qwen3-4B-GGUF/blob/2f3b082b1356a6123f7ed71e65aea340da25d53c/Qwen3-4B-Q4_K_M.gguf)
- Status: candidate for CI-only comparative quality/resource testing. Not in `model_manifest.py`, not approved for user download, not measured on ASUS X751SA. Do not infer target-device compatibility from model size or cloud runner metrics.
