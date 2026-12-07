# Active local model catalog

This file records the single active model candidate. A pinned download manifest is not proof of conversational quality or target-device compatibility.

## Gemma 3 4B IT — Q4_K_M

| Field | Verified value |
|---|---|
| Model | Google Gemma 3 4B Instruction Tuned |
| GGUF source | [bartowski/google_gemma-3-4b-it-GGUF](https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF) |
| Immutable source revision | `aacc4e309559a829f07b79687968a3a4b003b212` |
| File | `google_gemma-3-4b-it-Q4_K_M.gguf` |
| Exact file size | 2,489,758,112 bytes (about 2.49 GB) |
| SHA-256 | `4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94` |
| GGUF architecture | `gemma3` |
| Model context capacity | 131,072 tokens |
| App's initial CPU context profile | 16,384 tokens; output budget 4,096 tokens |
| Model architecture reference | 34 layers, 8 attention heads, 4 KV heads |
| License | Google Gemma Terms of Use; not Apache-2.0 |

File evidence: [immutable file record, exact size and SHA-256](https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF/blob/aacc4e309559a829f07b79687968a3a4b003b212/google_gemma-3-4b-it-Q4_K_M.gguf).

Google's Gemma 3 model card documents 128K context for 4B, 12B and 27B models and multilingual training across more than 140 languages: [Gemma 3 model card](https://gemma.ai/models/gemma-3/). These are model-family specifications, not a guarantee of quality in every language or on a particular PC.

### Hardware and quality status

- The 2.49 GB file size is storage use only; it is not the full runtime RAM requirement.
- The application's initial 16K context is intentionally lower than the model's 128K maximum to control memory use on CPU-only Windows systems.
- A GitHub-hosted Windows run can measure model process working set and speed, but it cannot certify compatibility with the user's laptop.
- The target device has an 8 GB RAM upgrade planned. Actual memory pressure, load time, tokens/second, stability and long-dialogue quality remain unverified on that device.
- Do not install or download the model onto the user's ASUS laptop without separate explicit permission.
- The next model gate must include Russian spelling, grammar, meaning preservation, fact updates, long context, multilingual handling, server lifecycle and packaged GUI evidence. A green infrastructure check alone is not language-quality approval.

### Licensing and user notice

Gemma is governed by the [Gemma Terms of Use](https://gemma.ai/resources/terms/) and the incorporated [Gemma Prohibited Use Policy](https://gemma.ai/resources/prohibited_use_policy/). The model download confirmation displays both links. Do not redistribute a copy of the model or a derivative in an installer unless the distribution package also satisfies the Gemma redistribution conditions, including providing recipients a copy of the Terms, the required use restrictions and the required Notice text.

Required Notice text for any distribution of Gemma weights:
`Gemma is provided under and subject to the Gemma Terms of Use found at gemma.ai/resources/terms`.

No model weights are bundled into this repository or installer by this manifest; the application downloads the pinned file only after user confirmation and verifies its exact size and SHA-256.
