# Ivan Learning Lab

Ivan Learning Lab is the unified test and regression-reporting entry point for Ivan AI. It is an overlay on the existing project tests and real local-model smoke; it does not train model weights.

## Entry point

Run from the repository root:

```powershell
# Fast project regression suite
python tools/learning_lab.py run --suite unit

# Full sequential run: unit suite first; Qwen3-4B starts only if unit suite passes
python tools/learning_lab.py run --suite all --runtime .\runtime\llama-server.exe --model .\models\Qwen3-4B-Q4_K_M.gguf --managed-root .\lab-data --sha256 <verified-model-sha256>

# Compare against a prior saved report
python tools/learning_lab.py run --suite unit --baseline .\artifacts\learning-lab\results\learning-lab-<timestamp>-<commit>.json
```

## What it records

Each run writes a versioned JSON report under `artifacts/learning-lab/results/`: commit, UTC timestamp, suite status, per-test results where available, model SHA-256, transcript location, and captured diagnostic output. A prior report can be supplied as a baseline to identify regressions, improvements, new cases, and removed cases.

## Evaluation boundaries

- Unit suite status is based on the actual unittest exit code and parsed individual test outcomes.
- Real-model suite status is based on the existing `tools/local_provider_smoke.py` process exit code. Transcript entries without an explicit pass/fail marker remain INCONCLUSIVE; they are not silently counted as passes.
- A smoke pass is not a full language-quality approval. Model capability approval still requires explicit scenario coverage and transcript review.
- The Lab records evidence; it does not fine-tune or change Qwen3-4B weights.

## Current known blockers

Source-level fixes for E-031/E-032/E-034 are committed. Do not treat this Lab implementation as verified until compileall, focused tests, the full suite, and the required local Qwen3-4B inference check pass on the same commit.


## School knowledge assessment (Russian-only)

The assessment ladder is: grade 3 → grade 5 → grade 7 → grade 9 → grade 11 → vocational school / PTU → institute. Only one level is active at a time; the next level is blocked until the previous level is fully passed. The current active level is grade 3. Exam prompts, model answers, and grading are in Russian; foreign-language translation and language-switching are excluded.

The grade-three source of truth is `tests/fixtures/grade3_exam_31.json`. The packaged GUI recorder sends all 31 questions and stores answers/video. Automated validation is a screening layer, not a substitute for checking explanations, semantic correctness, logic, safety, and contradictions. Provider smoke remains a separate technical gate. Do not start grade 5 before grade 3 is passed on the current active model.
