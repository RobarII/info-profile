"""Переносит данные кейса 2 из PDF в компактные таблицы CSV и XLSX."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data"
HEADERS = ["Источник", "Дата публикации", "Сведения"]
RECORDS = [
    (
        "A — годовой отчёт",
        "20.03.2026",
        "ИНН У-001; выручка 2025: 135 млн руб.; 2024: 120 млн руб.; "
        "штат на 31.12.2025: 135",
    ),
    (
        "B — агрегатор",
        "01.04.2026",
        "ИНН У-001; выручка 2025: 120 млн руб.; "
        "штат: 120 (дата неизвестна); 18 дел",
    ),
    (
        "C — реестр дел",
        "05.04.2026",
        "ИНН У-001; 20 уникальных дел за весь период; 18 завершены; 2 открыты",
    ),
    (
        "D — справка компании",
        "01.03.2026",
        "ИНН У-001; задолженность на 28.02.2026: 2 млн руб.",
    ),
    (
        "E — агрегатор",
        "06.04.2026",
        "ИНН У-001; задолженность: 0 (дата и вид не указаны); "
        "выручка 2025: 135 млн руб. (копия A)",
    ),
    (
        "F — карточка тёзки",
        "07.04.2026",
        "ИНН У-002; ООО «Вектор»; выручка 2025: 200 млн руб.",
    ),
]


def write_csv(path: Path) -> None:
    """Сохраняет компактную таблицу источников в CSV.

    Args:
        path: Путь к CSV-файлу.

    Returns:
        None.
    """
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\r\n")
        writer.writerow(HEADERS)
        writer.writerows(RECORDS)


def write_xlsx(path: Path) -> None:
    """Сохраняет компактную таблицу источников в книгу Excel.

    Args:
        path: Путь к XLSX-файлу.

    Returns:
        None.
    """
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Источники"
    worksheet.append(HEADERS)
    for record in RECORDS:
        worksheet.append(list(record))

    fill = PatternFill("solid", fgColor="FDE3C8")
    font = Font(bold=True, color="7C2D12")
    thin = Side(style="thin", color="EAD7BD")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for column_index in range(1, len(HEADERS) + 1):
        cell = worksheet.cell(row=1, column=column_index)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = border
    for row_index in range(2, worksheet.max_row + 1):
        worksheet.row_dimensions[row_index].height = 46
        for column_index in range(1, len(HEADERS) + 1):
            cell = worksheet.cell(row=row_index, column=column_index)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border
    widths = (22, 17, 68)
    for column_index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(column_index)].width = width
    worksheet.row_dimensions[1].height = 24
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(HEADERS))}{worksheet.max_row}"
    )
    workbook.save(path)


def main() -> None:
    """Создаёт файлы data/sources.csv и data/sources.xlsx.

    Returns:
        None.
    """
    DATA_PATH.mkdir(parents=True, exist_ok=True)
    write_csv(DATA_PATH / "sources.csv")
    write_xlsx(DATA_PATH / "sources.xlsx")
    print(f"Создано: {DATA_PATH / 'sources.csv'}")
    print(f"Создано: {DATA_PATH / 'sources.xlsx'}")


if __name__ == "__main__":
    main()
