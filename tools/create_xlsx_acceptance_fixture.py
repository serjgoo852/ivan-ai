"""Generate the deterministic local XLSX acceptance workbook."""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

DEFAULT_OUTPUT = Path("tests/fixtures/local_excel_acceptance.xlsx")


def create_workbook(output: Path = DEFAULT_OUTPUT) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sales = workbook.active
    sales.title = "Продажи"
    sales.append(["Заказ", "Дата", "Товар", "Количество", "Цена", "Сумма"])
    rows = [
        [1001, date(2026, 1, 3), "Чай", 2, 100, "=D2*E2"],
        [1002, date(2026, 1, 4), "Кофе", 3, 250, "=D3*E3"],
        [1003, date(2026, 1, 5), "Какао", 1, 150, "=D4*E4"],
        [1002, date(2026, 1, 6), "Кофе", 1, 250, "=D5*E5"],
        [1004, date(2026, 1, 7), "Сахар", None, 80, "=D6*E6"],
    ]
    for row in rows:
        sales.append(row)
    sales["E8"] = "Итого"
    sales["F8"] = "=SUM(F2:F6)"
    sales.freeze_panes = "A2"
    sales.auto_filter.ref = "A1:F6"
    sales.column_dimensions["B"].width = 14
    sales.column_dimensions["C"].width = 16
    sales["F8"].font = Font(bold=True)
    table = Table(displayName="SalesTable", ref="A1:F6")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sales.add_table(table)

    reference = workbook.create_sheet("Справочник")
    reference.append(["Товар", "Цена по прайсу"])
    reference.append(["Чай", 100])
    reference.append(["Кофе", 250])
    reference.append(["Какао", 150])
    reference.append(["Сахар", 80])

    control = workbook.create_sheet("Контроль")
    control.append(["Показатель", "Значение"])
    control.append(["Ожидаемая сумма без повторного заказа", 1350])
    control.append(["Контрольная сумма из отчёта", 1400])
    control.append(["Известная проблема", "Повтор заказа 1002; пропуск количества в строке 6"])
    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"
        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24476B")
    workbook.save(output)
    workbook.close()
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create local Excel acceptance workbook.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = create_workbook(args.output)
    print(f"Created: {result.resolve()}")
