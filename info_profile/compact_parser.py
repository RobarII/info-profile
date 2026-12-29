"""Разбор компактной таблицы источников «Источник / Дата публикации / Сведения»."""

from __future__ import annotations

import re
from decimal import Decimal

from .models import Fact, TableData, ValidationIssue, ValidationResult
from .parsing import fact_signature, parse_date, parse_decimal
from .schema import (
    COLUMN_ALIASES,
    CORE_COLUMNS,
    DEFAULT_SOURCE_PRIORITY,
    SOURCE_PRIORITY,
    normalize_header,
    normalize_source_type,
)

COMPACT_COLUMNS = ("source", "publication_date", "details")
COMPACT_LABELS = {
    "source": "Источник",
    "publication_date": "Дата публикации",
    "details": "Сведения",
}
COMPACT_HEADER_ALIASES = {
    "source": (
        "источник",
        "источник данных",
        "код источника",
        "source",
        "source_label",
    ),
    "publication_date": (
        "дата публикации",
        "дата публикации источника",
        "дата",
        "publication_date",
    ),
    "details": (
        "сведения",
        "данные",
        "описание",
        "информация",
        "содержание",
        "details",
        "summary",
    ),
}
_COMPACT_ALIAS_MAP = {
    normalize_header(alias): canonical
    for canonical, aliases in COMPACT_HEADER_ALIASES.items()
    for alias in aliases
}
_TIDY_ANCHORS = {"inn", "indicator", "value"}
_DATE_PATTERN = r"\d{1,2}[./]\d{1,2}[./]\d{4}"
_COURT_INDICATORS = {
    "court_cases_total",
    "court_cases_completed",
    "court_cases_open",
}
_INDICATOR_ALIASES = {
    "выручка": "revenue",
    "доход": "revenue",
    "доходы": "revenue",
    "штат": "headcount",
    "численность": "headcount",
    "численность персонала": "headcount",
    "сотрудники": "headcount",
    "задолженность": "debt",
    "долг": "debt",
    "активы": "assets",
    "прибыль": "profit",
    "чистая прибыль": "net_profit",
    "капитал": "equity",
}
_SOURCE_KEYWORDS = (
    ("реестр", "registry"),
    ("справк", "company_statement"),
    ("агрегатор", "aggregator"),
    ("карточк", "card"),
    ("отч", "primary_report"),
)
_SOURCE_LABEL_RE = re.compile(
    r"^\s*([A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9._-]*)\s*"
    r"(?:[—–]\s*|-\s+|:\s*)?(.*)$"
)
_INN_RE = re.compile(
    r"(?i)\bИНН\s*[:№#]?\s*([A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9_-]*)"
)
_COMPANY_RE = re.compile(
    r"^(?:ООО|АО|ПАО|ЗАО|ОАО|ИП|НКО|ФГУП|ГУП|МУП)\s+",
    re.IGNORECASE,
)
_REVENUE_RE = re.compile(
    r"^(?P<name>выручка|доходы?)\b(?:\s+за)?"
    r"(?:\s+(?P<period>\d{4})(?:\s*(?:год|г\.?))?)?\s*:\s*(?P<rest>.+)$",
    re.IGNORECASE,
)
_HEADCOUNT_RE = re.compile(
    r"^(?:штат|численность(?:\s+персонала)?|сотрудники)\b"
    rf"(?:\s+на\s+(?P<state>{_DATE_PATTERN}))?\s*:\s*(?P<rest>.+)$",
    re.IGNORECASE,
)
_DEBT_RE = re.compile(
    rf"^задолженность\b(?:\s+на\s+(?P<state>{_DATE_PATTERN}))?\s*:\s*(?P<rest>.+)$",
    re.IGNORECASE,
)
_CONTINUATION_RE = re.compile(
    r"^(?:за\s+)?(?P<period>\d{4})(?:\s*(?:год|г\.?))?\s*:\s*(?P<rest>.+)$",
    re.IGNORECASE,
)
_GENERIC_RE = re.compile(
    r"^(?P<name>[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9 _-]*?)"
    rf"(?:\s+на\s+(?P<state>{_DATE_PATTERN}))?"
    r"(?:\s+(?:за\s+)?(?P<period>\d{4})(?:\s*(?:год|г\.?))?)?"
    r"\s*:\s*(?P<rest>.+)$",
    re.IGNORECASE,
)
_COURT_UNIQUE_RE = re.compile(
    r"^(?P<value>\d[\d\s\u00a0\u202f]*)\s+уникальн\w*\s+дел\w*"
    r"(?P<all_time>\s+за\s+весь\s+период)?$",
    re.IGNORECASE,
)
_COURT_COMPLETED_RE = re.compile(
    r"^(?P<value>\d[\d\s\u00a0\u202f]*)\s+"
    r"(?:дел\w*\s+)?заверш\w*(?:\s+дел\w*)?$",
    re.IGNORECASE,
)
_COURT_OPEN_RE = re.compile(
    r"^(?P<value>\d[\d\s\u00a0\u202f]*)\s+"
    r"(?:дел\w*\s+)?открыт\w*(?:\s+дел\w*)?$",
    re.IGNORECASE,
)
_COURT_PLAIN_RE = re.compile(
    r"^(?P<value>\d[\d\s\u00a0\u202f]*)\s+дел\w*$",
    re.IGNORECASE,
)
_QUANTITY_RE = re.compile(
    r"^\s*(?P<number>[+-]?\d[\d\s\u00a0\u202f]*(?:[.,]\d+)?)\s*(?P<unit>.*)$"
)
_COPY_RE = re.compile(
    r"копи[яи]\s*(?:источника\s*)?[:\-]?\s*"
    r"([A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9_-]*)",
    re.IGNORECASE,
)
_ABBREVIATIONS = ("руб.", "тыс.", "млн.", "млрд.", "чел.", "г.", "д.", "ед.", "шт.")


