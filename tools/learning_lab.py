"""Unified Ivan Learning Lab runner: unit regressions + real local-model smoke."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "artifacts" / "learning-lab" / "results"
TEST_LINE = re.compile(r"^(\S+) \(([^)]+)\) \.\.\. (ok|FAIL|ERROR|skipped)(?: .*)?$")

DOMAINS = {
    "conversation_memory": "Remember user-provided facts and retrieve them after follow-up turns.",
    "correction_persistence": "Apply the latest explicit correction without overwriting unrelated facts.",
    "school_knowledge": "Assess Russian-language knowledge by grade level, beginning with the grade-three curriculum.",
    "instruction_following": "Follow formatting and task constraints without inventing facts.",
    "provider_contract": "Keep local inference bounded, authenticated, measurable, and safely shut down.",
}


def _git_revision() -> str:
    env_revision = os.environ.get("GITHUB_SHA")
    if env_revision:
        return env_revision
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
            text=True, timeout=5, check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _parse_unittest_output(output: str) -> dict[str, str]:
    cases: dict[str, str] = {}
    for line in output.splitlines():
        match = TEST_LINE.match(line.strip())
        if match:
            name, class_name, status = match.groups()
            cases[f"{class_name}.{name}"] = (
                "PASS" if status == "ok" else "SKIP" if status == "skipped" else "FAIL"
            )
    return cases


def _run_unit_suite() -> dict[str, Any]:
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
    process = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=900,
    )
    output = process.stdout + "\n" + process.stderr
    cases = _parse_unittest_output(output)
    summary = re.findall(r"Ran (\d+) tests? in ([0-9.]+)s", output)
    return {
        "suite": "unit",
        "status": "PASS" if process.returncode == 0 else "FAIL",
        "exit_code": process.returncode,
        "duration_seconds": float(summary[-1][1]) if summary else None,
        "tests_run": int(summary[-1][0]) if summary else len(cases),
        "case_results": cases,
        "output_tail": output[-12000:],
    }


def _run_model_suite(args: argparse.Namespace, transcript: Path) -> dict[str, Any]:
    command = [
        sys.executable, str(ROOT / "tools" / "local_provider_smoke.py"),
        "--runtime", str(args.runtime),
        "--model", str(args.model),
        "--managed-root", str(args.managed_root),
        "--sha256", args.sha256,
        "--transcript", str(transcript),
    ]
    process = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=7200,
    )
    output = process.stdout + "\n" + process.stderr
    records: list[dict[str, Any]] = []
    if transcript.exists():
        try:
            loaded = json.loads(transcript.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                records = [item for item in loaded if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError):
            pass
    cases: dict[str, str] = {}
    for index, item in enumerate(records, start=1):
        case_name = str(item.get("variant") or item.get("case") or f"record_{index}")
        explicit = item.get("passed")
        if isinstance(explicit, bool):
            cases[f"{case_name}#{index}"] = "PASS" if explicit else "FAIL"
        elif isinstance(item.get("expected_42"), bool):
            cases[f"{case_name}#{index}"] = "PASS" if item["expected_42"] else "FAIL"
        else:
            cases[f"{case_name}#{index}"] = "INCONCLUSIVE"
    return {
        "suite": "real_model",
        "status": "PASS" if process.returncode == 0 else "FAIL",
        "exit_code": process.returncode,
        "model_path": str(args.model),
        "model_sha256": args.sha256,
        "transcript_path": str(transcript),
        "case_results": cases,
        "output_tail": output[-16000:],
    }


def _compare(current: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    old_cases = baseline.get("case_results", {})
    new_cases = current.get("case_results", {})
    regressions = sorted(
        name for name, old_status in old_cases.items()
        if old_status == "PASS" and new_cases.get(name) != "PASS"
    )
    improvements = sorted(
        name for name, new_status in new_cases.items()
        if new_status == "PASS" and old_cases.get(name) not in (None, "PASS")
    )
    return {
        "baseline_created_at": baseline.get("created_at"),
        "regressions": regressions,
        "improvements": improvements,
        "new_cases": sorted(set(new_cases) - set(old_cases)),
        "removed_cases": sorted(set(old_cases) - set(new_cases)),
        "status": "REGRESSION" if regressions else "NO_REGRESSION",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Ivan Learning Lab")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run and persist a test suite")
    run.add_argument("--suite", choices=("unit", "all"), default="unit")
    run.add_argument("--runtime", type=Path)
    run.add_argument("--model", type=Path)
    run.add_argument("--managed-root", type=Path)
    run.add_argument("--sha256")
    run.add_argument("--baseline", type=Path)
    run.add_argument("--results-dir", type=Path, default=RESULTS_DIR)

    compare = sub.add_parser("compare", help="Compare two saved result reports")
    compare.add_argument("current", type=Path)
    compare.add_argument("baseline", type=Path)

    args = parser.parse_args()
    if args.command == "compare":
        current = json.loads(args.current.read_text(encoding="utf-8"))
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        print(json.dumps(_compare(current, baseline), ensure_ascii=False, indent=2))
        return 0

    if args.suite == "all":
        missing = [name for name in ("runtime", "model", "managed_root", "sha256") if not getattr(args, name)]
        if missing:
            parser.error("all requires: " + ", ".join("--" + name.replace("_", "-") for name in missing))

    args.results_dir.mkdir(parents=True, exist_ok=True)
    created = datetime.now(timezone.utc).isoformat()
    report: dict[str, Any] = {
        "schema_version": 1,
        "lab": "Ivan Learning Lab",
        "created_at": created,
        "commit": _git_revision(),
        "domains": DOMAINS,
        "suites": [],
    }
    exit_code = 0
    if args.suite in ("unit", "all"):
        unit = _run_unit_suite()
        report["suites"].append(unit)
        exit_code = max(exit_code, unit["exit_code"])
        print(f"UNIT: {unit['status']} ({unit['tests_run']} tests)")
    if args.suite == "all":
        if exit_code == 0:
            transcript = args.results_dir / "latest-real-model-transcript.json"
            model = _run_model_suite(args, transcript)
            report["suites"].append(model)
            exit_code = max(exit_code, model["exit_code"])
            print(f"REAL MODEL: {model['status']} ({len(model['case_results'])} transcript records)")
        else:
            report["suites"].append({
                "suite": "real_model",
                "status": "SKIPPED",
                "reason": "Local unit suite failed; real-model stage blocked by the local-first gate.",
                "case_results": {},
            })
            print("REAL MODEL: SKIPPED (unit suite did not pass)")
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        report["comparison"] = {
            suite["suite"]: _compare(suite, next(
                (item for item in baseline.get("suites", []) if item.get("suite") == suite["suite"]),
                {},
            ))
            for suite in report["suites"]
        }
        if any(item["status"] == "REGRESSION" for item in report["comparison"].values()):
            exit_code = max(exit_code, 1)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.results_dir / f"learning-lab-{stamp}-{report['commit'][:8]}.json"
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=args.results_dir, delete=False, suffix=".tmp"
    ) as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(destination)
    print(f"REPORT: {destination}")
    print(f"OVERALL: {'PASS' if exit_code == 0 else 'FAIL'}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
