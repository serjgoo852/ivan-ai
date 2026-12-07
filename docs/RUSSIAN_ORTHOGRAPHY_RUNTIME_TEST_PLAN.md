# Russian orthography runtime test plan

**Status: PREPARED / NOT RUN.** This plan does not imply a dictionary is installed or that production answers are being checked.

## Objective

Prove that the actual Windows production chat path can load a pinned Russian Hunspell dictionary, inspect generated Russian text, identify spelling errors without damaging valid text, and report a verifiable check result. Keep orthographic lookup separate from contextual/semantic validation.

## Current blockers

- `IvanBridge.chat()` currently returns the provider answer directly; no post-generation checker exists.
- The Russian system instruction is specification-only and is not loaded by ordinary production turns.
- `data/dictionaries/` has no Hunspell `.aff/.dic` pair.
- The candidate engine/dictionary pair has not passed compatibility testing and SHA-256 has not been calculated.
- The seven pronunciation seeds are unverified and are not an orthographic dictionary.

## Candidate inputs to pin before implementation

- Data: LibreOffice/dictionaries revision `79195b017e6d70151337856c59e7d13d311d6630`, `ru_RU/ru_RU.aff` blob `b6bef6d261914c579542b59c89dd03b83ae5927c` (71,236 bytes), `ru_RU/ru_RU.dic` blob `e5cfd3614c2303be12da481198b5d914e592da9c` (3,473,191 bytes). License notice: BSD-style terms in upstream `README_ru_RU.txt`.
- Engine: Spylls source commit `9a0d201c4c375ef02205164013c1650980f7dad1` (0.1.7). Upstream README/LICENSE state MPL-2.0; setup.py MIT classifier conflicts. Use exact source pin and MPL notices if adopted; do not treat PyPI classifier as authoritative.
- Before bundling: calculate SHA-256 for both data files and verify exact file bytes against the pinned upstream revision.

## Test stages

### A. Dictionary/engine compatibility (deterministic, no model)

1. Install the pinned engine source in a clean Windows Python environment.
2. Load the exact `.aff/.dic` pair from a read-only application resource path.
3. Record engine version/commit, dictionary revision, SHA-256, load duration, dictionary entry count if exposed, and exceptions.
4. Verify accepted inflections and rejected misspellings from the fixture.
5. Verify suggestion API output for each typo; record actual suggestions rather than assuming them.
6. Verify Unicode handling, ё/е policy, hyphenated forms, capitalization, and affix expansion.
7. Fail closed if assets are missing, checksum differs, encoding is invalid, or parser fails. Never silently mark the dictionary as ready.

### B. Production bridge contract (fake provider + real dictionary)

1. Inject a deterministic fake provider and the real dictionary checker into the actual `IvanBridge` path.
2. Prove a Russian answer is checked after generation and before return.
3. Prove English, German, French, Spanish and Arabic answers do not pass through the Russian checker.
4. Preserve URLs, email addresses, code spans, numbers, user-provided quotations, and proper names; unknown words are `unverified`, not automatically wrong.
5. A dictionary suggestion is evidence only. Do not replace an ambiguous or valid word automatically.
6. If the checker is unavailable, the answer may be returned unchanged with an explicit unavailable status; Ivan must not claim dictionary verification.
7. Verify no change to conversation history, user facts, dates, amounts, names, or response language.

### C. Context-confusable cases

Hunspell cannot distinguish a valid word used incorrectly in context. Test these separately and do not attribute success to dictionary lookup:

- `Моя семя живёт в другом городе.` — `семя` is a valid dictionary form but conflicts with intended `семья` and agreement.
- `У меня выросло новое семя.` — `семя` is valid and correct; it must not be changed to `семья`.
- `На яблоне созрел плод.` — valid `плод`; contrast with `плот` in a context requiring fruit.
- `Открой люк в подвале.` — valid `люк`; contrast with `лук` in the same context.

A separate context validator must show its evidence and preserve meaning. Until that layer exists, ambiguous valid-word substitutions remain an explicit limitation.

### D. Real Gemma 3 4B A/B

1. Use the same pinned Gemma 3 4B model, identical prompts/history, temperature, seed and output budget for baseline and checker-enabled variants.
2. Run the existing `tests/fixtures/russian_orthography_training_22.json` scenario plus the additional runtime fixture.
3. Save raw UTF-8 model output before checking, checked output, token-level findings, suggestions, correction decisions, and final output.
4. Compare spelling error count, false-positive count, semantic changes, preserved facts, latency and memory.
5. Review the full transcript and packaged Windows MP4; no grading from the first line only.

## Acceptance gates

- Exact pinned assets load and both SHA-256 values match.
- All confirmed typo cases are flagged by the dictionary; valid inflections and negative controls are not falsely corrected.
- Non-Russian content is not checked with Russian rules.
- Unknown/proper-name/URL/code tokens are never silently rewritten.
- Context-confusable pairs are not counted as dictionary wins; no automatic replacement without separate context evidence.
- No change to facts, numbers, names, dates, language or intended meaning.
- Unit/contract suite passes before any real-model run.
- Real Gemma 3 4B A/B demonstrates a measurable reduction in spelling errors with zero accepted semantic regressions. Otherwise the gate remains FAIL/PENDING.

## Explicit non-goals

- This test does not train or fine-tune Gemma 3.
- This test does not qualify the grade-three knowledge exam.
- No model, sampling, installer, or ASUS changes are authorized by this test plan.


### Required separation of model and application results

For each baseline Russian prompt, retain both:
- **Raw model output** from the local provider before IvanBridge post-processing.
- **Final application output** after the Russian dictionary/orthography checker and any retry.

The Gemma smoke gate requires 8/8 repeated baseline raw-model results to be semantically and orthographically correct, and separately requires 8/8 final IvanBridge results to pass. A refusal generated by the post-processing guard must not be attributed to the model; an incorrect raw completion must not be hidden by the guard. Diagnostic reference-policy A/B results are evidence only and are not described as production behavior.
