"""Вспомогательные функции для тестов."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook

from info_profile.schema import SCHEMA_COLUMNS

COMPACT_HEADERS = ["Источник", "Дата публикации", "Сведения"]


def compact_row(
    source: str = "A — годовой отчёт",
    publication_date: str = "20.03.2026",
    details: str = "ИНН 7700000000; выручка 2025: 100 млн руб.",
) -> list[str]:
    """Создаёт строку компактной таблицы источников.

    Args:
        source: Значение колонки «Источник».
        publication_date: Значение колонки «Дата публикации».
        details: Значение колонки «Сведения».

    Returns:
        Список из трёх значений.
    """
    return [source, publication_date, details]


def fact_row(
    source_id: str = "A",
    source_type: str = "primary_report",
    publication_date: str = "2026-03-20",
    company_name: str = "ООО «Тест»",
    inn: str = "7700000000",
    indicator: str = "revenue",
    period: str = "2025",
    state_date: str = "",
    definition: str = "выручка",
    value: str = "100",
    unit: str = "млн руб.",
    copy_of: str = "",
    note: str = "",
) -> list[str]:
    """Создаёт строку данных по канонической схеме.

    Args:
        source_id: Код источника.
        source_type: Тип источника.
        publication_date: Дата публикации.
        company_name: Наименование компании.
        inn: ИНН.
        indicator: Код показателя.
        period: Период.
        state_date: Дата состояния.
        definition: Определение показателя.
        value: Значение.
        unit: Единица измерения.
        copy_of: Источник, с которого скопированы данные.
        note: Примечание.

    Returns:
        Список значений в порядке SCHEMA_COLUMNS.
    """
    return [
        source_id,
        source_type,
        publication_date,
        company_name,
        inn,
        indicator,
        period,
        state_date,
        definition,
        value,
        unit,
        copy_of,
        note,
    ]


def write_csv(
    path: Path,
    rows: list[list[str]],
    headers: list[str] | None = None,
    delimiter: str = ";",
    encoding: str = "utf-8-sig",
) -> Path:
    """Записывает CSV-файл для теста.

    Args:
        path: Путь файла.
        rows: Строки данных.
        headers: Заголовки; по умолчанию каноническая схема.
        delimiter: Разделитель колонок.
        encoding: Кодировка файла.

    Returns:
        Путь к созданному файлу.
    """
    columns = headers or SCHEMA_COLUMNS
    with path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        writer.writerow(columns)
        writer.writerows(rows)
    return path


def write_xlsx(
    path: Path,
    rows: list[list[object]],
    headers: list[str] | None = None,
    sheet_name: str = "facts",
) -> Path:
    """Записывает XLSX-файл для теста.

    Args:
        path: Путь файла.
        rows: Строки данных.
        headers: Заголовки; по умолчанию каноническая схема.
        sheet_name: Имя листа.

    Returns:
        Путь к созданному файлу.
    """
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name
    worksheet.append(headers or SCHEMA_COLUMNS)
    for row in rows:
        worksheet.append(row)
    workbook.save(path)
    return path