def _compact_key(raw_header: str) -> str | None:
    """Возвращает логическое имя колонки компактной таблицы.

    Args:
        raw_header: Исходный заголовок колонки.

    Returns:
        «source», «publication_date», «details» или None.
    """
    return _COMPACT_ALIAS_MAP.get(normalize_header(raw_header))


def detect_compact_table(headers: list[str]) -> bool:
    """Определяет, является ли таблица компактной таблицей источников.

    Args:
        headers: Заголовки входной таблицы.

    Returns:
        True для формата «Источник / Дата публикации / Сведения».
    """
    compact_keys = {key for key in (_compact_key(header) for header in headers) if key}
    if all(column in compact_keys for column in COMPACT_COLUMNS):
        return True
    tidy_anchors = {
        COLUMN_ALIASES.get(normalize_header(header))
        for header in headers
    } & (_TIDY_ANCHORS & set(CORE_COLUMNS))
    return bool(compact_keys) and not tidy_anchors


def validate_compact_table(table: TableData) -> ValidationResult:
    """Проверяет компактную таблицу и разбирает сведения в факты.

    Args:
        table: Загруженная таблица с колонками источника, даты и сведений.

    Returns:
        Отчёт проверки с замечаниями и нормализованными фактами.
    """
    result = ValidationResult()
    if not table.headers:
        result.issues.append(
            ValidationIssue("error", "В файле не найдена строка заголовков.")
        )
        return result

    column_map = _map_compact_headers(table.headers, result.issues)
    result.columns_found = [
        column for column in COMPACT_COLUMNS if column in column_map
    ]
    if any(column not in column_map for column in COMPACT_COLUMNS):
        return result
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

        def cell(column: str) -> str:
            """Возвращает значение колонки компактной строки.

            Args:
                column: Логическое имя колонки.

            Returns:
                Очищенное значение или пустая строка.
            """
            index = column_map.get(column)
            if index is None or index >= len(raw_row):
                return ""
            return str(raw_row[index]).strip()

        facts, issues = parse_compact_row(
            row_number,
            cell("source"),
            cell("publication_date"),
            cell("details"),
        )
        result.issues.extend(issues)
        for fact in facts:
            signature = fact_signature(fact)
            if signature in seen_signatures:
                result.duplicates_removed += 1
                result.issues.append(
                    ValidationIssue(
                        "warning",
                        "Точный дубликат факта пропущен и не учитывается повторно.",
                        row=row_number,
                        column="Сведения",
                    )
                )
                continue
            seen_signatures.add(signature)
            result.facts.append(fact)

    if not result.facts and not result.has_errors:
        result.issues.append(
            ValidationIssue("error", "Не найдено ни одного корректного факта.")
        )
    return result


