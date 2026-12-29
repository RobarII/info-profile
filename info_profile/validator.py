"""Проверка структуры таблицы и нормализация фактов."""

from __future__ import annotations

import re
from decimal import Decimal

from .compact_parser import detect_compact_table, validate_compact_table
from .models import Fact, TableData, ValidationIssue, ValidationResult
from .parsing import fact_signature, parse_date, parse_decimal
from .schema import (
    COLUMN_ALIASES,
    CORE_COLUMNS,
    DEFAULT_SOURCE_PRIORITY,
    SCHEMA_COLUMNS,
    SOURCE_PRIORITY,
    UNDEFINED_DEFINITIONS,
    normalize_header,
    normalize_source_type,
)


def validate_table(table: TableData) -> ValidationResult:
    """Проверяет таблицу и превращает строки в нормализованные факты.

    Поддерживаются два формата: компактная таблица источников
    «Источник / Дата публикации / Сведения» и tidy-таблица с отдельными
    колонками под каждый факт.

    Args:
        table: Загруженная таблица.

    Returns:
        Отчёт проверки с замечаниями и списком фактов.
    """
    if detect_compact_table(table.headers):
        return validate_compact_table(table)
    result = ValidationResult()
    if not table.headers:
        result.issues.append(
            ValidationIssue("error", "В файле не найдена строка заголовков.")
        )
        return result

    column_map = _map_columns(table.headers, result.issues)
    result.columns_found = [
        column for column in SCHEMA_COLUMNS if column in column_map
    ]

    missing_core = [column for column in CORE_COLUMNS if column not in column_map]
    if missing_core:
        return result

    for optional in SCHEMA_COLUMNS:
        if optional not in column_map:
            result.issues.append(
                ValidationIssue(
                    "warning",
                    f"Не найдена необязательная колонка «{optional}» — значения будут пустыми.",
                    row=1,
                    column=optional,
                )
            )

    if not table.rows:
        result.issues.append(
            ValidationIssue("error", "В файле нет строк с данными.")
        )
        return result

    seen_signatures: set[tuple[object, ...]] = set()
    for row_number, raw_row in enumerate(table.rows, start=2):
        if not any(str(cell).strip() for cell in raw_row):
            continue
        if len(raw_row) > len(table.headers):
            extra = raw_row[len(table.headers):]
            if any(str(cell).strip() for cell in extra):
                result.issues.append(
                    ValidationIssue(
                        "error",
                        "Количество значений в строке больше числа колонок.",
                        row=row_number,
                    )
                )
                continue

        fact = _build_fact(row_number, raw_row, column_map, result.issues)
        if fact is None:
            continue

        signature = fact_signature(fact)
        if signature in seen_signatures:
            result.duplicates_removed += 1
            result.issues.append(
                ValidationIssue(
                    "warning",
                    "Точный дубликат строки пропущен и не учитывается повторно.",
                    row=row_number,
                    column="source_id",
                )
            )
            continue
        seen_signatures.add(signature)
        result.facts.append(fact)

    if not result.facts and not result.has_errors:
        result.issues.append(
            ValidationIssue("error", "Не найдено ни одной корректной строки данных.")
        )
    return result


def _map_columns(
    headers: list[str],
    issues: list[ValidationIssue],
) -> dict[str, int]:
    """Сопоставляет заголовки файла с каноническими колонками схемы.

    Args:
        headers: Заголовки из файла.
        issues: Список замечаний для пополнения.

    Returns:
        Словарь «каноническая колонка → индекс в строке».
    """
    mapping: dict[str, int] = {}
    raw_by_canonical: dict[str, str] = {}
    for index, raw_header in enumerate(headers):
        key = normalize_header(raw_header)
        if not key:
            issues.append(
                ValidationIssue(
                    "warning",
                    "Пустое имя колонки — колонка не используется.",
                    row=1,
                    column=f"колонка {index + 1}",
                )
            )
            continue
        canonical = COLUMN_ALIASES.get(key)
        if canonical is None:
            issues.append(
                ValidationIssue(
                    "warning",
                    f"Колонка «{raw_header}» не распознана и не используется.",
                    row=1,
                    column=raw_header,
                )
            )
            continue
        if canonical in mapping:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Дублирующаяся колонка «{raw_header}»: колонка «{canonical}» уже задана как «{raw_by_canonical[canonical]}».",
                    row=1,
                    column=raw_header,
                )
            )
            continue
        mapping[canonical] = index
        raw_by_canonical[canonical] = raw_header

    for required in CORE_COLUMNS:
        if required not in mapping:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Не найдена обязательная колонка «{required}».",
                    row=1,
                    column=required,
                )
            )
    return mapping


