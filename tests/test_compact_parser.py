"""Тесты разбора компактной таблицы «Источник / Дата публикации / Сведения»."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from info_profile.compact_parser import (
    COMPACT_COLUMNS,
    detect_compact_table,
)
from info_profile.io_files import read_table
from info_profile.models import TableData, ValidationResult
from info_profile.profile_builder import build_profile, list_entities
from info_profile.schema import SCHEMA_COLUMNS
from info_profile.validator import validate_table
from tests.helpers import COMPACT_HEADERS, compact_row, write_csv


def _validate_compact_rows(rows: list[list[str]]) -> ValidationResult:
    """Проверяет компактные строки без файловой системы.

    Args:
        rows: Строки компактной таблицы.

    Returns:
        Результат проверки.
    """
    table = TableData(
        path=Path("memory.csv"),
        file_format="csv",
        headers=list(COMPACT_HEADERS),
        rows=rows,
    )
    return validate_table(table)


def test_compact_case_csv_and_xlsx_parse_identically(
    dataset_csv: Path,
    project_root: Path,
) -> None:
    """Проверяет, что CSV и XLSX кейса дают одинаковые 13 фактов."""
    csv_report = validate_table(read_table(dataset_csv))
    xlsx_table = read_table(project_root / "data" / "sources.xlsx")
    xlsx_report = validate_table(xlsx_table)

    assert xlsx_table.sheet_name == "Источники"
    assert xlsx_table.headers == COMPACT_HEADERS
    assert len(xlsx_table.rows) == 6
    assert csv_report.issues == []
    assert xlsx_report.issues == []
    assert csv_report.columns_found == list(COMPACT_COLUMNS)
    assert len(csv_report.facts) == 13
    assert len(xlsx_report.facts) == 13

    csv_view = [
        (
            fact.row_number,
            fact.source_id,
            fact.source_type,
            fact.inn,
            fact.indicator,
            fact.period,
            fact.state_date,
            fact.definition,
            fact.value,
            fact.unit,
            fact.copy_of,
            fact.company_name,
        )
        for fact in csv_report.facts
    ]
    xlsx_view = [
        (
            fact.row_number,
            fact.source_id,
            fact.source_type,
            fact.inn,
            fact.indicator,
            fact.period,
            fact.state_date,
            fact.definition,
            fact.value,
            fact.unit,
            fact.copy_of,
            fact.company_name,
        )
        for fact in xlsx_report.facts
    ]
    assert csv_view == xlsx_view


def test_compact_aliases_and_extra_column(tmp_path: Path) -> None:
    """Проверяет русские псевдонимы заголовков, даты и числа с запятой."""
    headers = ["Источник данных", "Дата", "Описание", "Комментарий"]
    rows = [
        [
            "A — годовой отчёт",
            "2026-03-20",
            "ИНН 7700000000; выручка за 2025 год: 1 234,5 млн руб.; "
            "штат: 10 (дата неизвестна)",
            "лишняя колонка",
        ]
    ]
    table = read_table(
        write_csv(tmp_path / "aliases.csv", rows, headers=headers)
    )
    report = validate_table(table)
    assert not report.has_errors
    assert len(report.facts) == 2
    assert any("Комментарий" in issue.message for issue in report.warnings)

    revenue = next(fact for fact in report.facts if fact.indicator == "revenue")
    assert revenue.period == "2025"
    assert revenue.value == Decimal("1234.5")
    assert revenue.unit == "млн руб."
    assert revenue.source_type == "primary_report"

    headcount = next(fact for fact in report.facts if fact.indicator == "headcount")
    assert headcount.value == Decimal("10")
    assert headcount.unit == "чел."
    assert headcount.state_date is None


def test_compact_mock_new_company_and_indicators() -> None:
    """Проверяет произвольную компанию, новые показатели и переводы строк."""
    rows = [
        [
            "R1 — реестр",
            "01.02.2026",
            "ИНН 7700000001;\nООО «Ромашка»;\nактивы за 2025: 50 млрд руб.;\n"
            "выручка 2025: 100 млн руб.",
        ]
    ]
    report = _validate_compact_rows(rows)
    assert not report.has_errors
    assert len(report.facts) == 2
    entities = list_entities(report.facts)
    assert len(entities) == 1
    assert entities[0].inn == "7700000001"
    assert entities[0].company_names == ["ООО «Ромашка»"]

    result = build_profile(report.facts, "7700000001", source_row_count=1)
    by_indicator = {row.indicator: row for row in result.rows}
    assert set(by_indicator) == {"assets", "revenue"}
    assets = by_indicator["assets"]
    assert assets.period == "2025"
    assert assets.value == Decimal("50")
    assert assets.unit == "млрд руб."
    assert assets.status == "confirmed"
    revenue = by_indicator["revenue"]
    assert revenue.value == Decimal("100")
    assert revenue.unit == "млн руб."
    assert revenue.status == "confirmed"


def test_compact_errors_are_reported_with_rows() -> None:
    """Проверяет ошибки даты, ИНН, нераспознанного фрагмента и пустых сведений."""
    rows = [
        compact_row(publication_date="32.13.2026"),
        compact_row(source="B — агрегатор", details="выручка 2025: 100 млн руб."),
        compact_row(
            source="C — реестр дел",
            publication_date="05.04.2026",
            details="ИНН У-001; непонятный фрагмент без показателя",
        ),
        compact_row(source="D — справка компании", details=""),
        compact_row(
            source="E — агрегатор",
            publication_date="06.04.2026",
            details="ИНН У-001; выручка 2025: 135 млн руб.",
        ),
    ]
    report = _validate_compact_rows(rows)
    assert report.has_errors
    assert len(report.facts) == 1
    assert report.facts[0].source_id == "E"
    error_rows = {issue.row for issue in report.errors}
    assert error_rows == {2, 3, 4, 5}
    messages = " ".join(issue.message for issue in report.errors)
    assert "Некорректная дата публикации" in messages
    assert "не найден ИНН" in messages
    assert "Не удалось разобрать фрагмент" in messages
    assert "Не заполнено обязательное поле «Сведения»" in messages


def test_compact_duplicate_fact_is_removed() -> None:
    """Проверяет удаление повторного факта в компактной таблице."""
    rows = [
        compact_row(
            details="ИНН 7700000000; выручка 2025: 100 млн руб.; "
            "выручка 2025: 100 млн руб."
        )
    ]
    report = _validate_compact_rows(rows)
    assert not report.has_errors
    assert len(report.facts) == 1
    assert report.duplicates_removed == 1
    assert any("дубликат" in issue.message for issue in report.warnings)


def test_compact_unknown_source_type_is_warning() -> None:
    """Проверяет предупреждение для неизвестного типа источника."""
    rows = [
        compact_row(
            source="X — отраслевой блог",
            details="ИНН 7700000000; выручка 2025: 100 млн руб.",
        )
    ]
    report = _validate_compact_rows(rows)
    assert not report.has_errors
    assert len(report.facts) == 1
    assert report.facts[0].source_type == "отраслевой_блог"
    assert any(
        issue.severity == "warning" and "Неизвестный тип источника" in issue.message
        for issue in report.issues
    )


def test_compact_missing_headers_are_errors() -> None:
    """Проверяет ошибки при отсутствии обязательных компактных колонок."""
    table = TableData(
        path=Path("memory.csv"),
        file_format="csv",
        headers=["Источник", "Сведения"],
        rows=[["A — годовой отчёт", "ИНН 7700000000; выручка 2025: 100"]],
    )
    report = validate_table(table)
    assert report.has_errors
    assert report.facts == []
    assert any("Дата публикации" in issue.message for issue in report.errors)


def test_compact_detection_does_not_break_tidy_format() -> None:
    """Проверяет различие компактного и tidy-форматов по заголовкам."""
    assert detect_compact_table(COMPACT_HEADERS) is True
    assert detect_compact_table(["Источник", "Сведения"]) is True
    assert detect_compact_table(SCHEMA_COLUMNS) is False
    assert detect_compact_table(SCHEMA_COLUMNS + ["Сведения"]) is False
