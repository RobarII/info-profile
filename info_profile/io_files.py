"""Чтение входных таблиц и сохранение результата профиля."""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import ProfileResult, TableData, TableLoadError
from .profile_builder import (
    audit_table,
    contradictions_table,
    profile_table,
    summary_items,
)

CSV_EXTENSIONS = {".csv", ".txt"}
EXCEL_EXTENSIONS = {".xlsx"}
SUPPORTED_EXTENSIONS = CSV_EXTENSIONS | EXCEL_EXTENSIONS
DELIMITER_CANDIDATES = (";", ",", "\t", "|")
TEXT_ENCODINGS = ("utf-8", "cp1251")
WRAP_HEADERS = {
    "Обоснование",
    "Комментарий",
    "Пояснение",
    "Примечание",
    "Определение",
    "Наименование",
}


def read_table(path: str | Path) -> TableData:
    """Читает CSV, TXT или XLSX и определяет параметры файла.

    Args:
        path: Путь к входному файлу.

    Returns:
        Таблица с заголовками, строками и метаданными файла.

    Raises:
        TableLoadError: Файл отсутствует, не поддерживается или повреждён.
    """
    file_path = Path(path).expanduser()
    if not file_path.exists():
        raise TableLoadError(f"Файл не найден: {file_path}")
    if not file_path.is_file():
        raise TableLoadError(f"Путь не является файлом: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix in CSV_EXTENSIONS:
        return _read_delimited(file_path)
    if suffix in EXCEL_EXTENSIONS:
        return _read_xlsx(file_path)
    raise TableLoadError(
        "Неподдерживаемый формат файла. Ожидается CSV, TXT или XLSX."
    )


def _read_delimited(path: Path) -> TableData:
    """Читает текстовый файл с автоопределением кодировки и разделителя.

    Args:
        path: Путь к CSV или TXT файлу.

    Returns:
        Загруженная таблица.

    Raises:
        TableLoadError: Файл пуст или не содержит данных.
    """
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TableLoadError(f"Не удалось прочитать файл: {exc}") from exc
    if not raw.strip():
        raise TableLoadError("Файл пуст.")

    text, encoding = _decode_text(raw)
    delimiter = detect_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    parsed = [
        [cell.strip() for cell in row]
        for row in reader
        if any(cell.strip() for cell in row)
    ]
    headers, rows = _split_headers(parsed, "Файл не содержит строк данных.")
    return TableData(
        path=path,
        file_format="csv",
        headers=headers,
        rows=_pad_rows(rows, len(headers)),
        encoding=encoding,
        delimiter=delimiter,
    )


def _decode_text(raw: bytes) -> tuple[str, str]:
    """Определяет кодировку текста и декодирует его.

    Args:
        raw: Байтовое содержимое файла.

    Returns:
        Кортеж из текста и названия кодировки.
    """
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    for encoding in TEXT_ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1251", errors="replace"), "cp1251"


def detect_delimiter(text: str) -> str:
    """Определяет разделитель колонок CSV по началу текста.

    Args:
        text: Декодированный текст файла.

    Returns:
        Символ-разделитель: «;», «,», табуляция или «|».
    """
    lines = [line for line in text.splitlines() if line.strip()][:40]
    if not lines:
        return ","
    sample = "\n".join(lines)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters="".join(DELIMITER_CANDIDATES))
        if dialect.delimiter in DELIMITER_CANDIDATES:
            return dialect.delimiter
    except csv.Error:
        pass
    counts = {
        delimiter: sum(line.count(delimiter) for line in lines)
        for delimiter in DELIMITER_CANDIDATES
    }
    best = max(DELIMITER_CANDIDATES, key=lambda item: counts[item])
    return best if counts[best] > 0 else ","


def _read_xlsx(path: Path) -> TableData:
    """Читает активный лист книги Excel.

    Args:
        path: Путь к файлу XLSX.

    Returns:
        Загруженная таблица.

    Raises:
        TableLoadError: Книга повреждена или не содержит данных.
    """
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise TableLoadError(f"Не удалось открыть книгу Excel: {exc}") from exc
    try:
        worksheet = workbook.active or workbook.worksheets[0]
        raw_rows = []
        for row in worksheet.iter_rows(values_only=True):
            cells = [_stringify_cell(value) for value in row]
            while cells and cells[-1] == "":
                cells.pop()
            if any(cells):
                raw_rows.append(cells)
        sheet_name = worksheet.title
    finally:
        workbook.close()

    headers, rows = _split_headers(raw_rows, "Лист Excel не содержит данных.")
    return TableData(
        path=path,
        file_format="xlsx",
        headers=headers,
        rows=_pad_rows(rows, len(headers)),
        sheet_name=sheet_name,
    )


def _stringify_cell(value: Any) -> str:
    """Преобразует значение ячейки Excel в строку.

    Args:
        value: Значение ячейки.

    Returns:
        Строковое представление значения.
    """
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.time() == datetime.min.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return format(value, ".15g")
    return str(value).strip()


