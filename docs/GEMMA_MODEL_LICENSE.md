# Gemma 3 model licensing and distribution boundary

## Active asset

- Base model: Google Gemma 3 4B Instruction Tuned.
- GGUF conversion: bartowski/google_gemma-3-4b-it-GGUF.
- File: `google_gemma-3-4b-it-Q4_K_M.gguf`.
- Immutable source revision: `aacc4e309559a829f07b79687968a3a4b003b212`.
- SHA-256: `4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94`.

## Governing terms

Gemma is governed by Google's [Gemma Terms of Use](https://gemma.ai/resources/terms/) and [Gemma Prohibited Use Policy](https://gemma.ai/resources/prohibited_use_policy/). The license is not Apache-2.0. The model-management UI exposes both links and displays them in the download confirmation.

The current manifest does not bundle model weights into the repository or installer. It downloads the pinned third-party GGUF directly from Hugging Face after user confirmation, then checks exact file size and SHA-256. The application must not modify the downloaded model file.

## Mandatory release gate before redistributing weights

If a future installer, update package, mirror, or other Ivan AI distribution includes Gemma weights or a derivative, the release owner must first:

1. Include a copy of the then-current Gemma Terms of Use with the distribution.
2. Make the Gemma Section 3.2 use restrictions enforceable for every recipient under the agreement governing use/distribution.
3. Include the required Gemma Notice text in the distribution.
4. Re-check the current Prohibited Use Policy and any attribution/notice obligations at release time.
5. Have the final packaging and legal text reviewed before publishing.

Do not treat a hyperlink alone as satisfying the copy-of-terms requirement for a distribution that includes model weights.

## Required Notice

The required notice text is stored in [licenses/GEMMA_NOTICE.txt](../licenses/GEMMA_NOTICE.txt). Keep it verbatim if model weights are ever redistributed.
