# Ivan Learning Lab — design

Date: 2026-12-05
Repository: `serjgoo852/ivan-ai`
Target branch: `integration/pr1-plus-ci-diagnostics`

## Intent

Give Ivan AI one repeatable, evidence-producing test entry point. One manual launch should run the Windows preflight and unit gate, dispatch the existing Windows package, GUI-recording, and real-Gemma 3 workflows on the exact same branch revision, wait for terminal results, and publish one consolidated report with run and artifact links. The owner should be able to inspect MP4 recordings as well as logs and test outcomes.

## Existing implementation

- `tools/learning_lab.py` already runs the unittest suite and can optionally run `tools/local_provider_smoke.py`; it stores timestamped JSON reports and compares case results with a baseline.
- `.github/workflows/windows-checks.yml` already exists on the default branch and has `workflow_dispatch`. Its working-branch copy is currently manual-only and performs Python/JS/DXGI/pywebview checks. This file will become the Lab entry point on the working branch, with the displayed name `Ivan AI Learning Lab`. Reusing this existing workflow path is necessary because GitHub only accepts `workflow_dispatch` for workflow files present on the default branch.
- `.github/workflows/windows-package.yml` exists on the default branch and the working branch. Its working-branch copy is manual-only; it builds the Windows app/runtime/installer and validates clean install and uninstall.
- `.github/workflows/windows-gui-recording.yml` exists on the default branch and the working branch. Its working-branch copy is manual-only; it records the packaged GUI with a CI fake server and uploads an H.264 MP4 artifact.
- `.github/workflows/local-model-smoke-test.yml` exists on the default branch and the working branch. Its working-branch copy is manual-only; it builds llama.cpp, downloads and verifies the pinned Gemma 3 4B model, tests local inference/provider lifecycle, runs `tools/real_model_gui_recording.ps1`, validates the MP4 with ffprobe, and uploads real-model GUI evidence.
- The current Python Learning Lab does not dispatch or monitor these Windows workflows and does not include their results in its own report.

## Goals

1. One manual launch through the existing `windows-checks.yml` workflow path, displayed as Ivan AI Learning Lab on the working branch.
2. Keep the existing Windows preflight checks: JavaScript syntax, DXGI GPU probe, and pywebview import.
3. Run Python compileall and the existing unit suite first; do not start expensive child workflows if this gate fails.
4. Dispatch the three existing manual-only Windows workflows on the exact same branch and commit SHA.
5. Discover each newly-created child run by run ID, branch, event, and head SHA; never mistake an older run or rerun of an old SHA for the current test.
6. Poll each child run to a terminal state and classify success, failure, cancellation, timeout, or missing run distinctly.
7. Collect job summaries and artifact metadata; identify the fake-server MP4 and real-Gemma 3 MP4 explicitly.
8. Save machine-readable JSON and readable Markdown reports as artifacts of the parent Lab run.
9. Keep the parent and all child workflow definitions on the working branch manual-only.
10. Never print or persist the GitHub token. Use the short-lived `GITHUB_TOKEN` provided to the parent workflow with least-privilege permissions.
11. Make failure evidence actionable: distinguish application/test failures from dispatch, runner, artifact, and timeout failures.

## Non-goals

- Do not merge PR #3 or change `main`.
- Do not enable `push`, `pull_request`, `schedule`, `workflow_run`, or other automatic triggers on the working branch.
- Do not change production prompts, model parameters, model weights, or grade-exam criteria as part of the Lab implementation.
- Do not run the 31-question grade-three exam from the routine Lab. Real-model GUI recording defaults to technical-smoke; grade3-exam mode requires a passed held-out orthography gate and explicit approval.
- Do not automatically edit production source from inside GitHub Actions. The Lab gathers evidence; ChatGPT analyzes it, makes a minimal tested fix, and launches the next Lab cycle.
- Do not add paid services, external browser providers, or a new hosted backend.
- Do not touch PRIZORA, Android, ASUS, SQLite, or deferred voice UI/TTS/ASR.

## Approaches considered

