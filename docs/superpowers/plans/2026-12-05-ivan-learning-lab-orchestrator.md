# Ivan Learning Lab Orchestrator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one manual GitHub Actions entry point that runs the unit gate, dispatches the existing Windows package, GUI-recording, and real-Qwen3 workflows on the same SHA, monitors them, and publishes one report with video/artifact links.

**Architecture:** Keep the existing child workflows and their tested Windows scripts as the execution engines. A standard-library Python orchestrator will use the parent workflow's short-lived GitHub token to dispatch only `workflow_dispatch` children, discover newly-created runs, poll terminal results, and aggregate artifacts. The parent workflow remains manual-only and uploads the summary even on failure.

**Tech Stack:** Python 3.11 standard library (`urllib`, `json`, `argparse`, `time`, `pathlib`), GitHub Actions, existing `tools/learning_lab.py`, existing Windows workflows.

**Spec:** `docs/LEARNING_LAB_DESIGN.md`

## Global Constraints

- Repository: `serjgoo852/ivan-ai`; branch: `integration/pr1-plus-ci-diagnostics`.
- Do not change `main`; do not merge PR #3.
- Every workflow trigger remains manual-only: `workflow_dispatch` only.
- Existing child workflow files remain the source of truth for Windows packaging, GUI recording, and real-Qwen3 smoke.
- Parent workflow permissions are limited to `contents: read` and `actions: write`.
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

- [ ] **Step 1: Write tests** for selecting only a newly-created run with matching branch and SHA; rejecting baseline IDs, wrong branch, and wrong SHA; mapping completed conclusions; and matching required artifact names for all three child workflows.
- [ ] **Step 2: Run focused tests** with `python -m unittest tests.test_learning_lab_dispatch -v`; confirm they fail because the module/helpers do not exist.
- [ ] **Step 3: Implement only the pure helpers** in `tools/learning_lab_dispatch.py`.
- [ ] **Step 4: Re-run focused tests** and confirm all pass.
- [ ] **Step 5: Run the existing Learning Lab tests** with `python -m unittest tests.test_learning_lab -v`.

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
- `run_lab(repo: str, ref: str, sha: str, token: str, output_dir: Path, poll_interval: int, timeout_seconds: int) -> dict`

- [ ] **Step 1: Add mocked-transport tests** for dispatch request body/ref, run-list URL filters, run polling, artifact metadata parsing, API failure, timeout, and bearer-token redaction.
- [ ] **Step 2: Run focused tests** and confirm expected failures.
- [ ] **Step 3: Implement** a standard-library HTTP client; snapshot existing IDs before each dispatch; discover the new child run; verify exact branch/SHA; dispatch all three children; poll each to a terminal state with a bounded timeout; collect artifact metadata.
- [ ] **Step 4: Implement report generation** to write timestamped JSON and Markdown, including parent SHA, unit result, child run URLs, conclusions, artifact names/URLs, and explicit blockers.
- [ ] **Step 5: Verify** all focused tests and existing Learning Lab tests pass.

### Task 3: Manual GitHub Actions entry point

**Files:**
- Create: `.github/workflows/learning-lab.yml`

**Interfaces:**
- Trigger: `workflow_dispatch` only.
- Runner: `ubuntu-latest`; Python 3.11.
- Permissions: `contents: read`, `actions: write`.
- Child workflows: `windows-package.yml`, `windows-gui-recording.yml`, `local-model-smoke-test.yml`.

- [ ] **Step 1: Add a workflow contract test** that parses the new YAML and asserts the only trigger is `workflow_dispatch`, permissions are least-privilege, the runner invokes the orchestrator with `github.repository`, `github.ref_name`, `github.sha`, and `secrets.GITHUB_TOKEN`, and the summary artifact uploads under `if: always()`.
- [ ] **Step 2: Run the workflow contract test** and confirm it fails because the workflow is absent.
- [ ] **Step 3: Create the workflow** with a bounded timeout, dependency installation, orchestrator invocation, and `actions/upload-artifact@v4` for JSON/Markdown/unit reports. Do not edit any child workflow trigger.
- [ ] **Step 4: Run workflow contract tests** and inspect the complete YAML for expression/shell quoting errors.

### Task 4: Documentation, journal synchronization, and end-to-end gate

**Files:**
- Modify: `docs/LEARNING_LAB.md`
- Modify: `docs/PROJECT_NOTEBOOK.md`
- Modify: `docs/WORK_LOG.md`
- Modify: `docs/ERROR_PREVENTION_REGISTER.md`
- Modify: `docs/CONVERSATION_LOG.md`

- [ ] **Step 1: Update the Lab guide** with the single manual launch path, child workflow stages, report schema, artifact names, MP4 download instructions, and explicit ChatGPT dispatch limitation if it remains.
- [ ] **Step 2: Synchronize all four canonical project records** with the current branch HEAD, PR #3 state, actual checkpoint, new files, trigger policy, and pending end-to-end verification. Correct stale top-level checkpoint metadata rather than appending a contradictory note.
- [ ] **Step 3: Read every changed file back** and verify all documentation records agree.
- [ ] **Step 4: Run all locally available tests and static checks.**
- [ ] **Step 5: Perform one real parent `workflow_dispatch` run** and verify it starts all three child workflows on the same SHA, captures all terminal results, and publishes required artifacts including both MP4s and the installer. If the current tool session cannot dispatch the parent, record END-TO-END PENDING and the exact missing capability; do not claim operational readiness.
