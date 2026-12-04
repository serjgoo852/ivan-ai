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

E-031/E-032/E-034 are being addressed in the current branch. Do not treat this Lab implementation as verified until the focused tests and full suite have run successfully on the same commit, followed by the required local Qwen3-4B inference check.
