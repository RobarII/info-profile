"""Построение информационного профиля и таблиц отчёта."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

from .models import (
    AuditEntry,
    Contradiction,
    EntitySummary,
    Fact,
    ProfileResult,
    ProfileRow,
    RowIssue,
)
from .schema import (
    DEFAULT_SOURCE_PRIORITY,
    INDICATOR_ORDER,
    disposition_label,
    indicator_label,
    source_priority,
    source_type_label,
    status_label,
)


def list_entities(facts: list[Fact]) -> list[EntitySummary]:
    """Группирует факты по ИНН и формирует список найденных организаций.

    Args:
        facts: Нормализованные факты из проверенной таблицы.

    Returns:
        Список организаций, упорядоченный по ИНН.
    """
    grouped: dict[str, list[Fact]] = defaultdict(list)
    for fact in facts:
        grouped[fact.inn].append(fact)

    entities: list[EntitySummary] = []
    for inn in sorted(grouped, key=str.casefold):
        items = grouped[inn]
        names = sorted({item.company_name for item in items if item.company_name})
        sources = sorted(
            {item.source_id for item in items},
            key=str.casefold,
        )
        entities.append(
            EntitySummary(
                inn=inn,
                company_names=names,
                fact_count=len(items),
                source_ids=sources,
            )
        )
    return entities


def build_profile(
    facts: list[Fact],
    target_inn: str,
    duplicates_removed: int = 0,
    source_row_count: int = 0,
) -> ProfileResult:
    """Строит профиль выбранной организации по нормализованным фактам.

    Args:
        facts: Все факты, прошедшие проверку.
        target_inn: ИНН целевой организации.
        duplicates_removed: Количество удалённых дубликатов строк.
        source_row_count: Количество строк данных в исходном файле.

    Returns:
        Результат с профилем, противоречиями и аудитом.
    """
    target_facts = [fact for fact in facts if fact.inn == target_inn]
    other_facts = [fact for fact in facts if fact.inn != target_inn]
    company_names = sorted(
        {fact.company_name for fact in target_facts if fact.company_name}
    )
    target_name_keys = {name.casefold() for name in company_names}

    audit_entries: list[AuditEntry] = []
    for fact in other_facts:
        if fact.company_name and fact.company_name.casefold() in target_name_keys:
            reason = (
                f"Другой ИНН: {fact.inn}. Совпадает наименование — возможный тёзка; "
                "запись исключена."
            )
        elif fact.source_type == "card":
            reason = (
                f"Другой ИНН: {fact.inn}. Возможный тёзка — запись из карточки "
                "исключена."
            )
        else:
            reason = f"Другой ИНН: {fact.inn}; запись не относится к целевому объекту."
        audit_entries.append(AuditEntry(fact=fact, disposition="excluded", reason=reason))

    grouped: dict[tuple[str, str], list[Fact]] = defaultdict(list)
    for fact in target_facts:
        grouped[(fact.indicator, fact.period)].append(fact)

    rows: list[ProfileRow] = []
    contradictions: list[Contradiction] = []
    for key in sorted(grouped, key=_group_sort_key):
        indicator, period = key
        row, row_audit, row_contradictions = _resolve_group(
            indicator, period, grouped[key]
        )
        rows.append(row)
        audit_entries.extend(row_audit)
        contradictions.extend(row_contradictions)

    audit_entries.sort(key=lambda entry: entry.fact.row_number)
    return ProfileResult(
        target_inn=target_inn,
        company_names=company_names,
        rows=rows,
        contradictions=contradictions,
        audit=audit_entries,
        duplicates_removed=duplicates_removed,
        source_row_count=source_row_count,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


def _group_sort_key(key: tuple[str, str]) -> tuple[int, str, tuple[int, float, str]]:
    """Задаёт порядок строк профиля по показателям и периодам.

    Args:
        key: Пара «код показателя, период».

    Returns:
        Ключ сортировки.
    """
    indicator, period = key
    if indicator in INDICATOR_ORDER:
        rank = INDICATOR_ORDER.index(indicator)
    else:
        rank = len(INDICATOR_ORDER)
    try:
        period_key: tuple[int, float, str] = (0, -float(period), period)
    except ValueError:
        period_key = (1, 0.0, period.casefold())
    return rank, indicator.casefold(), period_key


def _resolve_group(
    indicator: str,
    period: str,
    facts: list[Fact],
) -> tuple[ProfileRow, list[AuditEntry], list[Contradiction]]:
    """Согласует факты одного показателя и периода.

    Args:
        indicator: Код показателя.
        period: Период показателя.
        facts: Факты группы.

    Returns:
        Строка профиля, записи аудита и найденные противоречия.
    """
    label = _build_label(indicator, period)
    buckets: dict[tuple[str, str], list[Fact]] = defaultdict(list)
    for fact in facts:
        bucket_key = (fact.definition.casefold(), fact.state_date or "")
        buckets[bucket_key].append(fact)

    stats: list[tuple[tuple[int, int, int, int, int], tuple[str, str], list[Fact], int]] = []
    for bucket_key, bucket_facts in buckets.items():
        independent = [fact for fact in bucket_facts if not fact.copy_of]
        min_priority = min(
            (source_priority(fact.source_type) for fact in independent),
            default=DEFAULT_SOURCE_PRIORITY + 1,
        )
        independent_sources = {fact.source_id for fact in independent}
        score = (
            1 if bucket_key[0] else 0,
            1 if bucket_key[1] else 0,
            -min_priority,
            len(independent_sources),
            len(independent),
        )
        stats.append((score, bucket_key, bucket_facts, min_priority))

    best_score = max(item[0] for item in stats)
    top_buckets = [item for item in stats if item[0] == best_score]
    if len(top_buckets) > 1:
        return _resolve_ambiguous_buckets(indicator, period, label, stats, top_buckets)

    _, winning_key, winning_facts, winning_priority = top_buckets[0]
    winning_representative = next(
        (fact for fact in winning_facts if not fact.copy_of),
        winning_facts[0],
    )
    audit_entries: list[AuditEntry] = []
    contradictions: list[Contradiction] = []
    issues: list[RowIssue] = []

    for score, bucket_key, bucket_facts, _ in stats:
        if bucket_key == winning_key:
            continue
        for fact in bucket_facts:
            reason = _incomparability_reason(fact, winning_representative)
            issues.append(RowIssue(fact=fact, kind="not_comparable", reason=reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="not_comparable", reason=reason)
            )

    independent = [fact for fact in winning_facts if not fact.copy_of]
    copies = [fact for fact in winning_facts if fact.copy_of]
    state_date = winning_key[1] or None

    if not independent:
        reason = (
            "В выбранной группе есть только копии источников; "
            "независимого подтверждения нет, значение не выбрано."
        )
        for fact in copies:
            issue_reason = (
                f"{fact.source_id}: копия источника {fact.copy_of or '—'}; "
                "независимый первоисточник отсутствует."
            )
            issues.append(RowIssue(fact=fact, kind="copy", reason=issue_reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="copy", reason=issue_reason)
            )
        row = ProfileRow(
            indicator=indicator,
            period=period,
            label=label,
            value=None,
            unit=_most_common_unit(winning_facts),
            state_date=state_date,
            source_ids=[],
            status="unconfirmed_copy",
            justification=reason,
            issues=issues,
        )
        return row, audit_entries, contradictions

    by_value: dict[Decimal, list[Fact]] = defaultdict(list)
    for fact in independent:
        by_value[fact.value].append(fact)
    value_priority = {
        value: min(source_priority(fact.source_type) for fact in value_facts)
        for value, value_facts in by_value.items()
    }
    best_priority = min(value_priority.values())
    top_values = [
        value for value, priority in value_priority.items() if priority == best_priority
    ]

    if len(top_values) > 1:
        unit = _most_common_unit(independent)
        parts = []
        for value in top_values:
            source_ids = _ordered_sources(by_value[value])
            parts.append(
                f"{', '.join(source_ids)}: {_format_quantity(value, unit)}"
            )
        base_reason = (
            f"Неразрешённое противоречие равноправных источников "
            f"(приоритет {best_priority}): {'; '.join(parts)}. Значение не выбрано."
        )
        for fact in independent:
            if fact.value in top_values:
                issue_reason = base_reason
                disposition = "unresolved"
                contradictions.append(
                    Contradiction(
                        indicator=indicator,
                        period=period,
                        label=label,
                        fact=fact,
                        selected_value=None,
                        selected_sources=[],
                        comment=base_reason,
                    )
                )
            else:
                issue_reason = (
                    f"{fact.source_id}: значение {_format_quantity(fact.value, fact.unit)} "
                    "не выбирается из-за конфликта равноправных источников."
                )
                disposition = "contradiction"
            issues.append(RowIssue(fact=fact, kind="contradiction", reason=issue_reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition=disposition, reason=issue_reason)
            )
        for fact in copies:
            issue_reason = _copy_reason(fact, None)
            issues.append(RowIssue(fact=fact, kind="copy", reason=issue_reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="copy", reason=issue_reason)
            )
        row = ProfileRow(
            indicator=indicator,
            period=period,
            label=label,
            value=None,
            unit=unit,
            state_date=state_date,
            source_ids=[],
            status="unresolved_contradiction",
            justification=base_reason,
            issues=issues,
        )
        return row, audit_entries, contradictions

    selected_value = top_values[0]
    selected_facts = by_value[selected_value]
    selected_sources = _ordered_sources(selected_facts)
    unit = _most_common_unit(selected_facts)
    selected_description = _describe_sources(selected_facts)
    if len(selected_sources) > 1:
        base_reason = (
            f"Значение {_format_quantity(selected_value, unit)} подтверждено "
            f"независимыми источниками: {selected_description}."
        )
    else:
        base_reason = (
            f"Выбрано значение {_format_quantity(selected_value, unit)} "
            f"по источнику {selected_description}."
        )

    for fact in selected_facts:
        if source_priority(fact.source_type) == best_priority:
            reason = "Выбрано как наиболее приоритетное значение."
        else:
            reason = "Независимо подтверждает выбранное значение."
        audit_entries.append(
            AuditEntry(fact=fact, disposition="selected", reason=reason)
        )

    other_independent = [
        fact for fact in independent if fact.value != selected_value
    ]
    for fact in other_independent:
        reason = (
            f"{fact.source_id}: противоречит выбранному значению "
            f"{_format_quantity(selected_value, unit)} ({_format_quantity(fact.value, fact.unit)}); "
            f"тип «{source_type_label(fact.source_type)}», приоритет "
            f"{source_priority(fact.source_type)} ниже, чем у выбранного источника."
        )
        issues.append(RowIssue(fact=fact, kind="contradiction", reason=reason))
        audit_entries.append(
            AuditEntry(fact=fact, disposition="contradiction", reason=reason)
        )
        contradictions.append(
            Contradiction(
                indicator=indicator,
                period=period,
                label=label,
                fact=fact,
                selected_value=selected_value,
                selected_sources=selected_sources,
                comment=reason,
            )
        )

    for fact in copies:
        reason = _copy_reason(fact, selected_value)
        issues.append(RowIssue(fact=fact, kind="copy", reason=reason))
        audit_entries.append(
            AuditEntry(fact=fact, disposition="copy", reason=reason)
        )

    status = "resolved_with_contradiction" if other_independent else "confirmed"
    justification_parts = [base_reason] + [issue.reason for issue in issues]
    row = ProfileRow(
        indicator=indicator,
        period=period,
        label=label,
        value=selected_value,
        unit=unit,
        state_date=state_date,
        source_ids=selected_sources,
        status=status,
        justification=" ".join(justification_parts),
        issues=issues,
    )
    return row, audit_entries, contradictions


def _resolve_ambiguous_buckets(
    indicator: str,
    period: str,
    label: str,
    stats: list[tuple[tuple[int, int, int, int, int], tuple[str, str], list[Fact], int]],
    top_buckets: list[tuple[tuple[int, int, int, int, int], tuple[str, str], list[Fact], int]],
) -> tuple[ProfileRow, list[AuditEntry], list[Contradiction]]:
    """Обрабатывает несколько равнозначных несопоставимых групп фактов.

    Args:
        indicator: Код показателя.
        period: Период показателя.
        label: Подпись строки профиля.
        stats: Статистика всех групп сопоставимости.
        top_buckets: Группы с максимальной оценкой качества.

    Returns:
        Строка профиля без выбранного значения, аудит и противоречия.
    """
    top_keys = {item[1] for item in top_buckets}
    top_facts = [fact for item in top_buckets for fact in item[2]]
    all_facts = [fact for item in stats for fact in item[2]]
    parts = [
        f"{fact.source_id}: {_format_quantity(fact.value, fact.unit)}"
        for fact in top_facts
        if not fact.copy_of
    ]
    base_reason = (
        "Несколько равнозначных групп фактов различаются определением или датой "
        f"состояния ({'; '.join(parts)}). Значение не выбрано."
    )
    audit_entries: list[AuditEntry] = []
    contradictions: list[Contradiction] = []
    issues: list[RowIssue] = []
    representative = next(
        (fact for fact in top_facts if not fact.copy_of),
        top_facts[0],
    )
    for fact in all_facts:
        if fact.copy_of:
            reason = _copy_reason(fact, None)
            issues.append(RowIssue(fact=fact, kind="copy", reason=reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="copy", reason=reason)
            )
        elif (fact.definition.casefold(), fact.state_date or "") in top_keys:
            issues.append(RowIssue(fact=fact, kind="contradiction", reason=base_reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="unresolved", reason=base_reason)
            )
            contradictions.append(
                Contradiction(
                    indicator=indicator,
                    period=period,
                    label=label,
                    fact=fact,
                    selected_value=None,
                    selected_sources=[],
                    comment=base_reason,
                )
            )
        else:
            reason = _incomparability_reason(fact, representative)
            issues.append(RowIssue(fact=fact, kind="not_comparable", reason=reason))
            audit_entries.append(
                AuditEntry(fact=fact, disposition="not_comparable", reason=reason)
            )
    row = ProfileRow(
        indicator=indicator,
        period=period,
        label=label,
        value=None,
        unit=_most_common_unit(all_facts),
        state_date=representative.state_date,
        source_ids=[],
        status="unresolved_contradiction",
        justification=base_reason,
        issues=issues,
    )
    return row, audit_entries, contradictions


def _incomparability_reason(fact: Fact, winner: Fact) -> str:
    """Объясняет, почему факт несопоставим с выбранным значением.

    Args:
        fact: Несопоставимый факт.
        winner: Факт из выбранной группы сопоставимости.

    Returns:
        Текст пояснения.
    """
    reasons: list[str] = []
    if fact.definition.casefold() != winner.definition.casefold():
        if not fact.definition:
            reasons.append("не указано определение показателя")
        elif not winner.definition:
            reasons.append("определение не задано у выбранного значения")
        else:
            reasons.append(
                f"определение «{fact.definition}» отличается от «{winner.definition}»"
            )
    if (fact.state_date or "") != (winner.state_date or ""):
        if not fact.state_date:
            reasons.append("не указана дата состояния")
        elif not winner.state_date:
            reasons.append(
                f"указана дата состояния {fact.state_date}, отсутствующая у выбранного значения"
            )
        else:
            reasons.append(
                f"дата состояния {fact.state_date} отличается от {winner.state_date}"
            )
    if not reasons:
        reasons.append("отличается определение или дата состояния")
    return (
        f"{fact.source_id}: {_format_quantity(fact.value, fact.unit)} — "
        f"несопоставимо: {'; '.join(reasons)}."
    )


def _copy_reason(fact: Fact, selected_value: Decimal | None) -> str:
    """Формирует пояснение для факта-копии.

    Args:
        fact: Факт-копия.
        selected_value: Выбранное значение показателя или None.

    Returns:
        Текст пояснения.
    """
    original = fact.copy_of or "—"
    if selected_value is not None and fact.value == selected_value:
        return (
            f"{fact.source_id}: копия источника {original}; значение совпадает с выбранным, "
            "но копия не является независимым подтверждением."
        )
    return (
        f"{fact.source_id}: копия источника {original}; значение "
        f"{_format_quantity(fact.value, fact.unit)} не совпадает с выбранным "
        "и не учитывается."
    )


def _ordered_sources(facts: list[Fact]) -> list[str]:
    """Возвращает уникальные коды источников в порядке приоритета.

    Args:
        facts: Факты, среди которых нужно собрать источники.

    Returns:
        Список кодов источников.
    """
    priority_by_source: dict[str, int] = {}
    for fact in facts:
        priority = source_priority(fact.source_type)
        current = priority_by_source.get(fact.source_id)
        if current is None or priority < current:
            priority_by_source[fact.source_id] = priority
    return sorted(
        priority_by_source,
        key=lambda source_id: (priority_by_source[source_id], source_id.casefold()),
    )


def _describe_sources(facts: list[Fact]) -> str:
    """Описывает источники с типом и приоритетом для обоснования.

    Args:
        facts: Факты выбранного значения.

    Returns:
        Строка с перечислением источников.
    """
    by_source: dict[str, Fact] = {}
    for fact in facts:
        current = by_source.get(fact.source_id)
        if current is None or source_priority(fact.source_type) < source_priority(
            current.source_type
        ):
            by_source[fact.source_id] = fact
    ordered = _ordered_sources(list(by_source.values()))
    parts = []
    for source_id in ordered:
        fact = by_source[source_id]
        parts.append(
            f"{source_id} ({source_type_label(fact.source_type)}, "
            f"приоритет {source_priority(fact.source_type)})"
        )
    return ", ".join(parts)


def _most_common_unit(facts: list[Fact]) -> str:
    """Определяет наиболее часто встречающуюся единицу измерения.

    Args:
        facts: Факты группы.

    Returns:
        Единица измерения или пустая строка.
    """
    units = [fact.unit for fact in facts if fact.unit]
    if not units:
        return ""
    return Counter(units).most_common(1)[0][0]


def _build_label(indicator: str, period: str) -> str:
    """Строит человекочитаемую подпись показателя с периодом.

    Args:
        indicator: Код показателя.
        period: Период.

    Returns:
        Подпись для профиля.
    """
    base = indicator_label(indicator)
    if not period:
        return base
    if period.casefold() == "all":
        return f"{base} (за весь период)"
    return f"{base} ({period})"


def _period_display(period: str) -> str:
    """Возвращает период для отображения в таблицах.

    Args:
        period: Значение периода.

    Returns:
        «—» для пустого периода, «за весь период» для all, иначе сам период.
    """
    if not period:
        return "—"
    if period.casefold() == "all":
        return "за весь период"
    return period


def _format_decimal(value: Decimal | None) -> str:
    """Форматирует число без лишних нулей и экспоненты.

    Args:
        value: Число или None.

    Returns:
        Строковое представление числа или «—».
    """
    if value is None:
        return "—"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"-0", ""}:
        text = "0"
    return text


def _format_quantity(value: Decimal, unit: str) -> str:
    """Форматирует значение вместе с единицей измерения.

    Args:
        value: Числовое значение.
        unit: Единица измерения.

    Returns:
        Строка «значение единица».
    """
    number = _format_decimal(value)
    return f"{number} {unit}".strip()


def profile_table(result: ProfileResult) -> tuple[list[str], list[list[str]]]:
    """Формирует основную таблицу профиля для отображения и экспорта.

    Args:
        result: Результат построения профиля.

    Returns:
        Кортеж из заголовков и строк таблицы.
    """
    headers = [
        "Показатель",
        "Период",
        "Значение",
        "Ед. изм.",
        "На дату",
        "Источники",
        "Статус",
        "Обоснование",
    ]
    rows: list[list[str]] = []
    for row in result.rows:
        rows.append(
            [
                row.label,
                _period_display(row.period),
                _format_decimal(row.value),
                row.unit or "—",
                row.state_date or "—",
                ", ".join(row.source_ids) or "—",
                status_label(row.status),
                row.justification,
            ]
        )
    return headers, rows


def contradictions_table(
    result: ProfileResult,
) -> tuple[list[str], list[list[str]]]:
    """Формирует таблицу неразрешённых противоречий.

    Args:
        result: Результат построения профиля.

    Returns:
        Кортеж из заголовков и строк таблицы.
    """
    headers = [
        "Показатель",
        "Период",
        "Код источника",
        "Тип источника",
        "Значение",
        "Ед. изм.",
        "Комментарий",
    ]
    rows: list[list[str]] = []
    for item in result.contradictions:
        rows.append(
            [
                item.label,
                _period_display(item.period),
                item.fact.source_id,
                source_type_label(item.fact.source_type),
                _format_decimal(item.fact.value),
                item.fact.unit or "—",
                item.comment,
            ]
        )
    return headers, rows


def audit_table(result: ProfileResult) -> tuple[list[str], list[list[str]]]:
    """Формирует таблицу аудита всех исходных фактов.

    Args:
        result: Результат построения профиля.

    Returns:
        Кортеж из заголовков и строк таблицы.
    """
    headers = [
        "Код источника",
        "Тип источника",
        "ИНН",
        "Наименование",
        "Показатель",
        "Период",
        "Значение",
        "Ед. изм.",
        "Статус",
        "Пояснение",
        "Дата публикации",
        "Дата состояния",
        "Определение",
        "Копия источника",
        "Примечание",
    ]
    rows: list[list[str]] = []
    for entry in result.audit:
        fact = entry.fact
        rows.append(
            [
                fact.source_id,
                source_type_label(fact.source_type),
                fact.inn,
                fact.company_name or "—",
                fact.indicator,
                _period_display(fact.period),
                _format_decimal(fact.value),
                fact.unit or "—",
                disposition_label(entry.disposition),
                entry.reason,
                fact.publication_date or "—",
                fact.state_date or "—",
                fact.definition or "—",
                fact.copy_of or "—",
                fact.note or "—",
            ]
        )
    return headers, rows


def summary_items(result: ProfileResult) -> list[tuple[str, str]]:
    """Формирует сводные показатели отчёта.

    Args:
        result: Результат построения профиля.

    Returns:
        Список пар «параметр — значение».
    """
    company = ", ".join(result.company_names) or "—"
    return [
        ("Целевой ИНН", result.target_inn),
        ("Компания", company),
        ("Строк в исходном файле", str(result.source_row_count)),
        ("Фактов в аудите", str(len(result.audit))),
        ("Удалено дублей", str(result.duplicates_removed)),
        ("Показателей в профиле", str(len(result.rows))),
        ("Неразрешённых противоречий", str(len(result.contradictions))),
        ("Несопоставимых фактов", str(result.not_comparable_count)),
        ("Копий источников", str(result.copy_count)),
        ("Исключено записей (другой ИНН)", str(result.excluded_count)),
        ("Сформировано", result.generated_at),
        (
            "Примечание",
            "Профиль сформирован по правилам приоритета и сопоставимости "
            "источников и не является юридическим заключением.",
        ),
    ]
