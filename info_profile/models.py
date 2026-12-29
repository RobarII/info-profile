"""Модели данных приложения информационного профиля."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


class TableLoadError(Exception):
    """Ошибка чтения входной таблицы."""


@dataclass
class TableData:
    """Загруженная таблица с метаданными файла."""

    path: Path
    file_format: str
    headers: list[str]
    rows: list[list[str]]
    encoding: str | None = None
    delimiter: str | None = None
    sheet_name: str | None = None

    def preview(self, limit: int = 10) -> list[list[str]]:
        """Возвращает первые строки таблицы для предпросмотра.

        Args:
            limit: Максимальное количество строк.

        Returns:
            Список строк таблицы, не превышающий limit.
        """
        return self.rows[:limit]


@dataclass
class ValidationIssue:
    """Замечание проверки входной таблицы."""

    severity: str
    message: str
    row: int | None = None
    column: str | None = None

    @property
    def severity_label(self) -> str:
        """Возвращает русскую подпись уровня важности замечания.

        Returns:
            Строка «Ошибка», «Предупреждение» или «Информация».
        """
        return {
            "error": "Ошибка",
            "warning": "Предупреждение",
            "info": "Информация",
        }.get(self.severity, self.severity)


@dataclass
class ValidationResult:
    """Результат проверки таблицы и нормализованные факты."""

    facts: list[Fact] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    duplicates_removed: int = 0
    columns_found: list[str] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        """Показывает, есть ли в отчёте ошибки.

        Returns:
            True, если найдено хотя бы одно замечание уровня error.
        """
        return any(issue.severity == "error" for issue in self.issues)

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Возвращает предупреждения проверки.

        Returns:
            Список замечаний уровня warning.
        """
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def errors(self) -> list[ValidationIssue]:
        """Возвращает ошибки проверки.

        Returns:
            Список замечаний уровня error.
        """
        return [issue for issue in self.issues if issue.severity == "error"]


@dataclass
class Fact:
    """Нормализованный факт из одного источника."""

    row_number: int
    source_id: str
    source_type: str
    publication_date: str | None
    company_name: str
    inn: str
    indicator: str
    period: str
    state_date: str | None
    definition: str
    value: Decimal
    unit: str
    copy_of: str | None
    note: str


@dataclass
class EntitySummary:
    """Сводка по найденной организации (ИНН)."""

    inn: str
    company_names: list[str]
    fact_count: int
    source_ids: list[str]


@dataclass
class RowIssue:
    """Замечание к факту внутри показателя профиля."""

    fact: Fact
    kind: str
    reason: str


@dataclass
class ProfileRow:
    """Итоговая строка профиля по одному показателю и периоду."""

    indicator: str
    period: str
    label: str
    value: Decimal | None
    unit: str
    state_date: str | None
    source_ids: list[str]
    status: str
    justification: str
    issues: list[RowIssue] = field(default_factory=list)


@dataclass
class Contradiction:
    """Неразрешённое противоречие между фактами."""

    indicator: str
    period: str
    label: str
    fact: Fact
    selected_value: Decimal | None
    selected_sources: list[str]
    comment: str


@dataclass
class AuditEntry:
    """Запись аудита с итоговой ролью исходного факта."""

    fact: Fact
    disposition: str
    reason: str


@dataclass
class ProfileResult:
    """Полный результат построения профиля выбранной организации."""

    target_inn: str
    company_names: list[str]
    rows: list[ProfileRow]
    contradictions: list[Contradiction]
    audit: list[AuditEntry]
    duplicates_removed: int = 0
    source_row_count: int = 0
    generated_at: str = ""

    @property
    def excluded_count(self) -> int:
        """Возвращает количество записей, исключённых по другому ИНН.

        Returns:
            Число записей аудита со статусом excluded.
        """
        return sum(1 for entry in self.audit if entry.disposition == "excluded")

    @property
    def not_comparable_count(self) -> int:
        """Возвращает количество несопоставимых фактов.

        Returns:
            Число записей аудита со статусом not_comparable.
        """
        return sum(1 for entry in self.audit if entry.disposition == "not_comparable")

    @property
    def copy_count(self) -> int:
        """Возвращает количество фактов-копий.

        Returns:
            Число записей аудита со статусом copy.
        """
        return sum(1 for entry in self.audit if entry.disposition == "copy")
