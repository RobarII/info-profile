"""Тесты построения профиля, разрешения противоречий и аудита."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from info_profile.io_files import read_table
from info_profile.models import ProfileResult, TableData
from info_profile.profile_builder import (
    audit_table,
    build_profile,
    contradictions_table,
    list_entities,
    profile_table,
    summary_items,
)
from info_profile.schema import SCHEMA_COLUMNS
from info_profile.validator import validate_table
from tests.helpers import fact_row


def _build_from_rows(
    rows: list[list[str]],
    target_inn: str = "7700000000",
) -> ProfileResult:
    """Проверяет строки и строит профиль без файловой системы.

    Args:
        rows: Строки данных в канонической схеме.
        target_inn: Целевой ИНН.

    Returns:
        Результат построения профиля.
    """
    table = TableData(
        path=Path("memory.csv"),
        file_format="csv",
        headers=list(SCHEMA_COLUMNS),
        rows=rows,
    )
    report = validate_table(table)
    return build_profile(
        report.facts,
        target_inn,
        duplicates_removed=report.duplicates_removed,
        source_row_count=len(rows),
    )


def _case_result(dataset_csv: Path) -> ProfileResult:
    """Строит профиль ООО «Вектор» по эталонному датасету.

    Args:
        dataset_csv: Путь к data/sources.csv.

    Returns:
        Результат построения профиля.
    """
    table = read_table(dataset_csv)
    report = validate_table(table)
    return build_profile(
        report.facts,
        "У-001",
        duplicates_removed=report.duplicates_removed,
        source_row_count=len(table.rows),
    )


def test_entities_are_grouped_by_inn(dataset_csv: Path) -> None:
    """Проверяет группировку организаций по ИНН, включая тёзку."""
    report = validate_table(read_table(dataset_csv))
    entities = list_entities(report.facts)
    assert [entity.inn for entity in entities] == ["У-001", "У-002"]
    assert entities[0].company_names == []
    assert entities[0].fact_count == 12
    assert entities[0].source_ids == ["A", "B", "C", "D", "E"]
    assert entities[1].company_names == ["ООО «Вектор»"]
    assert entities[1].fact_count == 1
    assert entities[1].source_ids == ["F"]


def test_case_profile_expected_values_and_statuses(dataset_csv: Path) -> None:
    """Проверяет эталонные значения профиля кейса 2."""
    result = _case_result(dataset_csv)
    rows = {(row.indicator, row.period): row for row in result.rows}
    assert set(rows) == {
        ("revenue", "2025"),
        ("revenue", "2024"),
        ("headcount", ""),
        ("court_cases_total", ""),
        ("court_cases_completed", ""),
        ("court_cases_open", ""),
        ("debt", ""),
    }

    revenue_2025 = rows[("revenue", "2025")]
    assert revenue_2025.value == Decimal("135")
    assert revenue_2025.unit == "млн руб."
    assert revenue_2025.source_ids == ["A"]
    assert revenue_2025.status == "resolved_with_contradiction"
    assert {issue.fact.source_id for issue in revenue_2025.issues} == {"B", "E"}
    assert any(issue.kind == "contradiction" for issue in revenue_2025.issues)
    assert any(issue.kind == "copy" for issue in revenue_2025.issues)
    assert "копия" in revenue_2025.justification

    revenue_2024 = rows[("revenue", "2024")]
    assert revenue_2024.value == Decimal("120")
    assert revenue_2024.status == "confirmed"
    assert revenue_2024.source_ids == ["A"]

    headcount = rows[("headcount", "")]
    assert headcount.value == Decimal("135")
    assert headcount.state_date == "2025-12-31"
    assert headcount.status == "confirmed"
    assert headcount.source_ids == ["A"]
    assert [issue.kind for issue in headcount.issues] == ["not_comparable"]
    assert "не указана дата состояния" in headcount.issues[0].reason

    court_total = rows[("court_cases_total", "")]
    assert court_total.value == Decimal("20")
    assert court_total.status == "confirmed"
    assert court_total.source_ids == ["C"]
    assert [issue.kind for issue in court_total.issues] == ["not_comparable"]
    assert "не указано определение показателя" in court_total.issues[0].reason

    assert rows[("court_cases_completed", "")].value == Decimal("18")
    assert rows[("court_cases_completed", "")].status == "confirmed"
    assert rows[("court_cases_open", "")].value == Decimal("2")

    debt = rows[("debt", "")]
    assert debt.value == Decimal("2")
    assert debt.state_date == "2026-02-28"
    assert debt.status == "confirmed"
    assert debt.source_ids == ["D"]
    assert [issue.kind for issue in debt.issues] == ["not_comparable"]
    assert "не указана дата состояния" in debt.issues[0].reason


def test_case_profile_contradictions_and_audit(dataset_csv: Path) -> None:
    """Проверяет противоречия, исключённые записи и сводные счётчики."""
    result = _case_result(dataset_csv)
    assert len(result.rows) == 7
    assert len(result.contradictions) == 1
    contradiction = result.contradictions[0]
    assert contradiction.fact.source_id == "B"
    assert contradiction.fact.value == Decimal("120")
    assert contradiction.selected_value == Decimal("135")
    assert contradiction.selected_sources == ["A"]
    assert "противоречит" in contradiction.comment

    assert len(result.audit) == 13
    assert result.excluded_count == 1
    assert result.not_comparable_count == 3
    assert result.copy_count == 1

    excluded = next(entry for entry in result.audit if entry.disposition == "excluded")
    assert excluded.fact.source_id == "F"
    assert excluded.fact.inn == "У-002"
    assert "тёзка" in excluded.reason

    roles = {
        (
            entry.fact.source_id,
            entry.fact.row_number,
            entry.fact.indicator,
            entry.disposition,
        )
        for entry in result.audit
    }
    assert ("A", 2, "revenue", "selected") in roles
    assert ("B", 3, "revenue", "contradiction") in roles
    assert ("E", 6, "revenue", "copy") in roles
    assert ("B", 3, "court_cases_total", "not_comparable") in roles
    assert ("F", 7, "revenue", "excluded") in roles


def test_profile_is_invariant_to_source_order(dataset_csv: Path) -> None:
    """Проверяет, что перестановка фактов не меняет профиль и противоречия."""
    table = read_table(dataset_csv)
    report = validate_table(table)
    first = build_profile(report.facts, "У-001", source_row_count=len(table.rows))
    second = build_profile(
        list(reversed(report.facts)),
        "У-001",
        source_row_count=len(table.rows),
    )
    assert profile_table(first) == profile_table(second)
    assert contradictions_table(first) == contradictions_table(second)
    assert [row.status for row in first.rows] == [row.status for row in second.rows]


def test_selecting_namesake_inn_builds_other_profile(dataset_csv: Path) -> None:
    """Проверяет сборку профиля по ИНН тёзки У-002."""
    table = read_table(dataset_csv)
    report = validate_table(table)
    result = build_profile(report.facts, "У-002", source_row_count=len(table.rows))
    assert len(result.rows) == 1
    assert result.rows[0].value == Decimal("200")
    assert result.rows[0].source_ids == ["F"]
    assert result.rows[0].status == "confirmed"
    assert result.company_names == ["ООО «Вектор»"]
    assert result.excluded_count == 12
    assert all(
        "Другой ИНН" in entry.reason
        for entry in result.audit
        if entry.disposition == "excluded"
    )


def test_copy_without_original_is_not_confirmed() -> None:
    """Проверяет, что копия без первоисточника не даёт подтверждённого значения."""
    row = fact_row(source_id="E", source_type="aggregator", copy_of="A")
    result = _build_from_rows([row])
    assert len(result.rows) == 1
    profile_row = result.rows[0]
    assert profile_row.value is None
    assert profile_row.status == "unconfirmed_copy"
    assert profile_row.source_ids == []
    assert result.audit[0].disposition == "copy"
    assert result.copy_count == 1


def test_equal_priority_primary_conflict_is_unresolved() -> None:
    """Проверяет неразрешённый конфликт двух равноправных первичных источников."""
    rows = [
        fact_row(source_id="A", source_type="primary_report", value="100"),
        fact_row(source_id="B", source_type="registry", value="200"),
    ]
    result = _build_from_rows(rows)
    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.value is None
    assert row.status == "unresolved_contradiction"
    assert "равноправных источников" in row.justification
    assert len(result.contradictions) == 2
    assert {entry.disposition for entry in result.audit} == {"unresolved"}
    assert all(item.selected_value is None for item in result.contradictions)


def test_primary_beats_aggregator_and_copy_is_not_second_vote() -> None:
    """Проверяет приоритет первичного источника и отсутствие двойного счёта копии."""
    rows = [
        fact_row(source_id="A", source_type="primary_report", value="100"),
        fact_row(
            source_id="E",
            source_type="aggregator",
            value="100",
            copy_of="A",
        ),
    ]
    result = _build_from_rows(rows)
    row = result.rows[0]
    assert row.value == Decimal("100")
    assert row.status == "confirmed"
    assert row.source_ids == ["A"]
    assert row.issues[0].kind == "copy"
    assert result.copy_count == 1
    assert result.contradictions == []


def test_new_company_and_unknown_indicator_work() -> None:
    """Проверяет работу на моковых данных с новым ИНН и новым показателем."""
    rows = [
        fact_row(
            source_id="R1",
            source_type="registry",
            company_name="АО «Новый актив»",
            inn="7700000001",
            indicator="assets",
            period="2025",
            definition="активы",
            value="50",
            unit="млрд руб.",
        ),
        fact_row(
            source_id="G1",
            source_type="aggregator",
            company_name="АО «Новый актив»",
            inn="7700000001",
            indicator="assets",
            period="2025",
            definition="активы",
            value="45",
            unit="млрд руб.",
        ),
    ]
    result = _build_from_rows(rows, target_inn="7700000001")
    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.label == "assets (2025)"
    assert row.value == Decimal("50")
    assert row.source_ids == ["R1"]
    assert row.status == "resolved_with_contradiction"
    assert len(result.contradictions) == 1
    assert result.contradictions[0].fact.source_id == "G1"


def test_missing_state_date_is_not_comparable_in_mock() -> None:
    """Проверяет несопоставимость датированного и недатированного фактов."""
    rows = [
        fact_row(
            source_id="A",
            source_type="primary_report",
            indicator="headcount",
            period="",
            state_date="2025-12-31",
            definition="штат",
            value="135",
            unit="чел.",
        ),
        fact_row(
            source_id="B",
            source_type="aggregator",
            indicator="headcount",
            period="",
            state_date="",
            definition="штат",
            value="120",
            unit="чел.",
        ),
    ]
    result = _build_from_rows(rows)
    row = result.rows[0]
    assert row.value == Decimal("135")
    assert row.state_date == "2025-12-31"
    assert row.status == "confirmed"
    assert row.issues[0].kind == "not_comparable"


def test_empty_target_returns_empty_profile() -> None:
    """Проверяет отсутствие выбранного ИНН в данных."""
    rows = [fact_row()]
    result = _build_from_rows(rows, target_inn="9999999999")
    assert result.rows == []
    assert result.contradictions == []
    assert result.excluded_count == 1
    assert result.company_names == []


def test_profile_audit_and_summary_tables_have_consistent_shapes(
    dataset_csv: Path,
) -> None:
    """Проверяет согласованность таблиц отчёта и сводных показателей."""
    result = _case_result(dataset_csv)
    profile_headers, profile_rows = profile_table(result)
    c_headers, c_rows = contradictions_table(result)
    audit_headers, audit_rows = audit_table(result)
    assert len(profile_rows) == len(result.rows) == 7
    assert all(len(row) == len(profile_headers) for row in profile_rows)
    assert len(c_rows) == 1
    assert all(len(row) == len(c_headers) for row in c_rows)
    assert len(audit_rows) == 13
    assert all(len(row) == len(audit_headers) for row in audit_rows)
    summary = dict(summary_items(result))
    assert summary["Целевой ИНН"] == "У-001"
    assert summary["Показателей в профиле"] == "7"
    assert summary["Неразрешённых противоречий"] == "1"
    assert summary["Несопоставимых фактов"] == "3"
    assert summary["Копий источников"] == "1"
    assert summary["Исключено записей (другой ИНН)"] == "1"
