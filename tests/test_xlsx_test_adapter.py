from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from tools.create_xlsx_acceptance_fixture import create_workbook
from tools.build_xlsx_model_fixture import build_fixture
from tools.validate_xlsx_model_result import validate_result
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
            self.assertEqual(control_values["B2"], 1100)
            self.assertEqual(control_values["B3"], 1400)

    def test_fixture_builder_creates_four_blind_excel_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workbook = create_workbook(root / "source.xlsx")
            fixture_path = build_fixture(workbook, root / "four_stage_prompt.json")
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            self.assertEqual(len(fixture), 4)
            self.assertEqual(
                [item["Category"] for item in fixture],
                ["Excel: чтение и поиск", "Excel: расчёты", "Excel: исправление значения", "Excel: запись формулы"],
            )
            self.assertTrue(all(item["Prompt"] and item["ReviewFocus"] for item in fixture))
            self.assertNotIn("Контроль!B3", fixture[2]["Prompt"].split("СНИМОК XLSX")[0])
            self.assertNotIn("1400 на 1100", fixture[2]["Prompt"].split("СНИМОК XLSX")[0])

    def test_four_stage_model_result_is_validated_and_applied_to_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = create_workbook(root / "source.xlsx")
            transcript = root / "transcript.json"
            output = root / "patched.xlsx"
            report = root / "report.json"
            answers = [
                {"summary": "Найдены повтор и пропуск.", "findings": ["ID 1002 повторяется."], "patches": []},
                {"summary": "Итог уникальных известных заказов — 1100.", "findings": ["Повтор исключён; пустое количество не рассчитано."], "patches": []},
                {"summary": "Контрольное значение исправлено.", "findings": ["Обнаружено расхождение."], "patches": [{"sheet": "Контроль", "cell": "B3", "expected_old": 1400, "new_value": 1100}]},
                {"summary": "Формула добавлена.", "findings": ["Формула записана."], "patches": [], "formula_patches": [{"sheet": "Продажи", "cell": "G8", "expected_old": None, "formula": "=SUM(F2:F4)"}]},
            ]
            encoded_answers = [json.dumps(a, ensure_ascii=False) for a in answers]
            encoded_answers[0] = "```json\n" + encoded_answers[0] + "\n```"
            transcript.write_text(json.dumps({"Turns": [{"Answer": answer} for answer in encoded_answers]}, ensure_ascii=False), encoding="utf-8")
            result = validate_result(transcript, source, output, report)
            self.assertTrue(result["read_back_verified"])
            self.assertTrue(result["source_preserved"])
            patched = load_workbook(output, data_only=False)
            self.assertEqual(patched["Контроль"]["B3"].value, 1100)
            self.assertEqual(patched["Продажи"]["G8"].value, "=SUM(F2:F4)")
            self.assertEqual(patched["Продажи"]["G8"].data_type, "f")
            patched.close()
            self.assertTrue(report.is_file())

    def test_model_non_json_or_unapproved_patch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = create_workbook(root / "source.xlsx")
            transcript = root / "transcript.json"
            args = (transcript, source, root / "patched.xlsx", root / "report.json")
            transcript.write_text(json.dumps({"Turns": [{"Answer": "fenced JSON response"}]}), encoding="utf-8")
            with self.assertRaises(WorkbookContractError):
                validate_result(*args)
            answer = {
                "summary": "Попытка изменить формулу.",
                "findings": ["Неизвестно."],
                "patches": [{"sheet": "Продажи", "cell": "F8", "expected_old": "=SUM(F2:F6)", "new_value": 0}],
            }
            transcript.write_text(json.dumps({"Turns": [{"Answer": json.dumps(answer, ensure_ascii=False)}]}), encoding="utf-8")
            with self.assertRaises(WorkbookContractError):
                validate_result(*args)

    def test_xlsx_manual_workflow_is_manual_and_uses_local_parser_model_patch_path(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "gemma4-e4b-excel-analysis-test.yml").read_text(encoding="utf-8")
        recorder = (root / "tools" / "real_model_gui_recording.ps1").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertIn("tools/create_xlsx_acceptance_fixture.py", workflow)
        self.assertIn("tools/build_xlsx_model_fixture.py", workflow)
        self.assertIn("tools/validate_xlsx_model_result.py", workflow)
        self.assertIn('-Scenario "gemma4-xlsx-analysis"', workflow)
        self.assertIn('real-model-gui-evidence/gemma4_excel_prompt.json', recorder)
        self.assertIn('"gemma4-xlsx-analysis"', recorder)
        self.assertIn("Start-NewChatForIsolatedExcelTurn", recorder)
        self.assertIn("UI Automation can locate the real New Chat button", recorder)
        self.assertIn("$composer.SetFocus()", recorder)
        self.assertIn('expected role sequence system,user', recorder)
        self.assertIn("local_excel_acceptance_patched.xlsx", workflow)
        self.assertIn("gemma4-e4b-excel-results.json", workflow)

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
