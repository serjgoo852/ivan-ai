# Local model integration plan — Gemma 3 4B IT

## Active model profile

- Model: Google Gemma 3 4B Instruction Tuned.
- GGUF: `bartowski/google_gemma-3-4b-it-GGUF`.
- File: `google_gemma-3-4b-it-Q4_K_M.gguf`.
- Immutable source revision: `aacc4e309559a829f07b79687968a3a4b003b212`.
- Size: 2,489,758,112 bytes.
- SHA-256: `4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94`.
- GGUF architecture: `gemma3`; expected context metadata 131,072; 34 transformer layers; 8 attention heads; 4 KV heads.
- Initial CPU profile: context 16,384, output budget 4,096, one active sequence, no GPU layers.
- License: Google Gemma Terms of Use and Prohibited Use Policy. This is not Apache-2.0.

The model file identity is pinned to an immutable Hugging Face revision. Never use a moving `main` URL for a production download.

## Runtime and storage boundaries

- Keep llama.cpp as an application-owned child process bound only to loopback.
- Generate a random per-process API key; never expose the server to LAN interfaces.
- Verify the model SHA-256 before launch and keep model files below the managed user-data root.
- Download only after an explicit user confirmation showing exact file size, license terms and acceptable-use policy.
- Resume interrupted downloads safely, verify exact byte count and SHA-256, then atomically promote the staged file.
- Never silently overwrite a model, silently switch models, or fall back to a remote provider when local mode fails.
- Remove only the explicitly retired model files and stale selection state during upgrade; do not delete arbitrary user files or external model paths.
- Do not bundle model weights into the installer unless the Gemma redistribution conditions are implemented and reviewed.

## Context and memory policy

Gemma 3 4B supports a model context capacity of 131,072 tokens. That is not a suitable default for an 8 GB CPU-only Windows laptop. The initial application profile is 16,384 tokens with a 4,096-token output budget. This profile is a testable starting point, not a hardware guarantee. Keep context bounded until real memory and latency measurements justify a change.

Record model file size, process peak working set, system available memory, load time, first-token latency, sustained token rate, context usage, and shutdown behavior. A hosted CI runner's working set is not a target-device measurement.

## Acceptance gates

1. Verify the immutable file size and SHA-256.
2. Parse the actual GGUF and verify architecture, context length, layer count and attention metadata.
3. Build and verify the pinned llama.cpp Windows CPU runtime and every CLI/server option used by the tests.
4. Run deterministic arithmetic, language and instruction-following smoke tests with network access blocked for inference.
5. Run the production LocalLlamaServerProvider lifecycle, loopback binding, API-key rejection/acceptance and clean shutdown tests.
6. Run Russian orthography and grammar probes under the production language policy. Every required production-policy probe must pass; a logged mismatch cannot be treated as informational PASS.
7. Run multi-turn memory, fact correction, long-context and multilingual dialogue tests.
8. Run the packaged desktop GUI with the real Gemma file, verify the nine-section self-assessment completes within the 16K context profile, inspect its content, and inspect the MP4/evidence artifacts.
9. Only after CI evidence is complete, consider a separate target-device test. Do not access the user's ASUS laptop without explicit permission.

## License

- Terms: https://gemma.ai/resources/terms/
- Prohibited Use Policy: https://gemma.ai/resources/prohibited_use_policy/
- Required distribution Notice: `Gemma is provided under and subject to the Gemma Terms of Use found at gemma.ai/resources/terms`.

The user-facing download confirmation must display the terms and prohibited-use links before the download begins. Any future redistribution must include a copy of the Gemma Terms, make the Section 3.2 restrictions enforceable for recipients, and ship the required Notice text.
