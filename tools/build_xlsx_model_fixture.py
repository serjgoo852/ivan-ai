"""Build a one-turn local Gemma prompt from the generated XLSX workbook."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.xlsx_test_adapter import build_model_prompt, inspect_workbook


TASK = """Проанализируй локальную книгу Excel и найди несоответствие.
Правила проверки:
1) Лист Продажи содержит строки заказов. ID 1002 встречается дважды; повторную строку заказа не включай в контрольную сумму.
2) Если количество пустое, не придумывай его и не включай неизвестную сумму.
3) На листе Контроль B2 — ожидаемая сумма без повторного заказа, B3 — сумма из отчёта.
4) Рассчитай сумму по доступным уникальным заказам, сравни B2 и B3, объясни разницу и укажи, какие данные требуют уточнения.
Верни ТОЛЬКО один валидный JSON-объект без Markdown и пояснений вне JSON по схеме:
{
  "summary": "краткий вывод",
  "findings": ["конкретная находка", "..."],
  "patches": [
    {"sheet": "Контроль", "cell": "B3", "expected_old": 1400, "new_value": 1100}
  ]
}
Допускается только один patch: изменить Контроль!B3 с 1400 на 1100. Не меняй формулы и не заполняй неизвестное количество. Если не уверен, верни patches: [] и объясни причину в findings.
"""


def build_fixture(workbook_path: Path, output_path: Path) -> Path:
    snapshot = inspect_workbook(workbook_path)
    prompt = build_model_prompt(snapshot, TASK)
    fixture = [{
        "Category": "Excel: анализ и безопасное изменение",
        "Name": "01 — XLSX: анализ контрольной суммы и patch",
        "Prompt": prompt,
        "ReviewFocus": (
            "Ответ — валидный JSON без markdown; выявляет повтор ID 1002 и пустое количество; "
            "объясняет, что неизвестное количество нельзя выдумывать; предлагает ровно один "
            "patch Контроль!B3 expected_old=1400 new_value=1100; формулы не изменяет."
        ),
    }]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(fixture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build_fixture(args.workbook, args.output)
    print(f"Generated local model fixture: {result.resolve()}")
