# Russian orthography preparation before knowledge exams

## Purpose

Gemma 3 4B must not be sent to the grade-three knowledge exam while basic Russian spelling and written-form accuracy remain weak. Orthography is now a separate prerequisite stage, not a few extra questions inside the school-knowledge exam.

## Important technical distinction

The pinned Gemma candidate `google_gemma-3-4b-it-Q4_K_M.gguf` will be an inference artifact once downloaded and verified; it is not yet confirmed on the target device. Sending lessons, adding examples to a prompt, or running practice conversations does **not** update its model weights. Such prompting can improve answers only while the examples remain in the active context. A durable learned capability requires a real supervised fine-tuning (SFT) step on the original trainable model weights (or an explicitly documented alternative), followed by export/quantization and independent evaluation.

Do not claim that Gemma 3 4B has been trained merely because this corpus exists or a prompt-based exercise passes.

## Current corpus

Seed dataset: `data/training/ru_orthography_seed.jsonl` (24 supervised examples).

The examples cover:
- unstressed vowels and checking words;
- dictionary spellings;
- жи–ши, ча–ща, чу–щу;
- paired consonants at word endings;
- grammatical agreement and inflection;
- verb forms;
- capital letters, sentence boundaries and commas;
- cautious behavior when spelling cannot be verified.

Each JSONL record contains a user request and a canonical Russian response with a short explanation. The seed is a starting point for dataset development, not a complete Russian-language corpus and not a substitute for an authoritative dictionary or school curriculum review.

## Required training sequence

1. **Corpus audit (no model exam):** review every training pair for spelling, grammar, rule accuracy, ambiguity, and age-appropriate explanations. Add counterexamples and varied contexts; remove duplicates and accidental label noise.
2. **Expand the corpus:** build a balanced set across spelling rules, morphology, punctuation, sentence construction, common homophones, and error correction. Keep a held-out evaluation set separate from training examples. Never train on the held-out answers.
3. **Choose a real training route:** obtain the matching original, trainable Gemma 3 4B base/instruct weights and a compatible training stack. The current Q4_K_M GGUF alone is not a suitable source for standard LoRA/SFT training. Do not start a resource-heavy run on the constrained Windows runner or the user's ASUS.
4. **Fine-tune:** train an adapter (for example LoRA/QLoRA if the chosen base and hardware support it), track exact dataset revision, base-model revision, hyperparameters, and training logs. No purchase or paid VM is authorized by this document.
5. **Export and verify:** merge or apply the adapter as supported, export a compatible model, quantize only after training, and record SHA-256. Keep the previous model available for rollback.
6. **Orthography practice phase:** before any knowledge exam, run a separate teaching/practice workflow with feedback and repeated varied examples. Practice data must not be the held-out evaluation set.
7. **Orthography qualification:** only after training/practice, run a hidden held-out orthography evaluation. Check exact spelling, inflection, agreement, punctuation, and full-sentence quality. Preserve raw UTF-8 output and transcripts. No grade-three knowledge exam until this gate passes.
8. **Grade-three knowledge exam:** only after the orthography gate is explicitly marked PASS; retain the existing 31-question exam unchanged.

## Evaluation rules

- Do not silently relax expected answers to make the model pass.
- Distinguish model mistakes from bad/ambiguous prompts and overly narrow graders.
- Accept valid synonyms and grammatical variants only when they are genuinely correct; document the accepted forms.
- A spelling check must inspect the full answer, not only whether one expected substring appears.
- Record every misspelling verbatim, corrected form, rule, recurrence count, and whether the same error reappears in a new context.
- Store raw model text in UTF-8; terminal rendering (including black square glyphs) is a separate observability issue and must not be mistaken for the actual model output.

## Russian language reference layer — 2026-12-05

The orthography training corpus is now part of a broader Russian-language reference design:

- `docs/RUSSIAN_LANGUAGE_REFERENCE.md` — baseline rules for spelling, morphology, syntax, punctuation, orthoepy, stress and pronunciation.
- `docs/RUSSIAN_LANGUAGE_SYSTEM_INSTRUCTION.md` — mandatory model-facing policy, explicitly marked as specification-only until safely wired into runtime.
- `data/dictionaries/README.md` — schema, provenance, licensing and import contract for real dictionary datasets.
- `data/dictionaries/ru_pronunciation_seed.jsonl` — a tiny manually authored stress seed; all entries are marked `seed_unverified` and must not be presented as an authoritative dictionary.
- Existing `data/training/ru_orthography_seed.jsonl` remains a 24-example supervised seed. Existing `tests/fixtures/russian_orthography_training_22.json` remains the separate 22-turn memory-plus-orthography practice scenario.

The practice scenario is useful for observing model behavior, but it does not itself query a dictionary, validate every generated sentence, or modify model weights. A future runtime implementation must provide deterministic dictionary lookup and a post-generation checker, then prove the behavior with unit tests and real-Gemma 3 A/B runs.

## Current status — 2026-12-05

- Seed corpus created: 24 examples. **DATASET SEED ONLY; NOT MODEL-TRAINED.**
- The existing smoke test's four-item orthography A/B probe is diagnostic only; it is not a teaching stage and its system-prompt self-check did not establish durable learning.
- No fine-tuning job has been run. No model weights have changed.
- No grade-three knowledge exam may be launched until the separate orthography qualification gate passes.
- Next action: audit and expand the seed corpus, then establish a feasible training route using trainable source weights and authorized compute. Do not use the user's ASUS and do not incur paid infrastructure without explicit approval.
