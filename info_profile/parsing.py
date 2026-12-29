"""Общие функции разбора дат, чисел и сигнатур фактов."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .models import Fact

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y.%m.%d")


def parse_date(raw: str) -> str:
    """Преобразует дату из распространённых форматов в ISO.

    Args:
        raw: Строка с датой.

    Returns:
        Дата в формате ГГГГ-ММ-ДД.

    Raises:
        ValueError: Строка не соответствует поддерживаемому формату.
    """
    cleaned = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return date(parsed.year, parsed.month, parsed.day).isoformat()
        except ValueError:
            continue
    raise ValueError(f"Неподдерживаемая дата: {raw}")


def parse_decimal(raw: str) -> Decimal:
    """Преобразует числовую строку в Decimal.

    Args:
        raw: Строка с числом; допускаются пробелы и десятичная запятая.

    Returns:
        Число Decimal.

    Raises:
        ValueError: Строка не является конечным числом.
    """
    cleaned = (
        raw.strip()
        .replace("\u00a0", "")
        .replace("\u202f", "")
        .replace(" ", "")
    )
    if not cleaned:
        raise ValueError("Пустое число")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") < cleaned.rfind("."):
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        number = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Некорректное число: {raw}") from exc
    if not number.is_finite():
        raise ValueError(f"Некорректное число: {raw}")
    return number


def fact_signature(fact: Fact) -> tuple[object, ...]:
    """Создаёт сигнатуру факта для поиска точных дубликатов.

    Args:
        fact: Нормализованный факт.

    Returns:
        Кортеж значимых полей факта.
    """
    return (
        fact.source_id,
        fact.source_type,
        fact.publication_date,
        fact.company_name,
        fact.inn,
        fact.indicator,
        fact.period,
        fact.state_date,
        fact.definition,
        fact.value,
        fact.unit,
        fact.copy_of,
        fact.note,
    )
