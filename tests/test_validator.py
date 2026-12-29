"""Тесты проверки структуры и нормализации входной таблицы."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from info_profile.compact_parser import COMPACT_COLUMNS
from info_profile.io_files import read_table
from info_profile.models import TableData
from info_profile.schema import SCHEMA_COLUMNS
from info_profile.validator import validate_table
from tests.helpers import fact_row, write_csv


def test_validate_case_dataset_has_no_issues(dataset_csv: Path) -> None:
    """Проверяет разбор компактного датасета кейса без замечаний."""
    table = read_table(dataset_csv)
    report = validate_table(table)
    assert table.headers == ["Источник", "Дата публикации", "Сведения"]
    assert len(table.rows) == 6
    assert report.issues == []
    assert not report.has_errors
    assert len(report.facts) == 13
    assert report.duplicates_removed == 0
    assert report.columns_found == list(COMPACT_COLUMNS)
    e_copy = next(
        fact
        for fact in report.facts
        if fact.source_id == "E" and fact.copy_of == "A"
    )
    assert e_copy.copy_of == "A"
    assert e_copy.value == Decimal("135")
    b_court = next(
        fact
        for fact in report.facts
        if fact.source_id == "B" and fact.indicator == "court_cases_total"
    )
    assert b_court.definition == ""
    assert b_court.state_date is None
    assert b_court.value == Decimal("18")
    c_total = next(
        fact
        for fact in report.facts
        if fact.source_id == "C" and fact.indicator == "court_cases_total"
    )
    assert c_total.state_date == "2026-04-05"
    assert c_total.definition == "уникальные дела за весь период"
    f_fact = next(fact for fact in report.facts if fact.source_id == "F")
    assert f_fact.inn == "У-002"
    assert f_fact.company_name == "ООО «Вектор»"


def test_missing_core_column_is_error(tmp_path: Path) -> None:
    """Проверяет ошибку при отсутствии обязательной колонки."""
    headers = [column for column in SCHEMA_COLUMNS if column != "inn"]
    rows = [
        [
            fact_row()[index]
            for index, column in enumerate(SCHEMA_COLUMNS)
            if column != "inn"
        ]
    ]
    table = read_table(write_csv(tmp_path / "no_inn.csv", rows, headers=headers))
    report = validate_table(table)
    assert report.has_errors
    assert report.facts == []
    assert any("inn" in issue.message for issue in report.errors)


def test_optional_columns_missing_are_warnings(tmp_path: Path) -> None:
    """Проверяет, что без необязательных колонок таблица остаётся пригодной."""
    headers = ["source_id", "source_type", "inn", "indicator", "value"]
    rows = [["A", "primary_report", "7700000000", "revenue", "135"]]
    table = read_table(write_csv(tmp_path / "minimal.csv", rows, headers=headers))
    report = validate_table(table)
    assert not report.has_errors
    assert len(report.facts) == 1
    assert len(report.warnings) == len(SCHEMA_COLUMNS) - len(headers)
    fact = report.facts[0]
    assert fact.company_name == ""
    assert fact.definition == ""
    assert fact.value == Decimal("135")


def test_bad_rows_are_reported_with_row_numbers(tmp_path: Path) -> None:
    """Проверяет ошибки в значении, дате и пустом обязательном поле."""
    rows = [
        fact_row(value="abc"),
        fact_row(publication_date="32.13.2026"),
        fact_row(source_id=""),
    ]
    table = read_table(write_csv(tmp_path / "bad.csv", rows))
    report = validate_table(table)
    assert report.has_errors
    assert report.facts == []
    error_rows = {issue.row for issue in report.errors}
    assert error_rows == {2, 3, 4}


def test_duplicate_row_is_removed(tmp_path: Path) -> None:
    """Проверяет удаление точного дубликата строки."""
    row = fact_row()
    table = read_table(write_csv(tmp_path / "dup.csv", [row, list(row)]))
    report = validate_table(table)
    assert not report.has_errors
    assert len(report.facts) == 1
    assert report.duplicates_removed == 1
    assert any("дубликат" in issue.message for issue in report.warnings)


def test_russian_headers_and_aliases_are_supported(tmp_path: Path) -> None:
    """Проверяет русские заголовки, формат дат, чисел и типов источников."""
    headers = [
        "Код источника",
        "Тип источника",
        "Дата публикации",
        "Наименование",
        "ИНН",
        "Показатель",
        "Период",
        "Дата состояния",
        "Определение",
        "Значение",
        "Ед. изм.",
        "Копия источника",
        "Примечание",
    ]
    row = [
        "A",
        "Агрегатор",
        "01.04.2026",
        "ООО «Тест»",
        "7700000000",
        "revenue",
        "2025",
        "",
        "не указано",
        "1 234,5",
        "млн руб.",
        "",
        "Примечание",
    ]
    table = read_table(write_csv(tmp_path / "ru.csv", [row], headers=headers))
    report = validate_table(table)
    assert not report.has_errors
    fact = report.facts[0]
    assert fact.source_type == "aggregator"
    assert fact.publication_date == "2026-04-01"
    assert fact.value == Decimal("1234.5")
    assert fact.definition == ""


def test_unknown_column_and_source_type_are_warnings(tmp_path: Path) -> None:
    """Проверяет предупреждения для лишней колонки и неизвестного типа."""
    headers = SCHEMA_COLUMNS + ["extra_column"]
    row = fact_row(source_type="blog") + ["значение"]
    table = read_table(write_csv(tmp_path / "extra.csv", [row], headers=headers))
    report = validate_table(table)
    assert not report.has_errors
    assert len(report.facts) == 1
    assert report.facts[0].source_type == "blog"
    messages = [issue.message for issue in report.warnings]
    assert any("extra_column" in message for message in messages)
    assert any("blog" in message for message in messages)


def test_extra_values_in_row_are_error() -> None:
    """Проверяет ошибку, когда в строке больше значений, чем колонок."""
    table = TableData(
        path=Path("memory.csv"),
        file_format="csv",
        headers=list(SCHEMA_COLUMNS),
        rows=[fact_row() + ["лишнее"]],
    )
    report = validate_table(table)
    assert report.has_errors
    assert any("больше числа колонок" in issue.message for issue in report.errors)


def test_decimal_zero_and_negative_values_parse(tmp_path: Path) -> None:
    """Проверяет разбор нуля и отрицательного числа."""
    rows = [
        fact_row(source_id="A", value="0"),
        fact_row(source_id="B", indicator="profit", value="-12,5"),
    ]
    table = read_table(write_csv(tmp_path / "numbers.csv", rows))
    report = validate_table(table)
    assert not report.has_errors
    assert report.facts[0].value == Decimal("0")
    assert report.facts[1].value == Decimal("-12.5")
