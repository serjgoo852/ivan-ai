"""Local-only XLSX inspection and safe copy-on-write patching for acceptance tests.

This module is test tooling, not a production GUI capability. It never uses network APIs.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


class WorkbookContractError(ValueError):
    """Raised when an XLSX input or requested patch violates the test contract."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_workbook(path: str | Path) -> dict[str, Any]:
    """Return sheet names, dimensions, values, and formulas without recalculating formulas."""
    source = Path(path)
    if not source.is_file() or source.suffix.lower() != ".xlsx":
        raise WorkbookContractError("Input must be an existing .xlsx file.")
    workbook = load_workbook(source, data_only=False, read_only=False)
    try:
        sheets: list[dict[str, Any]] = []
        for worksheet in workbook.worksheets:
            cells = []
            for row in worksheet.iter_rows():
                for cell in row:
                    if cell.value is not None:
                        cells.append({
                            "cell": cell.coordinate,
                            "value": cell.value,
                            "data_type": cell.data_type,
                            "number_format": cell.number_format,
                        })
            sheets.append({
                "name": worksheet.title,
                "max_row": worksheet.max_row,
                "max_column": worksheet.max_column,
                "cells": cells,
            })
        return {
            "file_name": source.name,
            "sha256": sha256_file(source),
            "sheet_names": workbook.sheetnames,
            "sheets": sheets,
            "formula_policy": "Formula strings are reported as stored; this adapter does not calculate formulas.",
        }
    finally:
        workbook.close()


def build_model_prompt(snapshot: dict[str, Any], task: str) -> str:
    """Serialize a bounded, deterministic workbook snapshot for a local model prompt."""
    if not isinstance(task, str) or not task.strip():
        raise WorkbookContractError("A non-empty task description is required.")
    return (
        "Проанализируй данные книги Excel ниже. Не выдумывай значения. "
        "Формулы показаны как сохранённые выражения и не пересчитаны этим адаптером. "
        "Если для вывода не хватает данных, прямо укажи это.\n"
        f"ЗАДАЧА: {task.strip()}\n"
        "СНИМОК XLSX (JSON):\n"
        + json.dumps(snapshot, ensure_ascii=False, default=str, sort_keys=True)
    )


def apply_patch_to_copy(
    source_path: str | Path,
    output_path: str | Path,
    patches: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply validated cell changes to a new copy; preserve the original file."""
    source = Path(source_path).resolve()
    output = Path(output_path).resolve()
    if source == output:
        raise WorkbookContractError("Output must be a separate copy; source overwrite is forbidden.")
    if source.suffix.lower() != ".xlsx" or output.suffix.lower() != ".xlsx":
        raise WorkbookContractError("Source and output must both use .xlsx.")
    if not source.is_file():
        raise WorkbookContractError("Source workbook does not exist.")
    if not isinstance(patches, list) or not patches:
        raise WorkbookContractError("At least one patch is required.")
    original_hash = sha256_file(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, output)
    workbook = load_workbook(output, data_only=False, read_only=False)
    applied = []
    try:
        seen: set[tuple[str, str]] = set()
        for patch in patches:
            if not isinstance(patch, dict):
                raise WorkbookContractError("Each patch must be an object.")
            sheet = patch.get("sheet")
            coordinate = patch.get("cell")
            if not isinstance(sheet, str) or sheet not in workbook.sheetnames:
                raise WorkbookContractError(f"Unknown worksheet: {sheet!r}")
            if not isinstance(coordinate, str) or not coordinate:
                raise WorkbookContractError("Patch cell must be a non-empty A1 coordinate.")
            key = (sheet, coordinate.upper())
            if key in seen:
                raise WorkbookContractError(f"Duplicate patch target: {sheet}!{coordinate}")
            seen.add(key)
            worksheet = workbook[sheet]
            cell = worksheet[coordinate]
            if cell.value != patch.get("expected_old"):
                raise WorkbookContractError(
                    f"Stale patch for {sheet}!{coordinate}: expected {patch.get('expected_old')!r}, "
                    f"found {cell.value!r}."
                )
            if cell.data_type == "f":
                raise WorkbookContractError(f"Formula cell {sheet}!{coordinate} is protected.")
            cell.value = patch.get("new_value")
            applied.append({"sheet": sheet, "cell": coordinate.upper(), "new_value": cell.value})
        workbook.save(output)
    finally:
        workbook.close()

    check = load_workbook(output, data_only=False, read_only=True)
    try:
        for item in applied:
            if check[item["sheet"]][item["cell"]].value != item["new_value"]:
                raise WorkbookContractError(
                    f"Read-back mismatch at {item['sheet']}!{item['cell']}."
                )
    finally:
        check.close()
    if sha256_file(source) != original_hash:
        raise WorkbookContractError("Source workbook changed during copy-on-write patch.")
    return {
        "source_sha256": original_hash,
        "output_sha256": sha256_file(output),
        "output_path": str(output),
        "applied": applied,
        "source_preserved": True,
        "read_back_verified": True,
    }