def _build_fact(
    row_number: int,
    raw_row: list[str],
    column_map: dict[str, int],
    issues: list[ValidationIssue],
) -> Fact | None:
    """Создаёт факт из строки таблицы или фиксирует ошибки строки.

    Args:
        row_number: Номер строки в исходном файле (заголовок — строка 1).
        raw_row: Значения строки.
        column_map: Соответствие канонических колонок индексам.
        issues: Список замечаний для пополнения.

    Returns:
        Нормализованный факт или None, если строка содержит ошибки.
    """

    def cell(column: str) -> str:
        """Возвращает очищенное значение колонки из строки.

        Args:
            column: Каноническое имя колонки.

        Returns:
            Значение ячейки или пустая строка, если колонки нет в строке.
        """
        index = column_map.get(column)
        if index is None or index >= len(raw_row):
            return ""
        return str(raw_row[index]).strip()

    row_ok = True
    for column in CORE_COLUMNS:
        if not cell(column):
            issues.append(
                ValidationIssue(
                    "error",
                    f"Не заполнено обязательное поле «{column}».",
                    row=row_number,
                    column=column,
                )
            )
            row_ok = False
    if not row_ok:
        return None

    raw_source_type = cell("source_type")
    source_type = normalize_source_type(raw_source_type)
    if source_type not in SOURCE_PRIORITY:
        issues.append(
            ValidationIssue(
                "warning",
                f"Неизвестный тип источника «{raw_source_type}» — используется минимальный приоритет {DEFAULT_SOURCE_PRIORITY}.",
                row=row_number,
                column="source_type",
            )
        )

    publication_date = None
    raw_publication = cell("publication_date")
    if raw_publication:
        try:
            publication_date = parse_date(raw_publication)
        except ValueError:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Некорректная дата публикации «{raw_publication}». Ожидается ГГГГ-ММ-ДД или ДД.ММ.ГГГГ.",
                    row=row_number,
                    column="publication_date",
                )
            )
            row_ok = False

    state_date = None
    raw_state = cell("state_date")
    if raw_state:
        try:
            state_date = parse_date(raw_state)
        except ValueError:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Некорректная дата состояния «{raw_state}». Ожидается ГГГГ-ММ-ДД или ДД.ММ.ГГГГ.",
                    row=row_number,
                    column="state_date",
                )
            )
            row_ok = False

    raw_value = cell("value")
    value: Decimal | None = None
    try:
        value = parse_decimal(raw_value)
    except ValueError:
        issues.append(
            ValidationIssue(
                "error",
                f"Значение «{raw_value}» не является числом.",
                row=row_number,
                column="value",
            )
        )
        row_ok = False

    if not row_ok or value is None:
        return None

    definition = _normalize_definition(cell("definition"))
    copy_of = cell("copy_of") or None
    return Fact(
        row_number=row_number,
        source_id=cell("source_id"),
        source_type=source_type,
        publication_date=publication_date,
        company_name=cell("company_name"),
        inn=cell("inn"),
        indicator=cell("indicator"),
        period=_clean_period(cell("period")),
        state_date=state_date,
        definition=definition,
        value=value,
        unit=cell("unit"),
        copy_of=copy_of,
        note=cell("note"),
    )


def _normalize_definition(raw: str) -> str:
    """Нормализует определение показателя, считая оговорки отсутствием данных.

    Args:
        raw: Значение колонки definition.

    Returns:
        Очищенное определение или пустая строка.
    """
    cleaned = re.sub(r"\s+", " ", raw.strip())
    if cleaned.casefold() in UNDEFINED_DEFINITIONS:
        return ""
    return cleaned


def _clean_period(raw: str) -> str:
    """Нормализует период показателя.

    Args:
        raw: Значение колонки period.

    Returns:
        Очищенный период или пустая строка.
    """
    cleaned = raw.strip()
    if not cleaned:
        return ""
    if cleaned.casefold() == "all":
        return "all"
    if re.fullmatch(r"\d+\.0+", cleaned):
        return cleaned.split(".", maxsplit=1)[0]
    return cleaned