1. **Keep separate workflows and manually inspect each run.** Lowest code change, but does not meet the one-entry-point requirement and leaves the user coordinating several runs.
2. **Add a new `learning-lab.yml` workflow.** Rejected for now: GitHub requires a workflow-dispatch file to exist on the default branch. Adding a new file only to the unmerged feature branch would make the intended launch path unavailable without changing `main` or merging a PR.
3. **Repurpose the existing `windows-checks.yml` path on the working branch as the Lab parent. (Selected.)** The file already exists on the default branch, so it can be manually dispatched against the feature branch. Its working-branch version remains `workflow_dispatch` only, preserves JS/DXGI/pywebview preflight checks, runs the unit gate, then uses the ephemeral `GITHUB_TOKEN` to dispatch the three existing child workflows. This avoids merging PR #3 and avoids copying the large Windows build recipes.
4. **Build a custom ChatGPT MCP/plugin dispatch service.** This could eventually let ChatGPT launch the Lab directly, but connection availability for the current ChatGPT Free account is not established and it requires a separately hosted service. Defer it; do not make the current Lab depend on it.

## Architecture

```
Manual launch: existing windows-checks.yml path
        |
        v
Windows preflight: JS + DXGI + pywebview
        |
        v
Python compileall + unit suite
        | only if PASS
        v
tools/learning_lab_dispatch.py
        |
        +--> windows-package.yml -----------> installer + package artifacts
        |
        +--> windows-gui-recording.yml -----> fake-server GUI MP4 + diagnostics
        |
        +--> local-model-smoke-test.yml ----> Gemma 3 tests + technical-smoke GUI MP4
        |
        v
Consolidated JSON + Markdown report
        |
        v
Parent workflow artifact + child run/artifact links
```

The parent and all three children use `workflow_dispatch` only in the working branch. The Windows Package child also uses `cancel-in-progress: false` so a concurrent manual dispatch cannot cancel an active installer build. Child runs receive the exact ref selected for the parent; the report records the parent SHA and verifies each child's `head_sha` matches it. The orchestrator uses the GitHub REST API via Python standard library only. It snapshots existing run IDs before dispatch, identifies only newly-created runs, polls them with a bounded timeout, then fetches job and artifact metadata. GitHub documents that `GITHUB_TOKEN`-triggered `workflow_dispatch` events create workflow runs; the implementation still verifies this end to end before declaring the Lab operational.

## Report contract

Each child workflow entry records: workflow file, dispatch outcome, run ID, run URL, head SHA, branch, status, conclusion, timestamps, job names/conclusions/failed steps, artifact names/URLs, and any API/timeout error. The overall result is PASS only if the unit gate and all three child workflows succeed and required evidence artifacts exist. A failed or missing child is never represented as PASS. The Markdown report lists the two video artifacts prominently and explains that GitHub artifacts are downloadable ZIPs containing MP4 files.

## Security and cost constraints

- Parent workflow permissions: `contents: read`, `actions: write`; no repository secrets beyond the ephemeral built-in token.
- Token is passed only through an environment variable and redacted from exception text/output.
- No third-party action beyond already-used first-party GitHub actions; no paid services.
- The child workflow triggers remain exactly `workflow_dispatch`. The Local Model Smoke workflow receives only an explicit `-Scenario technical-smoke` argument so the real-model video cannot accidentally start the blocked grade-three exam.

## Acceptance criteria

- Unit tests cover child-run selection, branch/SHA filtering, terminal status classification, timeout, API failure redaction, and artifact extraction.
- The working-branch `windows-checks.yml` has only `workflow_dispatch`, least-privilege permissions, and a bounded timeout.
- A parent run can start all three children on the same SHA, wait for completion, and publish a consolidated report.
- A failed child causes the parent to fail after collecting all child results, while reports are still uploaded with `if: always()`.
- The report links to the fake-server GUI MP4 and the real-Gemma 3 technical-smoke MP4, plus the Windows installer/package artifact.
- A real end-to-end parent run verifies the GitHub token permissions and artifact/report path before the Lab is called operational.
