"""Схема входных данных, приоритеты источников и подписи статусов."""

from __future__ import annotations

import re

SCHEMA_COLUMNS = [
    "source_id",
    "source_type",
    "publication_date",
    "company_name",
    "inn",
    "indicator",
    "period",
    "state_date",
    "definition",
    "value",
    "unit",
    "copy_of",
    "note",
]
CORE_COLUMNS = ["source_id", "source_type", "inn", "indicator", "value"]


def normalize_header(raw: str) -> str:
    """Нормализует имя колонки для поиска по псевдонимам.

    Args:
        raw: Исходное имя колонки.

    Returns:
        Имя в нижнем регистре без лишних пробелов.
    """
    cleaned = raw.strip().lower().replace("ё", "е")
    return re.sub(r"\s+", " ", cleaned)


_ALIAS_GROUPS = {
    "source_id": ["source_id", "код источника", "id источника", "идентификатор источника", "источник"],
    "source_type": ["source_type", "тип источника", "тип"],
    "publication_date": ["publication_date", "дата публикации", "дата публикации источника"],
    "company_name": ["company_name", "наименование", "название компании", "компания", "наименование компании"],
    "inn": ["inn", "инн"],
    "indicator": ["indicator", "показатель"],
    "period": ["period", "период"],
    "state_date": ["state_date", "дата состояния", "дата актуальности", "дата данных"],
    "definition": ["definition", "определение", "определение показателя"],
    "value": ["value", "значение", "значение показателя"],
    "unit": ["unit", "ед. изм.", "ед.изм.", "единица измерения", "единица", "единицы"],
    "copy_of": ["copy_of", "копия источника", "копия", "источник копии"],
    "note": ["note", "примечание", "комментарий"],
}
COLUMN_ALIASES = {
    normalize_header(alias): canonical
    for canonical, aliases in _ALIAS_GROUPS.items()
    for alias in aliases
}

SOURCE_PRIORITY = {
    "primary_report": 1,
    "registry": 1,
    "company_statement": 2,
    "aggregator": 3,
    "card": 4,
}
DEFAULT_SOURCE_PRIORITY = 9

_SOURCE_TYPE_ALIASES = {
    "годовой отчёт": "primary_report",
    "годовой отчет": "primary_report",
    "первичный отчёт": "primary_report",
    "первичный отчет": "primary_report",
    "реестр": "registry",
    "реестр дел": "registry",
    "справка компании": "company_statement",
    "справка": "company_statement",
    "агрегатор": "aggregator",
    "карточка": "card",
    "карточка тёзки": "card",
    "карточка тезки": "card",
}

SOURCE_TYPE_LABELS = {
    "primary_report": "первичный отчёт",
    "registry": "реестр",
    "company_statement": "справка компании",
    "aggregator": "агрегатор",
    "card": "карточка",
}

UNDEFINED_DEFINITIONS = {
    "",
    "не указано",
    "не определено",
    "неизвестно",
    "нет данных",
    "н/д",
    "n/a",
    "na",
    "-",
    "—",
    "–",
}

INDICATOR_LABELS = {
    "revenue": "Выручка",
    "headcount": "Штат",
    "court_cases_total": "Судебные дела — всего",
    "court_cases_completed": "Судебные дела — завершены",
    "court_cases_open": "Судебные дела — открыты",
    "debt": "Задолженность",
}
INDICATOR_ORDER = [
    "revenue",
    "headcount",
    "court_cases_total",
    "court_cases_completed",
    "court_cases_open",
    "debt",
]

STATUS_LABELS = {
    "confirmed": "подтверждено",
    "resolved_with_contradiction": "выбрано при противоречии",
    "unresolved_contradiction": "не разрешено",
    "unconfirmed_copy": "только копия",
}

DISPOSITION_LABELS = {
    "selected": "выбрано",
    "copy": "копия",
    "contradiction": "противоречие",
    "unresolved": "не разрешено",
    "not_comparable": "несопоставимо",
    "excluded": "исключено (другой ИНН)",
}


def normalize_source_type(raw: str) -> str:
    """Приводит тип источника к каноническому коду.

    Args:
        raw: Значение колонки source_type.

    Returns:
        Канонический код типа источника или нормализованная строка.
    """
    cleaned = normalize_header(raw)
    if cleaned in _SOURCE_TYPE_ALIASES:
        return _SOURCE_TYPE_ALIASES[cleaned]
    return re.sub(r"[\s-]+", "_", cleaned)


def source_priority(source_type: str) -> int:
    """Возвращает приоритет источника (меньше — выше).

    Args:
        source_type: Канонический тип источника.

    Returns:
        Числовой приоритет; для неизвестных типов — минимальный.
    """
    return SOURCE_PRIORITY.get(source_type, DEFAULT_SOURCE_PRIORITY)


def source_type_label(source_type: str) -> str:
    """Возвращает человекочитаемую подпись типа источника.

    Args:
        source_type: Канонический тип источника.

    Returns:
        Русская подпись или исходный код.
    """
    return SOURCE_TYPE_LABELS.get(source_type, source_type)


def indicator_label(indicator: str) -> str:
    """Возвращает человекочитаемое название показателя.

    Args:
        indicator: Код показателя.

    Returns:
        Русская подпись или исходный код.
    """
    return INDICATOR_LABELS.get(indicator, indicator)


def status_label(status: str) -> str:
    """Возвращает русскую подпись статуса строки профиля.

    Args:
        status: Код статуса.

    Returns:
        Подпись для отображения.
    """
    return STATUS_LABELS.get(status, status)


def disposition_label(disposition: str) -> str:
    """Возвращает русскую подпись роли факта в аудите.

    Args:
        disposition: Код роли факта.

    Returns:
        Подпись для отображения.
    """
    return DISPOSITION_LABELS.get(disposition, disposition)
