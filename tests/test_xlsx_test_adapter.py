from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from tools.create_xlsx_acceptance_fixture import create_workbook
from tools.xlsx_test_adapter import (
    WorkbookContractError,
    apply_patch_to_copy,
    build_model_prompt,
    inspect_workbook,
    sha256_file,
)


class LocalXlsxAdapterTests(unittest.TestCase):
    def make_workbook(self, path: Path) -> None:
        workbook = Workbook()
        sales = workbook.active
        sales.title = "Продажи"
        sales.append(["Товар", "Количество", "Цена", "Сумма"])
        sales.append(["Чай", 2, 100, "=B2*C2"])
        sales.append(["Кофе", 3, 250, "=B3*C3"])
        sales.append(["Какао", None, 150, "=B4*C4"])
        sales["F2"] = "Контрольная сумма"
        sales["G2"] = "=SUM(D2:D4)"
        reference = workbook.create_sheet("Справочник")
        reference.append(["Код", "Название"])
        reference.append([1, "Чай"])
        reference.append([2, "Кофе"])
        control = workbook.create_sheet("Контроль")
        control["A1"] = "Известное расхождение"
        control["B1"] = 999
        control["B2"] = 850
        workbook.save(path)
        workbook.close()

    def test_inspection_reports_sheets_values_and_formula_strings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sales.xlsx"
            self.make_workbook(path)
            snapshot = inspect_workbook(path)
            self.assertEqual(snapshot["sheet_names"], ["Продажи", "Справочник", "Контроль"])
            sales = snapshot["sheets"][0]
            values = {cell["cell"]: cell["value"] for cell in sales["cells"]}
            self.assertEqual(values["A2"], "Чай")
            self.assertEqual(values["D2"], "=B2*C2")
            self.assertEqual(values["G2"], "=SUM(D2:D4)")
            self.assertEqual(snapshot["sha256"], sha256_file(path))
            self.assertIn("does not calculate formulas", snapshot["formula_policy"])

    def test_model_prompt_preserves_source_data_and_formula_caveat(self):
        prompt = build_model_prompt(
            {"sheet_names": ["Продажи"], "formula_policy": "not recalculated"},
            "Найди расхождение по контрольной сумме.",
        )
        self.assertIn("Найди расхождение", prompt)
        self.assertIn("not recalculated", prompt)
        self.assertIn("Продажи", prompt)

    def test_patch_writes_only_copy_and_readback_verifies(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.xlsx"
            output = Path(directory) / "corrected.xlsx"
            self.make_workbook(source)
            before = sha256_file(source)
            result = apply_patch_to_copy(
                source,
                output,
                [{"sheet": "Контроль", "cell": "B1", "expected_old": 999, "new_value": 850}],
            )
            self.assertTrue(result["source_preserved"])
            self.assertTrue(result["read_back_verified"])
            self.assertEqual(sha256_file(source), before)
            workbook = load_workbook(output, data_only=False)
            self.assertEqual(workbook["Контроль"]["B1"].value, 850)
            workbook.close()

    def test_stale_patch_is_rejected_without_touching_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.xlsx"
            output = Path(directory) / "bad.xlsx"
            self.make_workbook(source)
            before = sha256_file(source)
            with self.assertRaises(WorkbookContractError):
                apply_patch_to_copy(
                    source,
                    output,
                    [{"sheet": "Контроль", "cell": "B1", "expected_old": 12, "new_value": 850}],
                )
            self.assertEqual(sha256_file(source), before)

    def test_deterministic_excel_fixture_has_controlled_duplicate_and_missing_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = create_workbook(Path(directory) / "acceptance.xlsx")
            snapshot = inspect_workbook(path)
            self.assertEqual(snapshot["sheet_names"], ["Продажи", "Справочник", "Контроль"])
            sales = snapshot["sheets"][0]
            values = {cell["cell"]: cell["value"] for cell in sales["cells"]}
            self.assertEqual(values["A3"], 1002)
            self.assertEqual(values["A5"], 1002)
            self.assertIsNone(values.get("D6"))
            self.assertEqual(values["F8"], "=SUM(F2:F6)")
            control = snapshot["sheets"][2]
            control_values = {cell["cell"]: cell["value"] for cell in control["cells"]}
            self.assertEqual(control_values["B2"], 1350)
            self.assertEqual(control_values["B3"], 1400)

    def test_formula_cells_and_source_overwrite_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.xlsx"
            self.make_workbook(source)
            with self.assertRaises(WorkbookContractError):
                apply_patch_to_copy(
                    source,
                    source,
                    [{"sheet": "Контроль", "cell": "B1", "expected_old": 999, "new_value": 850}],
                )
            with self.assertRaises(WorkbookContractError):
                apply_patch_to_copy(
                    source,
                    Path(directory) / "formula.xlsx",
                    [{"sheet": "Продажи", "cell": "D2", "expected_old": "=B2*C2", "new_value": 200}],
                )


if __name__ == "__main__":
    unittest.main()
