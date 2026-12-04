# Ivan Learning Lab — design

Date: 2026-12-05
Repository: `serjgoo852/ivan-ai`
Target branch: `integration/pr1-plus-ci-diagnostics`

## Intent

Give Ivan AI one repeatable, evidence-producing test entry point. A single manual launch should run the fast unit gate, start the existing Windows package, GUI-recording, and real-Qwen3 workflows on the exact same branch revision, wait for their terminal results, and publish one consolidated report with links to the child runs and their artifacts. The owner should be able to inspect MP4 recordings as well as logs and test outcomes.

## Existing implementation

- `tools/learning_lab.py` already runs the unittest suite and can optionally run `tools/local_provider_smoke.py`; it stores timestamped JSON reports and compares case results with a baseline.
- `.github/workflows/windows-package.yml` is manual-only and builds the Windows app/runtime/installer, then validates clean install and uninstall.
- `.github/workflows/windows-gui-recording.yml` is manual-only and records the packaged GUI with a CI fake server, then uploads an H.264 MP4 artifact.
- `.github/workflows/local-model-smoke-test.yml` is manual-only, builds llama.cpp, downloads and verifies the pinned Qwen3-4B model, tests local inference/provider lifecycle, runs `tools/real_model_gui_recording.ps1`, validates the MP4 with ffprobe, and uploads real-model GUI evidence.
- The current Python Learning Lab does not dispatch or monitor these Windows workflows and does not include GUI recording in its own report.

## Goals

1. One manual `workflow_dispatch` entry point named Ivan Learning Lab.
2. Run the existing unit suite first; do not start expensive Windows jobs if it fails.
3. Dispatch the three existing manual-only Windows workflows on the exact same branch and commit SHA.
4. Discover each newly-created child run by run ID, branch, event, and head SHA; never mistake an older run or rerun of an old SHA for the current test.
5. Poll each child run to a terminal state and classify success, failure, cancellation, timeout, or missing run distinctly.
6. Collect artifact metadata and direct run links; identify the fake-server MP4 and real-Qwen3 MP4 explicitly.
7. Save a machine-readable JSON report and a readable Markdown summary as artifacts of the parent Lab run.
8. Keep all existing child workflows manual-only. The new parent workflow is also manual-only.
9. Never print or persist the GitHub token. Use the short-lived `GITHUB_TOKEN` provided to the workflow with least-privilege permissions.
10. Make failure evidence actionable: distinguish application/test failures from dispatch, runner, artifact, and timeout failures.

## Non-goals

- Do not merge PR #3 or change `main`.
- Do not enable `push`, `pull_request`, `schedule`, `workflow_run`, or other automatic triggers.
- Do not change production prompts, model parameters, model weights, or grade-exam criteria as part of the Lab implementation.
- Do not automatically edit production source from inside GitHub Actions. The Lab gathers evidence; ChatGPT analyzes it, makes a minimal tested fix, and launches the next Lab cycle.
- Do not add paid services, external browser providers, or a new hosted backend.
- Do not touch PRIZORA, Android, ASUS, SQLite, or deferred voice UI/TTS/ASR.

## Approaches considered

1. **Keep separate workflows and manually inspect each run.** Lowest code change, but does not meet the one-entry-point requirement and leaves the user coordinating several runs.
2. **Add a manual orchestrator workflow using the existing GitHub Actions API. (Selected.)** A single parent workflow runs the unit gate, uses its short-lived GitHub token to dispatch the three already-manual child workflows, waits for their results, and aggregates run/artifact links. This reuses proven build and recording scripts without copying large Windows build recipes. The implementation must verify that the repository token can dispatch `workflow_dispatch` children; if GitHub rejects it, report the exact permission/API error and do not silently fall back to another trigger.
3. **Build a custom ChatGPT MCP/plugin dispatch service.** This could eventually let ChatGPT launch the Lab directly, but connection availability for the current ChatGPT Free account is not established and it requires a separately hosted service. Defer it; do not make the current Lab depend on it.

## Architecture

```
One manual Lab launch
        |
        v
Unit suite (existing tools/learning_lab.py)
        |
        | only if PASS
        v
Lab orchestrator (tools/learning_lab_dispatch.py)
        |
        +--> Windows Package workflow ------> installer + package artifacts
        |
        +--> Windows GUI Recording workflow -> fake-server GUI MP4 + diagnostics
        |
        +--> Local Model Smoke workflow ----> Qwen3 tests + real-model GUI MP4
        |
        v
Consolidated JSON + Markdown report
        |
        v
Parent workflow artifacts + child run/artifact links
```

The parent and all children use `workflow_dispatch` only. Child runs receive the exact ref selected for the parent; the report records the parent SHA and verifies each child's `head_sha` matches it. The orchestrator uses the GitHub REST API via Python standard library only. It snapshots existing run IDs before dispatch, identifies only newly-created runs, polls them with a bounded timeout, then fetches artifact metadata.

## Report contract

Each child workflow entry records: workflow file, dispatch outcome, run ID, run URL, head SHA, branch, status, conclusion, start/completion timestamps, artifact names, artifact browser URLs, and any API/timeout error. The overall result is PASS only if the unit gate and all three child workflows succeed and the required evidence artifacts exist. A failed or missing child is never represented as PASS. The Markdown report lists the two video artifacts prominently and explains that GitHub artifacts are downloadable ZIPs containing MP4 files.

## Security and cost constraints

- Parent workflow permissions: `contents: read`, `actions: write`; no repository secrets beyond the ephemeral built-in token.
- Token is passed only through an environment variable and redacted from exception text/output.
- No third-party action beyond already-used first-party GitHub actions; no paid services.
- Existing workflows remain unchanged except for any narrowly required compatibility fix, and their trigger remains exactly `workflow_dispatch`.

## Acceptance criteria

- Unit tests cover child-run selection, branch/SHA filtering, terminal status classification, timeout, API failure redaction, and artifact extraction.
- The new parent workflow has only `workflow_dispatch`.
- A parent run can start all three children on the same SHA, wait for completion, and publish a consolidated report.
- A failed child causes the parent to fail after collecting all child results, while artifacts are still uploaded with `if: always()`.
- The report links to the GUI MP4 artifacts from both GUI workflows and to the Windows installer/package artifact.
- A real end-to-end parent run verifies the GitHub token permissions and artifact/report path before the Lab is called operational.