def _map_compact_headers(
    headers: list[str],
    issues: list[ValidationIssue],
) -> dict[str, int]:
    """Сопоставляет заголовки компактной таблицы с логическими колонками.

    Args:
        headers: Заголовки из файла.
        issues: Список замечаний для пополнения.

    Returns:
        Словарь «логическая колонка → индекс в строке».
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
        canonical = _COMPACT_ALIAS_MAP.get(key)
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
                    f"Дублирующаяся колонка «{raw_header}»: колонка "
                    f"«{COMPACT_LABELS[canonical]}» уже задана как "
                    f"«{raw_by_canonical[canonical]}».",
                    row=1,
                    column=raw_header,
                )
            )
            continue
        mapping[canonical] = index
        raw_by_canonical[canonical] = raw_header

    for required in COMPACT_COLUMNS:
        if required not in mapping:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Не найдена обязательная колонка «{COMPACT_LABELS[required]}».",
                    row=1,
                    column=COMPACT_LABELS[required],
                )
            )
    return mapping


def parse_compact_row(
    row_number: int,
    source_raw: str,
    publication_raw: str,
    details_raw: str,
) -> tuple[list[Fact], list[ValidationIssue]]:
    """Разбирает одну строку компактной таблицы в набор фактов.

    Args:
        row_number: Номер строки в исходном файле.
        source_raw: Текст колонки «Источник».
        publication_raw: Текст колонки «Дата публикации».
        details_raw: Текст колонки «Сведения».

    Returns:
        Кортеж из списка фактов и списка найденных замечаний.
    """
    issues: list[ValidationIssue] = []
    source_id, source_label = _parse_source_label(source_raw)
    if not source_id:
        issues.append(
            ValidationIssue(
                "error",
                "Не заполнено обязательное поле «Источник».",
                row=row_number,
                column="Источник",
            )
        )

    publication_date: str | None = None
    if not publication_raw:
        issues.append(
            ValidationIssue(
                "error",
                "Не заполнено обязательное поле «Дата публикации».",
                row=row_number,
                column="Дата публикации",
            )
        )
    else:
        try:
            publication_date = parse_date(publication_raw)
        except ValueError:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Некорректная дата публикации «{publication_raw}». "
                    "Ожидается ГГГГ-ММ-ДД или ДД.ММ.ГГГГ.",
                    row=row_number,
                    column="Дата публикации",
                )
            )
    if not details_raw:
        issues.append(
            ValidationIssue(
                "error",
                "Не заполнено обязательное поле «Сведения».",
                row=row_number,
                column="Сведения",
            )
        )
    if issues:
        return [], issues

    source_type = _infer_source_type(source_label)
    if source_type not in SOURCE_PRIORITY:
        shown = source_label or source_raw
        issues.append(
            ValidationIssue(
                "warning",
                f"Неизвестный тип источника «{shown}» — используется минимальный "
                f"приоритет {DEFAULT_SOURCE_PRIORITY}.",
                row=row_number,
                column="Источник",
            )
        )

    clauses = _split_clauses(details_raw)
    inn_values = [
        match.group(1)
        for clause in clauses
        for match in [_INN_RE.search(clause)]
        if match is not None
    ]
    if not inn_values:
        issues.append(
            ValidationIssue(
                "error",
                "В колонке «Сведения» не найден ИНН.",
                row=row_number,
                column="Сведения",
            )
        )
        return [], issues

    current_inn = inn_values[0]
    company_name = ""
    last_indicator: str | None = None
    last_definition = ""
    parsed_items: list[dict[str, object]] = []
    for raw_clause in clauses:
        clause = _clean_clause(raw_clause)
        if not clause:
            continue
        clause, clause_inn = _strip_inn(clause)
        if clause_inn:
            current_inn = clause_inn
            if not clause:
                continue
        if _looks_like_company(clause):
            company_name = clause.strip(" .")
            continue
        parsed = _parse_fact_clause(
            clause,
            last_indicator,
            last_definition,
        )
        if parsed is None:
            issues.append(
                ValidationIssue(
                    "error",
                    f"Не удалось разобрать фрагмент сведений «{clause}».",
                    row=row_number,
                    column="Сведения",
                )
            )
            continue
        indicator = str(parsed["indicator"])
        definition = str(parsed["definition"])
        state_date = parsed["state_date"]
        if (
            indicator in _COURT_INDICATORS
            and state_date is None
            and definition
            and source_type == "registry"
        ):
            state_date = publication_date
        unit = str(parsed["unit"]) or _default_unit(indicator)
        parsed_items.append(
            {
                "inn": current_inn,
                "indicator": indicator,
                "period": str(parsed["period"]),
                "state_date": state_date,
                "definition": definition,
                "value": parsed["value"],
                "unit": unit,
                "copy_of": parsed["copy_of"],
                "note": clause,
            }
        )
        if definition:
            last_indicator = indicator
            last_definition = definition

    if not parsed_items and not issues:
        issues.append(
            ValidationIssue(
                "error",
                "В строке не найдено ни одного показателя.",
                row=row_number,
                column="Сведения",
            )
        )

    facts = [
        Fact(
            row_number=row_number,
            source_id=source_id,
            source_type=source_type,
            publication_date=publication_date,
            company_name=company_name,
            inn=str(item["inn"]),
            indicator=str(item["indicator"]),
            period=str(item["period"]),
            state_date=item["state_date"] if isinstance(item["state_date"], str) else None,
            definition=str(item["definition"]),
            value=item["value"] if isinstance(item["value"], Decimal) else Decimal("0"),
            unit=str(item["unit"]),
            copy_of=str(item["copy_of"]) if item["copy_of"] else None,
            note=str(item["note"]),
        )
        for item in parsed_items
    ]
    return facts, issues


def _parse_source_label(source_raw: str) -> tuple[str, str]:
    """Разделяет колонку «Источник» на код и подпись.

    Args:
        source_raw: Текст вида «A — годовой отчёт».

    Returns:
        Кортеж «код источника, подпись».
    """
    cleaned = _clean_clause(source_raw)
    if not cleaned:
        return "", ""
    match = _SOURCE_LABEL_RE.match(cleaned)
    if match is None:
        return cleaned, ""
    return match.group(1).strip(), match.group(2).strip(" —–-:")


def _infer_source_type(source_label: str) -> str:
    """Определяет тип источника по подписи из компактной таблицы.

    Args:
        source_label: Подпись источника, например «годовой отчёт».

    Returns:
        Канонический код типа источника или нормализованная подпись.
    """
    if not source_label:
        return ""
    normalized = normalize_source_type(source_label)
    if normalized in SOURCE_PRIORITY:
        return normalized
    lowered = source_label.casefold()
    for keyword, source_type in _SOURCE_KEYWORDS:
        if keyword in lowered:
            return source_type
    return normalized


def _split_clauses(details_raw: str) -> list[str]:
    """Разделяет сведения на фрагменты по точкам с запятой и переводам строк.

    Разделители внутри круглых скобок не считаются границами фрагментов.

    Args:
        details_raw: Текст колонки «Сведения».

    Returns:
        Список сырых фрагментов.
    """
    clauses: list[str] = []
    buffer: list[str] = []
    depth = 0
    for char in details_raw:
        if char == "(":
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
        if depth == 0 and char in {";", "\n", "\r"}:
            clauses.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    clauses.append("".join(buffer))
    return clauses


def _clean_clause(raw: str) -> str:
    """Нормализует пробелы и убирает лишнюю конечную пунктуацию фрагмента.

    Args:
        raw: Сырой фрагмент сведений.

    Returns:
        Очищенный фрагмент.
    """
    cleaned = re.sub(r"\s+", " ", raw).strip(" ;,")
    if cleaned.endswith(".") and not cleaned.endswith(_ABBREVIATIONS):
        cleaned = cleaned[:-1].rstrip()
    return cleaned


def _strip_inn(clause: str) -> tuple[str, str | None]:
    """Выделяет ИНН из фрагмента сведений.

    Args:
        clause: Фрагмент сведений.

    Returns:
        Кортеж «фрагмент без ИНН, найденный ИНН или None».
    """
    match = _INN_RE.search(clause)
    if match is None:
        return clause, None
    rest = (clause[: match.start()] + " " + clause[match.end():]).strip(" ;,")
    rest = re.sub(r"\s+", " ", rest)
    return rest, match.group(1)


def _looks_like_company(clause: str) -> bool:
    """Проверяет, является ли фрагмент наименованием организации.

    Args:
        clause: Фрагмент сведений.

    Returns:
        True, если фрагмент похож на наименование.
    """
    return bool(_COMPANY_RE.match(clause))


def _parse_fact_clause(
    clause: str,
    last_indicator: str | None,
    last_definition: str,
) -> dict[str, object] | None:
    """Разбирает один фрагмент сведений в показатель.

    Args:
        clause: Фрагмент сведений без ИНН и наименования.
        last_indicator: Код предыдущего показателя для продолжений вида «2024: ...».
        last_definition: Определение предыдущего показателя.

    Returns:
        Словарь с полями показателя или None, если фрагмент не распознан.
    """
    court = _parse_court_clause(clause)
    if court is not None:
        return court

    match = _REVENUE_RE.match(clause)
    if match is not None:
        quantity = _parse_quantity(match.group("rest"))
        if quantity is None:
            return None
        name = match.group("name").casefold()
        definition = "выручка" if name == "выручка" else "доходы"
        return _build_fact_item(
            "revenue",
            definition,
            match.group("period") or "",
            quantity,
            None,
        )

    match = _HEADCOUNT_RE.match(clause)
    if match is not None:
        quantity = _parse_quantity(match.group("rest"))
        if quantity is None:
            return None
        state_date = _quantity_state_date(match.group("state"), quantity)
        return _build_fact_item(
            "headcount",
            "штат",
            "",
            quantity,
            state_date,
        )

    match = _DEBT_RE.match(clause)
    if match is not None:
        quantity = _parse_quantity(match.group("rest"))
        if quantity is None:
            return None
        state_date = _quantity_state_date(match.group("state"), quantity)
        return _build_fact_item(
            "debt",
            "задолженность",
            "",
            quantity,
            state_date,
        )

    match = _CONTINUATION_RE.match(clause)
    if match is not None and last_indicator is not None:
        quantity = _parse_quantity(match.group("rest"))
        if quantity is not None:
            state_date = _quantity_state_date(None, quantity)
            return _build_fact_item(
                last_indicator,
                last_definition,
                match.group("period"),
                quantity,
                state_date,
            )

    match = _GENERIC_RE.match(clause)
    if match is None:
        return None
    quantity = _parse_quantity(match.group("rest"))
    if quantity is None:
        return None
    raw_name = re.sub(r"\s+", " ", match.group("name")).strip()
    key = raw_name.casefold()
    indicator = _INDICATOR_ALIASES.get(
        key,
        re.sub(r"[^\w]+", "_", key, flags=re.UNICODE).strip("_"),
    )
    if not indicator:
        return None
    state_date = _quantity_state_date(match.group("state"), quantity)
    return _build_fact_item(
        indicator,
        raw_name,
        match.group("period") or "",
        quantity,
        state_date,
    )


def _parse_court_clause(clause: str) -> dict[str, object] | None:
    """Разбирает фрагмент о судебных делах.

    Args:
        clause: Фрагмент сведений.

    Returns:
        Словарь с полями показателя или None, если фрагмент не о судебных делах.
    """
    for pattern, indicator, definition in (
        (
            _COURT_UNIQUE_RE,
            "court_cases_total",
            "уникальные дела за весь период",
        ),
        (_COURT_COMPLETED_RE, "court_cases_completed", "завершённые дела"),
        (_COURT_OPEN_RE, "court_cases_open", "открытые дела"),
        (_COURT_PLAIN_RE, "court_cases_total", ""),
    ):
        match = pattern.match(clause)
        if match is None:
            continue
        if indicator == "court_cases_total" and pattern is _COURT_UNIQUE_RE:
            if match.group("all_time") is None:
                definition = "уникальные дела"
        try:
            value = parse_decimal(match.group("value"))
        except ValueError:
            return None
        return {
            "indicator": indicator,
            "definition": definition,
            "period": "",
            "value": value,
            "unit": "дел",
            "state_date": None,
            "copy_of": None,
            "date_unknown": False,
        }
    return None


def _parse_quantity(text: str) -> dict[str, object] | None:
    """Разбирает значение с единицей измерения и примечаниями в скобках.

    Args:
        text: Текст вида «135 млн руб. (копия A)» или «120 (дата неизвестна)».

    Returns:
        Словарь со значением, единицей, копией и признаком отсутствия даты
        или None, если число не найдено.
    """
    base, parentheticals = _strip_trailing_parentheticals(text.strip())
    copy_of: str | None = None
    date_unknown = False
    for note in parentheticals:
        copy_match = _COPY_RE.search(note)
        if copy_match is not None and copy_of is None:
            copy_of = copy_match.group(1)
        lowered = note.casefold()
        if "дата" in lowered and any(
            marker in lowered
            for marker in ("не указан", "неизвест", "отсутств", "не определён")
        ):
            date_unknown = True

    match = _QUANTITY_RE.match(base)
    if match is None:
        return None
    raw_number = match.group("number")
    try:
        value = parse_decimal(raw_number)
    except ValueError:
        return None
    unit = match.group("unit").strip().strip(",;")
    return {
        "value": value,
        "unit": unit,
        "copy_of": copy_of,
        "date_unknown": date_unknown,
        "parentheticals": parentheticals,
    }


def _strip_trailing_parentheticals(text: str) -> tuple[str, list[str]]:
    """Отделяет примечания в круглых скобках в конце текста.

    Args:
        text: Текст значения.

    Returns:
        Кортеж «текст без примечаний, список примечаний».
    """
    notes: list[str] = []
    base = text.strip()
    while True:
        match = re.search(r"\(([^()]*)\)\s*$", base)
        if match is None:
            break
        notes.append(match.group(1).strip())
        base = base[: match.start()].rstrip(" ,;")
    notes.reverse()
    return base, notes


def _quantity_state_date(
    explicit_raw: str | None,
    quantity: dict[str, object],
) -> str | None:
    """Определяет дату состояния по явной дате и примечаниям.

    Args:
        explicit_raw: Явная дата из фрагмента или None.
        quantity: Разобранное значение с примечаниями.

    Returns:
        Дата в ISO или None.
    """
    if quantity["date_unknown"]:
        return None
    if not explicit_raw:
        return None
    try:
        return parse_date(explicit_raw)
    except ValueError:
        return None


def _build_fact_item(
    indicator: str,
    definition: str,
    period: str,
    quantity: dict[str, object],
    state_date: str | None,
) -> dict[str, object]:
    """Формирует промежуточное описание факта.

    Args:
        indicator: Код показателя.
        definition: Определение показателя.
        period: Период показателя.
        quantity: Разобранное значение с единицей измерения.
        state_date: Дата состояния в ISO или None.

    Returns:
        Словарь с полями факта.
    """
    return {
        "indicator": indicator,
        "definition": definition,
        "period": period,
        "value": quantity["value"],
        "unit": quantity["unit"],
        "state_date": state_date,
        "copy_of": quantity["copy_of"],
        "date_unknown": quantity["date_unknown"],
    }


def _default_unit(indicator: str) -> str:
    """Возвращает единицу измерения по умолчанию для известного показателя.

    Args:
        indicator: Код показателя.

    Returns:
        Единица измерения или пустая строка.
    """
    if indicator == "headcount":
        return "чел."
    if indicator in _COURT_INDICATORS:
        return "дел"
    if indicator in {"revenue", "debt"}:
        return "млн руб."
    return ""
