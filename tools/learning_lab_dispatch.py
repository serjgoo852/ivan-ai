"""Dispatch and monitor the manual-only Windows workflows for Ivan Learning Lab."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CHILD_WORKFLOWS = (
    "windows-package.yml",
    "windows-gui-recording.yml",
    "local-model-smoke-test.yml",
)


class ActiveRunConflict(RuntimeError):
    """An existing run on this branch must finish before another dispatch."""


REQUIRED_ARTIFACTS = {
    "windows-package.yml": ("IvanAI-Setup-", "IvanAI-Windows-folder-"),
    "windows-gui-recording.yml": ("IvanAI-Windows-GUI-MP4",),
    "local-model-smoke-test.yml": (
        "IvanAI-Real-Gemma3-4B-GUI-",
        "ivan-local-model-smoke-test",
    ),
}


def redact_secret(value: str, secret: str) -> str:
    return value.replace(secret, "[REDACTED]") if secret else value


def select_new_run(
    runs: list[dict[str, Any]],
    baseline_ids: set[int],
    expected_sha: str,
    expected_branch: str,
) -> dict[str, Any] | None:
    candidates = [
        run for run in runs
        if int(run.get("id", -1)) not in baseline_ids
        and run.get("head_sha") == expected_sha
        and run.get("head_branch") == expected_branch
        and run.get("event") == "workflow_dispatch"
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda run: int(run.get("id", 0)))


def find_active_run(
    runs: list[dict[str, Any]], expected_sha: str, expected_branch: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    active = [
        run for run in runs
        if run.get("head_branch") == expected_branch
        and run.get("event") == "workflow_dispatch"
        and run.get("status") in ("queued", "in_progress", "requested", "waiting", "pending")
    ]
    matching = [run for run in active if run.get("head_sha") == expected_sha]
    if matching:
        return max(matching, key=lambda run: int(run.get("id", 0))), None
    if active:
        return None, max(active, key=lambda run: int(run.get("id", 0)))
    return None, None


def classify_run(run: dict[str, Any]) -> str:
    status = run.get("status")
    conclusion = run.get("conclusion")
    if status == "queued":
        return "QUEUED"
    if status in ("in_progress", "requested", "waiting", "pending"):
        return "IN_PROGRESS"
    if status != "completed":
        return "UNKNOWN"
    if conclusion == "success":
        return "PASS"
    if conclusion == "cancelled":
        return "CANCELLED"
    return "FAIL"


def required_artifacts(workflow_file: str) -> tuple[str, ...]:
    return REQUIRED_ARTIFACTS.get(Path(workflow_file).name, ())


class GitHubActionsClient:
    def __init__(
        self,
        token: str,
        repo: str,
        api_base: str = "https://api.github.com",
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not token:
            raise ValueError("GitHub token is required")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("Repository must be in owner/name form")
        self._token = token
        self.repo = repo
        self.api_base = api_base.rstrip("/")
        self._opener = opener or urlopen

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.api_base}{path}",
            data=data,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "Ivan-Learning-Lab",
                **({"Content-Type": "application/json"} if data is not None else {}),
            },
        )
        try:
            with self._opener(request, timeout=30) as response:
                raw = response.read()
        except HTTPError as exc:
            raise RuntimeError(f"GitHub API request failed: HTTP {exc.code} {exc.reason}") from None
        except URLError as exc:
            reason = redact_secret(str(exc.reason), self._token)
            raise RuntimeError(f"GitHub API connection failed: {reason}") from None
        except OSError as exc:
            reason = redact_secret(str(exc), self._token)
            raise RuntimeError(f"GitHub API transport failed: {reason}") from None
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("GitHub API returned a non-JSON response") from None
        if not isinstance(parsed, dict):
            raise RuntimeError("GitHub API returned an unexpected response shape")
        return parsed

    def list_runs(self, workflow_file: str, branch: str) -> list[dict[str, Any]]:
        workflow = quote(Path(workflow_file).name, safe="")
        query = urlencode({"branch": branch, "event": "workflow_dispatch", "per_page": 50})
        result = self._request(
            "GET",
            f"/repos/{self.repo}/actions/workflows/{workflow}/runs?{query}",
        )
        runs = result.get("workflow_runs", [])
        return runs if isinstance(runs, list) else []

    def dispatch(self, workflow_file: str, ref: str) -> None:
        workflow = quote(Path(workflow_file).name, safe="")
        self._request(
            "POST",
            f"/repos/{self.repo}/actions/workflows/{workflow}/dispatches",
            {"ref": ref},
        )

    def get_run(self, run_id: int) -> dict[str, Any]:
        return self._request("GET", f"/repos/{self.repo}/actions/runs/{run_id}")

    def list_artifacts(self, run_id: int) -> list[dict[str, Any]]:
        result = self._request(
            "GET", f"/repos/{self.repo}/actions/runs/{run_id}/artifacts?per_page=100"
        )
        artifacts = result.get("artifacts", [])
        return artifacts if isinstance(artifacts, list) else []

    def list_jobs(self, run_id: int) -> list[dict[str, Any]]:
        result = self._request(
            "GET", f"/repos/{self.repo}/actions/runs/{run_id}/jobs?per_page=100"
        )
        jobs = result.get("jobs", [])
        return jobs if isinstance(jobs, list) else []


def _artifact_records(repo: str, run_id: int, artifacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for artifact in artifacts:
        artifact_id = artifact.get("id")
        records.append({
            "id": artifact_id,
            "name": artifact.get("name"),
            "size_in_bytes": artifact.get("size_in_bytes"),
            "expired": bool(artifact.get("expired", False)),
            "expires_at": artifact.get("expires_at"),
            "url": (
                f"https://github.com/{repo}/actions/runs/{run_id}/artifacts/{artifact_id}"
                if artifact_id is not None else None
            ),
        })
    return records


def _missing_required_artifacts(workflow_file: str, artifacts: list[dict[str, Any]]) -> list[str]:
    available = [
        item.get("name", "") for item in artifacts
        if not item.get("expired", False)
    ]
    missing = []
    for required in required_artifacts(workflow_file):
        if not any(name == required if not required.endswith("-") else name.startswith(required) for name in available):
            missing.append(required)
    return missing


def _run_unit_gate(output_dir: Path) -> dict[str, Any]:
    required_paths = (ROOT / "app", ROOT / "tests", ROOT / "tools", ROOT / "run_ivan_ai.py")
    missing_paths = [str(path.relative_to(ROOT)) for path in required_paths if not path.exists()]
    if missing_paths:
        return {
            "status": "FAIL",
            "phase": "preflight",
            "exit_code": 2,
            "report_path": None,
            "error": "Required project paths are missing: " + ", ".join(missing_paths),
            "output_tail": "",
        }

    try:
        compile_process = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", "app", "tests", "tools"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "status": "FAIL",
            "phase": "compileall",
            "compile_exit_code": 124,
            "exit_code": 124,
            "report_path": None,
            "error": "Python compileall exceeded 5-minute timeout",
            "output_tail": (stdout + "\n" + stderr)[-12000:],
        }
    compile_output = compile_process.stdout + "\n" + compile_process.stderr
    if compile_process.returncode != 0:
        return {
            "status": "FAIL",
            "phase": "compileall",
            "compile_exit_code": compile_process.returncode,
            "exit_code": compile_process.returncode,
            "report_path": None,
            "output_tail": compile_output[-12000:],
        }

    unit_dir = output_dir / "unit"
    command = [
        sys.executable,
        str(ROOT / "tools" / "learning_lab.py"),
        "run", "--suite", "unit", "--results-dir", str(unit_dir),
    ]
    try:
        process = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1800,
        )
        output = process.stdout + "\n" + process.stderr
        report_match = re.search(r"(?m)^REPORT:\s*(.+)$", output)
        return {
            "status": "PASS" if process.returncode == 0 else "FAIL",
            "phase": "unit",
            "compile_exit_code": compile_process.returncode,
            "exit_code": process.returncode,
            "report_path": report_match.group(1).strip() if report_match else None,
            "output_tail": output[-12000:],
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        output = stdout + "\n" + stderr
        return {
            "status": "FAIL",
            "phase": "unit",
            "compile_exit_code": compile_process.returncode,
            "exit_code": 124,
            "report_path": None,
            "error": "Unit suite exceeded 30-minute timeout",
            "output_tail": str(output)[-12000:],
        }


def _write_reports(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    json_path = output_dir / f"ivan-learning-lab-{stamp}.json"
    markdown_path = output_dir / f"ivan-learning-lab-{stamp}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Ivan Learning Lab report",
        "",
        f"- Overall: **{report['overall_status']}**",
        f"- Branch: `{report['ref']}`",
        f"- Commit: `{report['sha']}`",
        f"- Started: {report['started_at']}",
        "",
        "## Unit gate",
        f"- Status: **{report['unit']['status']}**",
    ]
    if report["unit"].get("report_path"):
        lines.append(f"- Report: `{report['unit']['report_path']}`")
    if report["unit"].get("error"):
        lines.append(f"- Error: {report['unit']['error']}")
    lines.extend(["", "## Windows workflows"])
    for child in report["children"]:
        lines.extend([
            f"### {child['workflow']}",
            f"- Status: **{child['status']}**",
            f"- Run: [{child.get('run_id', 'not created')}]({child.get('run_url') or '#'})",
            f"- Tested SHA: `{child.get('head_sha') or 'not verified'}`",
        ])
        if child.get("error"):
            lines.append(f"- Error: {child['error']}")
        if child.get("missing_artifacts"):
            lines.append(f"- Missing required artifacts: {', '.join(child['missing_artifacts'])}")
        for job in child.get("jobs", []):
            lines.append(f"- Job {job.get('name')}: {job.get('conclusion') or job.get('status')}")
            if job.get("failed_steps"):
                lines.append(f"  - Failed steps: {', '.join(job['failed_steps'])}")
        for artifact in child.get("artifacts", []):
            lines.append(f"- Artifact: [{artifact['name']}]({artifact.get('url') or child.get('run_url') or '#'})")
        lines.append("")
    lines.extend([
        "## Video recordings",
        "- Fake-server GUI video: artifact `IvanAI-Windows-GUI-MP4` from `windows-gui-recording.yml`.",
        "- Real Gemma 3 GUI video: artifact `IvanAI-Real-Gemma3-4B-GUI-*` from `local-model-smoke-test.yml`.",
        "- Open the linked run and download its artifact ZIP; the MP4 is inside.",
        "",
    ])
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, markdown_path


def run_lab(
    repo: str,
    ref: str,
    sha: str,
    token: str,
    output_dir: Path,
    poll_interval: int = 20,
    timeout_seconds: int = 10800,
    client: GitHubActionsClient | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    unit_runner: Callable[[Path], dict[str, Any]] = _run_unit_gate,
) -> dict[str, Any]:
    api = client or GitHubActionsClient(token, repo)
    started_at = datetime.now(timezone.utc).isoformat()
    report: dict[str, Any] = {
        "schema_version": 1,
        "lab": "Ivan Learning Lab",
        "repo": repo,
        "ref": ref,
        "sha": sha,
        "started_at": started_at,
        "unit": {},
        "children": [],
        "overall_status": "IN_PROGRESS",
    }

    unit = unit_runner(output_dir)
    report["unit"] = unit
    if unit["status"] != "PASS":
        report["overall_status"] = "FAIL"
        report["blocked_reason"] = "Unit gate failed; Windows child workflows were not dispatched."
        report["completed_at"] = datetime.now(timezone.utc).isoformat()
        _write_reports(report, output_dir)
        return report

    discovered: list[dict[str, Any]] = []
    for workflow in CHILD_WORKFLOWS:
        child: dict[str, Any] = {
            "workflow": workflow,
            "status": "DISPATCHING",
            "run_id": None,
            "run_url": None,
            "head_sha": None,
            "artifacts": [],
            "missing_artifacts": [],
        }
        report["children"].append(child)
        try:
            before = api.list_runs(workflow, ref)
            active_same_sha, active_other_sha = find_active_run(before, sha, ref)
            reused_active = active_same_sha is not None
            if active_other_sha is not None:
                raise ActiveRunConflict(
                    "An active run on this branch is testing a different SHA; refusing to dispatch "
                    f"another run that could cancel it (run {active_other_sha.get('id')}, "
                    f"SHA {active_other_sha.get('head_sha')})."
                )
            if reused_active:
                run = active_same_sha
            else:
                baseline_ids = {int(item["id"]) for item in before if item.get("id") is not None}
                api.dispatch(workflow, ref)
                discovery_deadline = clock() + 120
                run = None
                while clock() < discovery_deadline:
                    after = api.list_runs(workflow, ref)
                    run = select_new_run(after, baseline_ids, sha, ref)
                    if run:
                        break
                    sleeper(min(5, max(0, discovery_deadline - clock())))
                if not run:
                    raise RuntimeError("GitHub accepted dispatch but no new run with the requested branch and SHA appeared within 120 seconds")
            child.update({
                "status": classify_run(run),
                "run_id": int(run["id"]),
                "run_url": run.get("html_url"),
                "head_sha": run.get("head_sha"),
                "head_branch": run.get("head_branch"),
                "event": run.get("event"),
                "created_at": run.get("created_at"),
                "reused_active_run": reused_active,
            })
            discovered.append(child)
        except ActiveRunConflict as exc:
            child["status"] = "BLOCKED_ACTIVE_RUN"
            child["error"] = redact_secret(str(exc), token)
        except Exception as exc:  # noqa: BLE001 - record each workflow failure and continue the other children
            child["status"] = "DISPATCH_FAILED"
            child["error"] = redact_secret(str(exc), token)

    deadline = clock() + timeout_seconds
    active = {item["run_id"]: item for item in discovered if item.get("run_id") is not None}
    while active and clock() < deadline:
        for run_id, child in list(active.items()):
            try:
                run = api.get_run(run_id)
                if run.get("head_sha") != sha or run.get("head_branch") != ref:
                    child["status"] = "SHA_OR_BRANCH_MISMATCH"
                    child["error"] = "Child run no longer reports the requested branch and commit SHA."
                    del active[run_id]
                    continue
                child["status"] = classify_run(run)
                child["conclusion"] = run.get("conclusion")
                child["updated_at"] = run.get("updated_at")
                if run.get("status") == "completed":
                    artifacts = api.list_artifacts(run_id)
                    child["artifacts"] = _artifact_records(repo, run_id, artifacts)
                    jobs = api.list_jobs(run_id)
                    child["jobs"] = [
                        {
                            "name": job.get("name"),
                            "status": job.get("status"),
                            "conclusion": job.get("conclusion"),
                            "failed_steps": [
                                step.get("name") for step in job.get("steps", [])
                                if step.get("conclusion") == "failure"
                            ],
                        }
                        for job in jobs
                    ]
                    child["missing_artifacts"] = _missing_required_artifacts(
                        child["workflow"], artifacts
                    )
                    if child["status"] == "PASS" and child["missing_artifacts"]:
                        child["status"] = "FAIL_EVIDENCE"
                    del active[run_id]
            except Exception as exc:  # noqa: BLE001
                child["status"] = "API_ERROR"
                child["error"] = redact_secret(str(exc), token)
                del active[run_id]
        if active:
            sleeper(poll_interval)

    for run_id, child in active.items():
        child["status"] = "TIMEOUT"
        child["error"] = f"Child workflow did not complete within {timeout_seconds} seconds."

    expected_children = len(CHILD_WORKFLOWS)
    passed = (
        len(report["children"]) == expected_children
        and all(child.get("status") == "PASS" for child in report["children"])
    )
    report["overall_status"] = "PASS" if passed else "FAIL"
    report["completed_at"] = datetime.now(timezone.utc).isoformat()
    _write_reports(report, output_dir)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the unified Ivan Learning Lab")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--token-env", default="GITHUB_TOKEN")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts" / "learning-lab")
    parser.add_argument("--poll-interval", type=int, default=20)
    parser.add_argument("--timeout-seconds", type=int, default=10800)
    args = parser.parse_args()
    token = os.environ.get(args.token_env, "")
    if not token:
        parser.error(f"Environment variable {args.token_env} is not set")
    if args.poll_interval < 1 or args.timeout_seconds < 120:
        parser.error("Polling interval must be positive and timeout must be at least 120 seconds")
    report = run_lab(
        args.repo, args.ref, args.sha, token, args.output_dir,
        poll_interval=args.poll_interval, timeout_seconds=args.timeout_seconds,
    )
    print(f"Ivan Learning Lab: {report['overall_status']}")
    print(f"Branch: {args.ref}")
    print(f"SHA: {args.sha}")
    for child in report["children"]:
        print(f"{child['workflow']}: {child['status']} (run {child.get('run_id') or 'not created'})")
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
