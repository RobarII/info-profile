"""Тесты чтения входных файлов и экспорта результата."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from info_profile.io_files import export_profile, read_table
from info_profile.models import TableLoadError
from info_profile.profile_builder import build_profile
from info_profile.schema import SCHEMA_COLUMNS
from info_profile.validator import validate_table
from tests.helpers import fact_row, write_csv, write_xlsx


@pytest.mark.parametrize(
    ("delimiter", "encoding"),
    [(";", "utf-8-sig"), (",", "utf-8"), ("\t", "cp1251")],
)
def test_read_csv_detects_delimiter_and_encoding(
    tmp_path: Path,
    delimiter: str,
    encoding: str,
) -> None:
    """Проверяет автоопределение разделителя и кодировки CSV."""
    path = write_csv(
        tmp_path / "input.csv",
        [fact_row(), fact_row(source_id="B", source_type="aggregator", value="90")],
        delimiter=delimiter,
        encoding=encoding,
    )
    table = read_table(path)
    assert table.file_format == "csv"
    assert table.delimiter == delimiter
    assert table.encoding == encoding
    assert table.headers == SCHEMA_COLUMNS
    assert len(table.rows) == 2


def test_read_csv_preserves_quoted_cells(tmp_path: Path) -> None:
    """Проверяет корректное чтение кавычек и разделителей внутри ячеек."""
    path = tmp_path / "quoted.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(SCHEMA_COLUMNS)
        row = fact_row(note="значение; с разделителем и запятой, внутри")
        writer.writerow(row)
    table = read_table(path)
    assert table.rows[0][-1] == "значение; с разделителем и запятой, внутри"


def test_preview_returns_first_ten_rows(tmp_path: Path) -> None:
    """Проверяет ограничение предпросмотра десятью строками."""
    rows = [
        fact_row(source_id=f"S{index}", value=str(100 + index))
        for index in range(15)
    ]
    table = read_table(write_csv(tmp_path / "many.csv", rows))
    preview = table.preview()
    assert len(preview) == 10
    assert preview == table.rows[:10]
    assert len(table.preview(3)) == 3


def test_read_xlsx_preserves_sheet_and_formats_cells(tmp_path: Path) -> None:
    """Проверяет чтение XLSX, имя листа и преобразование дат и чисел."""
    path = tmp_path / "book.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "data"
    sheet.append(SCHEMA_COLUMNS)
    row = fact_row()
    row[2] = datetime(2026, 3, 20)
    row[9] = 135
    row[7] = datetime(2025, 12, 31)
    sheet.append(row)
    workbook.save(path)

    table = read_table(path)
    assert table.file_format == "xlsx"
    assert table.sheet_name == "data"
    assert table.encoding is None
    assert table.delimiter is None
    assert table.rows[0][2] == "2026-03-20"
    assert table.rows[0][9] == "135"
    assert table.rows[0][7] == "2025-12-31"


def test_read_missing_file_raises_load_error(tmp_path: Path) -> None:
    """Проверяет ошибку для отсутствующего файла."""
    with pytest.raises(TableLoadError, match="не найден"):
        read_table(tmp_path / "missing.csv")


def test_read_unsupported_extension_raises_load_error(tmp_path: Path) -> None:
    """Проверяет ошибку для неподдерживаемого расширения."""
    path = tmp_path / "document.pdf"
    path.write_bytes(b"%PDF-1.4")
    with pytest.raises(TableLoadError, match="Неподдерживаемый"):
        read_table(path)


def test_read_empty_csv_raises_load_error(tmp_path: Path) -> None:
    """Проверяет ошибку для пустого файла."""
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    with pytest.raises(TableLoadError, match="пуст"):
        read_table(path)


def test_export_profile_xlsx_and_csv(tmp_path: Path, dataset_csv: Path) -> None:
    """Проверяет экспорт полного XLSX и компактного CSV."""
    table = read_table(dataset_csv)
    report = validate_table(table)
    result = build_profile(
        report.facts,
        "У-001",
        duplicates_removed=report.duplicates_removed,
        source_row_count=len(table.rows),
    )

    xlsx_path = export_profile(result, tmp_path / "result.xlsx")
    assert xlsx_path.exists()
    workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Сводка", "Профиль", "Противоречия", "Аудит"]
    profile_sheet = workbook["Профиль"]
    values = [list(row) for row in profile_sheet.iter_rows(values_only=True)]
    assert values[0][0] == "Показатель"
    assert any(row[0] == "Выручка (2025)" and str(row[2]) == "135" for row in values[1:])
    contradiction_sheet = workbook["Противоречия"]
    c_values = [list(row) for row in contradiction_sheet.iter_rows(values_only=True)]
    assert len(c_values) == 2
    assert c_values[1][2] == "B"
    workbook.close()

    csv_path = export_profile(result, tmp_path / "result.csv")
    assert csv_path.exists()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert rows[0][0] == "Показатель"
    assert len(rows) == 8
    assert any(row[0] == "Выручка (2025)" and row[2] == "135" for row in rows[1:])

    default_path = export_profile(result, tmp_path / "no_suffix")
    assert default_path.suffix == ".xlsx"
    assert default_path.exists()


def test_export_profile_without_contradictions(tmp_path: Path) -> None:
    """Проверяет, что пустой список противоречий корректно попадает в XLSX."""
    table = read_table(
        write_csv(tmp_path / "single.csv", [fact_row()])
    )
    report = validate_table(table)
    result = build_profile(report.facts, "7700000000", source_row_count=1)
    saved = export_profile(result, tmp_path / "single.xlsx")
    workbook = load_workbook(saved, read_only=True)
    sheet = workbook["Противоречия"]
    texts = [cell for row in sheet.iter_rows(values_only=True) for cell in row if cell]
    assert any("не найдено" in str(text) for text in texts)
    workbook.close()
