"""Validate Gemma's XLSX JSON response and apply only the approved patch to a copy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from typing import Any

from tools.xlsx_test_adapter import WorkbookContractError, apply_patch_to_copy


def validate_result(transcript_path: Path, source_path: Path, output_path: Path, report_path: Path) -> dict[str, Any]:
    transcript = json.loads(transcript_path.read_text(encoding="utf-8-sig"))
    turns = transcript.get("Turns")
    if not isinstance(turns, list) or len(turns) != 1:
        raise WorkbookContractError("Expected exactly one completed XLSX model turn.")
    answer = turns[0].get("Answer")
    if not isinstance(answer, str) or not answer.strip():
        raise WorkbookContractError("The model answer is empty.")
    try:
        payload = json.loads(answer)
    except json.JSONDecodeError as exc:
        raise WorkbookContractError(f"Model answer is not strict JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise WorkbookContractError("Model response must be a JSON object.")
    if not isinstance(payload.get("summary"), str) or not payload["summary"].strip():
        raise WorkbookContractError("JSON summary is missing.")
    findings = payload.get("findings")
    if not isinstance(findings, list) or not findings or not all(isinstance(item, str) for item in findings):
        raise WorkbookContractError("JSON findings must be a non-empty array of strings.")
    patches = payload.get("patches")
    if not isinstance(patches, list):
        raise WorkbookContractError("JSON patches must be an array.")
    allowed = [{
        "sheet": "Контроль",
        "cell": "B3",
        "expected_old": 1400,
        "new_value": 1100,
    }]
    if patches != allowed:
        raise WorkbookContractError(
            "Model patch did not match the single approved change Контроль!B3: 1400 -> 1100."
        )
    result = apply_patch_to_copy(source_path, output_path, patches)
    report = {
        "model_summary": payload["summary"],
        "model_findings": findings,
        "patch_validation": "PASS",
        **result,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--transcript", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = validate_result(args.transcript, args.source, args.output, args.report)
    print(json.dumps(result, ensure_ascii=False, indent=2))
