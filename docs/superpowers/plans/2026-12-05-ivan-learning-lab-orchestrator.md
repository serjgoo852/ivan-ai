# Ivan Learning Lab Orchestrator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the existing manual Windows Checks workflow path into one Lab entry point that runs the unit gate, dispatches the existing Windows package, GUI-recording, and real-Gemma 3 workflows on the same SHA, monitors them, and publishes one report with video/artifact links.

**Architecture:** Reuse `.github/workflows/windows-checks.yml` as the parent entry point because that workflow file already exists on the default branch and therefore satisfies GitHub's `workflow_dispatch` availability rule. Its working-branch copy stays manual-only, preserves JS/DXGI/pywebview checks, runs Python compileall and unit tests, then uses a standard-library Python orchestrator and the ephemeral GitHub token to dispatch the three existing manual-only child workflows. The children remain the source of truth for packaging and recordings.

**Tech Stack:** Python 3.11 standard library (`urllib`, `json`, `argparse`, `time`, `pathlib`), GitHub Actions, existing `tools/learning_lab.py`, existing Windows workflows.

**Spec:** `docs/LEARNING_LAB_DESIGN.md`

## Global Constraints

- Repository: `serjgoo852/ivan-ai`; branch: `integration/pr1-plus-ci-diagnostics`.
- Do not change `main`; do not merge PR #3.
- Every workflow trigger on the working branch remains manual-only: `workflow_dispatch` only.
- Parent workflow path must be the existing `.github/workflows/windows-checks.yml`; do not add a new unmerged workflow entry point.
- Existing child workflow files remain the source of truth for Windows packaging, GUI recording, and real-Gemma 3 smoke.
- Parent workflow permissions are limited to `contents: read` and `actions: write`. Parent and Windows Package concurrency use `cancel-in-progress: false`.
- Never log or persist `GITHUB_TOKEN`; use only the ephemeral workflow token.
- No paid services, new external dependencies, or third-party browser services.
- Do not change model weights, production prompts/sampling, school exam criteria, PRIZORA, Android, ASUS, SQLite, or voice UI/TTS/ASR.

## Review Focus

- A previous run on the same SHA must not be mistaken for a newly dispatched child run.
- A child on a different SHA or branch must never count as a pass.
- A dispatch API failure or missing child run must produce an explicit failed report, not a silent skip.
- Cancelled, timed-out, and skipped jobs must not be reported as successful.
- Missing MP4/package artifacts must fail the evidence gate even if the child run conclusion is success.
- API exceptions must not leak the bearer token into logs or report files.

---

### Task 1: Run selection and status contract tests

**Files:**
- Create: `tests/test_learning_lab_dispatch.py`
- Create: `tools/learning_lab_dispatch.py` (testable pure helpers first)

**Interfaces:**
- `select_new_run(runs: list[dict], baseline_ids: set[int], expected_sha: str, expected_branch: str) -> dict | None`
- `classify_run(run: dict) -> str`, returning `QUEUED`, `IN_PROGRESS`, `PASS`, `FAIL`, `CANCELLED`, or `UNKNOWN`.
- `required_artifacts(workflow_file: str) -> tuple[str, ...]`.

- [x] **Step 1: Write tests** for selecting only a newly-created run with matching branch and SHA; rejecting baseline IDs, wrong branch, and wrong SHA; mapping completed conclusions; and matching required artifact names for all three child workflows.
- [x] **Step 2: Run focused tests** with `python -m unittest tests.test_learning_lab_dispatch -v`; confirm they fail because the module/helpers do not exist.
- [x] **Step 3: Implement only the pure helpers** in `tools/learning_lab_dispatch.py`.
- [x] **Step 4: Re-run focused tests** and confirm all pass.
- [x] **Step 5: Run the existing Learning Lab tests** with `python -m unittest tests.test_learning_lab -v`.

### Task 2: GitHub Actions API client and orchestrator

**Files:**
- Modify: `tools/learning_lab_dispatch.py`
- Modify: `tests/test_learning_lab_dispatch.py`

**Interfaces:**
- `GitHubActionsClient(token: str, repo: str, api_base: str = "https://api.github.com")`
- `list_runs(workflow_file: str, branch: str) -> list[dict]`
- `dispatch(workflow_file: str, ref: str) -> None`
- `get_run(run_id: int) -> dict`
- `list_artifacts(run_id: int) -> list[dict]`
- `list_jobs(run_id: int) -> list[dict]`
- `run_lab(repo: str, ref: str, sha: str, token: str, output_dir: Path, poll_interval: int, timeout_seconds: int) -> dict`

