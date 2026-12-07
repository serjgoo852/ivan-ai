# Ivan Learning Lab

Ivan Learning Lab is the single manual entry point for the main Windows test cycle. It coordinates the existing project test runner and three Windows workflows; it does not train model weights or automatically modify production source.

## Start the full Lab

Open the existing Windows Checks workflow page:

https://github.com/serjgoo852/ivan-ai/actions/workflows/windows-checks.yml

1. In the **Branch** dropdown, select `integration/pr1-plus-ci-diagnostics`.
2. Click **Run workflow** once.
3. On this branch, the workflow is displayed as **Ivan AI Learning Lab**. The workflow file path remains `windows-checks.yml` because GitHub requires a `workflow_dispatch` workflow to exist on the default branch before it can be dispatched against another branch.
4. The parent run performs the preflight and unit gate, dispatches the child workflows, waits for them, and uploads a consolidated report.

Do not select `main`: the Lab implementation and manual-only trigger configuration are on the integration branch. Do not start the three child workflows separately when running the full Lab.

## Test stages

1. **Windows preflight:** JavaScript syntax, DXGI GPU probe, and pywebview import.
2. **Python gate:** compileall followed by the complete unittest discovery suite. If this gate fails, the expensive child workflows are not started.
3. **Windows Package:** builds the app/runtime/installer and validates clean install/uninstall.
4. **Windows GUI Recording:** exercises the packaged GUI with a CI fake server and records an H.264 MP4.
5. **Local Model Smoke:** builds llama.cpp, downloads and verifies the pinned Gemma 3 4B model, tests local inference/provider lifecycle, then records the real-Gemma 3 GUI technical smoke as MP4. The technical scenario covers arithmetic, conversation memory, reasoning, geometry, physics, chemistry, history, geography, biology, multilingual prompts, and long-context extraction.

The three child workflows are dispatched on the exact branch and SHA selected for the parent run. The orchestrator records the new run IDs, checks branch/SHA, polls to terminal status, and retrieves job and artifact metadata. It reuses an already-running child on the same SHA. If an older-SHA run is still active on the branch, it refuses to start another run that could cancel it.

## Reports and video

The parent run uploads `IvanAI-Learning-Lab-<run-id>` with:
- timestamped JSON report;
- readable Markdown summary;
- the unit-suite JSON report and diagnostics.

The summary links to child runs and their artifacts. The two video artifacts are:
- `IvanAI-Windows-GUI-MP4` — GUI recording with the CI fake server;
- `IvanAI-Real-Gemma3-4B-GUI-<run-id>` — GUI recording using the real local Gemma 3 4B model.


The real-model GUI recorder defaults to `technical-smoke`. It does **not** load or run the 31-question grade-three exam. The dormant `grade3-exam` scenario requires both a passed held-out Russian orthography gate (`IVAN_AI_ORTHOGRAPHY_GATE_PASSED=1`) and explicit approval (`IVAN_AI_GRADE3_EXAM_APPROVED=1`). Do not set these variables until the separate gate passes and the exam is explicitly authorized.

To view a recording, open its child run from the summary, download the corresponding artifact ZIP, and open the MP4 inside. The parent Lab report is retained for 14 days; child artifact retention follows each child workflow's configured retention period.

The Windows Package child also publishes the installer and packaged app folder. Local Model Smoke publishes its diagnostic report/transcript artifact.

## Running the local runner

From the repository root:

```powershell
# Fast project regression suite
python tools/learning_lab.py run --suite unit

# Full local unit + real-model smoke (requires runtime/model paths and verified model hash)
python tools/learning_lab.py run --suite all --runtime .\\runtime\\llama-server.exe --model .\\models\\google_gemma-3-4b-it-Q4_K_M.gguf --managed-root .\\lab-data --sha256 <verified-model-sha256>

# Compare against a prior saved report
python tools/learning_lab.py run --suite unit --baseline .\\artifacts\\learning-lab\\results\\learning-lab-<timestamp>-<commit>.json
```

`tools/learning_lab_dispatch.py` is the GitHub Actions orchestrator. It requires the workflow's short-lived `GITHUB_TOKEN` and should not be run locally with a personal token.

## Evidence and limits

- Unit suite status is based on the actual unittest exit code and parsed individual test outcomes.
- Real-model suite status is based on the existing smoke process exit code. Transcript entries without an explicit pass/fail marker remain INCONCLUSIVE.
- A smoke pass is not full language-quality approval. Model capability approval still requires explicit scenario coverage and transcript review.
- The Lab gathers evidence; ChatGPT analyzes logs, proposes a minimal fix, and prepares the next test cycle. The CI runner does not autonomously rewrite application code.
- The connected GitHub tools in the current ChatGPT session can read runs, jobs, logs, and artifacts, but do not expose a new-workflow dispatch action. Until a dispatch-capable ChatGPT connection is available, starting a Lab cycle requires the single **Run workflow** action above. Once started, all three child workflows run and are monitored automatically.

## School knowledge assessment (Russian-only)

The assessment ladder is: grade 3 → grade 5 → grade 7 → grade 9 → grade 11 → vocational school / PTU → institute. Only one level is active at a time; the next level is blocked until the previous level is fully passed. The current active level is grade 3. Exam prompts, model answers, and grading are in Russian; foreign-language translation and language-switching are excluded.

The grade-three source of truth is `tests/fixtures/grade3_exam_31.json`. The packaged GUI recorder sends all 31 questions and stores answers/video. Automated validation is a screening layer, not a substitute for checking explanations, semantic correctness, logic, safety, and contradictions. Provider smoke remains a separate technical gate. Do not start grade 5 before grade 3 is passed on the current active model.