def _split_headers(
    raw_rows: list[list[str]],
    empty_message: str,
) -> tuple[list[str], list[list[str]]]:
    """Отделяет первую непустую строку как заголовок от данных.

    Args:
        raw_rows: Строки файла без пустых строк.
        empty_message: Текст ошибки для пустого файла.

    Returns:
        Кортеж из заголовков и строк данных.

    Raises:
        TableLoadError: В файле нет ни одной строки.
    """
    if not raw_rows:
        raise TableLoadError(empty_message)
    headers = [cell.strip() for cell in raw_rows[0]]
    return headers, raw_rows[1:]


def _pad_rows(rows: list[list[str]], width: int) -> list[list[str]]:
    """Дополняет короткие строки пустыми ячейками до ширины заголовка.

    Args:
        rows: Исходные строки данных.
        width: Количество колонок в заголовке.

    Returns:
        Строки, длина которых не меньше width.
    """
    padded = []
    for row in rows:
        cells = list(row)
        if len(cells) < width:
            cells.extend([""] * (width - len(cells)))
        padded.append(cells)
    return padded


def export_profile(result: ProfileResult, path: str | Path) -> Path:
    """Сохраняет результат профиля в XLSX или CSV.

    Args:
        result: Построенный профиль организации.
        path: Желаемый путь сохранения; расширение определяет формат.

    Returns:
        Фактический путь сохранённого файла.

    Raises:
        OSError: Не удалось создать файл или папку.
    """
    target = Path(path).expanduser()
    suffix = target.suffix.lower()
    if suffix not in {".xlsx", ".csv"}:
        target = target.with_suffix(".xlsx")
        suffix = ".xlsx"
    target.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".csv":
        _export_csv(result, target)
    else:
        _export_xlsx(result, target)
    return target


def _export_csv(result: ProfileResult, path: Path) -> None:
    """Сохраняет основную таблицу профиля в CSV.

    Args:
        result: Построенный профиль организации.
        path: Путь сохранения.

    Returns:
        None.
    """
    headers, rows = profile_table(result)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\r\n")
        writer.writerow(headers)
        writer.writerows(rows)


def _export_xlsx(result: ProfileResult, path: Path) -> None:
    """Сохраняет полный отчёт профиля в книгу Excel.

    Args:
        result: Построенный профиль организации.
        path: Путь сохранения.

    Returns:
        None.
    """
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Сводка"
    _write_sheet(
        summary_sheet,
        ["Параметр", "Значение"],
        [[key, value] for key, value in summary_items(result)],
        autofilter=False,
    )

    profile_sheet = workbook.create_sheet("Профиль")
    headers, rows = profile_table(result)
    _write_sheet(profile_sheet, headers, rows)

    contradictions_sheet = workbook.create_sheet("Противоречия")
    c_headers, c_rows = contradictions_table(result)
    if not c_rows:
        c_rows = [["Неразрешённых противоречий не найдено"] + [""] * (len(c_headers) - 1)]
    _write_sheet(contradictions_sheet, c_headers, c_rows)

    audit_sheet = workbook.create_sheet("Аудит")
    a_headers, a_rows = audit_table(result)
    _write_sheet(audit_sheet, a_headers, a_rows)

    workbook.active = workbook.sheetnames.index("Профиль")
    workbook.save(path)


def _write_sheet(
    worksheet: Any,
    headers: list[str],
    rows: list[list[str]],
    autofilter: bool = True,
) -> None:
    """Записывает оформленную таблицу на лист Excel.

    Args:
        worksheet: Лист книги Excel.
        headers: Заголовки колонок.
        rows: Строки данных.
        autofilter: Включать ли автофильтр по заголовку.

    Returns:
        None.
    """
    header_fill = PatternFill("solid", fgColor="FDE3C8")
    header_font = Font(bold=True, color="7C2D12")
    thin = Side(style="thin", color="EAD7BD")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for column_index, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=1, column=column_index, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = border

    for row in rows:
        clean_row = ["" if value is None else str(value) for value in row]
        worksheet.append(clean_row)

    wrap_indices = {
        index
        for index, header in enumerate(headers, start=1)
        if header in WRAP_HEADERS
    }
    for row_index in range(2, worksheet.max_row + 1):
        for column_index in range(1, len(headers) + 1):
            cell = worksheet.cell(row=row_index, column=column_index)
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=column_index in wrap_indices,
            )

    for column_index, header in enumerate(headers, start=1):
        longest = len(str(header))
        for row_index in range(2, worksheet.max_row + 1):
            value = worksheet.cell(row=row_index, column=column_index).value
            longest = max(longest, len(str(value or "")))
        width = min(max(longest + 2, 10), 46)
        worksheet.column_dimensions[get_column_letter(column_index)].width = width

    for row_index in range(2, worksheet.max_row + 1):
        line_count = 1
        for column_index in wrap_indices:
            value = str(worksheet.cell(row=row_index, column=column_index).value or "")
            width = worksheet.column_dimensions[get_column_letter(column_index)].width or 20
            line_count = max(line_count, math.ceil(len(value) / max(width - 2, 5)))
        worksheet.row_dimensions[row_index].height = min(15 * line_count + 4, 150)

    worksheet.freeze_panes = "A2"
    if autofilter and worksheet.max_row >= 1:
        worksheet.auto_filter.ref = (
            f"A1:{get_column_letter(len(headers))}{worksheet.max_row}"
        )