- [x] **Step 1: Add mocked-transport tests** for dispatch request body/ref, run-list URL filters, run polling, job/artifact metadata parsing, API failure, timeout, and bearer-token redaction.
- [x] **Step 2: Run focused tests** and confirm expected failures.
- [x] **Step 3: Implement** a standard-library HTTP client; snapshot existing IDs before each dispatch; discover the new child run; verify exact branch/SHA; dispatch all three children; poll each to a terminal state with a bounded timeout; collect job and artifact metadata.
- [x] **Step 4: Implement report generation** to write timestamped JSON and Markdown, including parent SHA, unit result, child run URLs, conclusions, job failures, artifact names/URLs, and explicit blockers.
- [x] **Step 5: Verify** all focused tests and existing Learning Lab tests pass.

### Task 3: Existing manual Windows Checks workflow becomes Lab entry point

**Files:**
- Modify: `.github/workflows/windows-checks.yml`
- Create: `tests/test_learning_lab_workflow.py`

**Interfaces:**
- Keep the existing workflow file path `windows-checks.yml` so it remains dispatchable from the GitHub default branch.
- Working-branch display name: `Ivan AI Learning Lab`.
- Trigger on the working branch: `workflow_dispatch` only.
- Runner: `windows-2022`; Python 3.11 and Node 20.
- Permissions: `contents: read`, `actions: write`.
- Child workflows: `windows-package.yml`, `windows-gui-recording.yml`, `local-model-smoke-test.yml`.

- [x] **Step 1: Write the workflow contract test** asserting the working-branch file has only the manual trigger, least-privilege permissions, the orchestrator receives repository/ref/SHA and `GITHUB_TOKEN`, and the consolidated report is uploaded under `if: always()`.
- [x] **Step 2: Run the workflow contract test** and confirm it fails against the old Windows Checks workflow.
- [x] **Step 3: Update the existing workflow**: preserve JavaScript syntax, DXGI probe, and pywebview import checks; replace duplicate Python compile/unit steps with the Learning Lab orchestrator; set a 240-minute bound and non-cancelling concurrency; always publish/upload reports.
- [x] **Step 4: Run workflow contract tests** and inspect the complete YAML for expression/shell quoting errors. Do not edit the three child workflow triggers.

### Task 4: Documentation, journal synchronization, and end-to-end gate

**Files:**
- Modify: `docs/LEARNING_LAB.md`
- Modify: `docs/PROJECT_NOTEBOOK.md`
- Modify: `docs/WORK_LOG.md`
- Modify: `docs/ERROR_PREVENTION_REGISTER.md`
- Modify: `docs/CONVERSATION_LOG.md`

- [x] **Step 1: Update the Lab guide** with the existing Windows Checks workflow path, branch selection, child stages, report schema, artifact names, MP4 download instructions, and explicit ChatGPT direct-dispatch limitation if it remains.
- [x] **Step 2: Synchronize all four canonical project records** with the current branch HEAD, PR #3 state, actual checkpoint, new files, trigger policy, and pending end-to-end verification. Correct stale top-level checkpoint metadata rather than appending a contradictory note.
- [x] **Step 3: Read every changed file back** and verify all documentation records agree.
- [x] **Step 4: Run all locally available tests and static checks.**
- [ ] **Step 5: Perform one real parent `workflow_dispatch` run** using the existing workflow path and working-branch selection; verify it starts all three child workflows on the same SHA, captures all terminal results, and publishes required artifacts including both MP4s and the installer. If the current tool session cannot dispatch the parent, record END-TO-END PENDING and the exact missing capability; do not claim operational readiness.

## Execution status — 2026-12-05

- Tasks 1–3 implemented on `integration/pr1-plus-ci-diagnostics`.
- Focused tests and the Learning Lab test contract passed in an isolated harness: 25/25. Python compileall passed; Ruby Psych parsed the parent workflow YAML.
- The isolated harness used copies of the Learning Lab runner/orchestrator and minimal PowerShell/workflow fixtures for static contract tests. It was not a full repository checkout; full project unittest discovery and PowerShell runtime validation remain pending.
- The real-model GUI recorder now defaults to `technical-smoke`; grade-three exam mode is blocked unless both the held-out orthography gate and explicit approval environment flags are set. The Windows Package concurrency setting was changed to `cancel-in-progress: false` and covered by a regression test.
- Task 4 documentation and journal synchronization are complete. The end-to-end parent dispatch is **PENDING** because the current ChatGPT GitHub connector does not expose a new workflow_dispatch action. No run was fabricated or rerun on an old SHA.
- First operational acceptance still requires one manual run of the existing `windows-checks.yml` workflow on `integration/pr1-plus-ci-diagnostics`, followed by verification of all three child runs, the installer artifact, and both MP4 artifacts.
