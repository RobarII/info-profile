"""Консольный интерфейс построения информационного профиля."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from .io_files import export_profile, read_table
from .models import (
    EntitySummary,
    ProfileResult,
    TableData,
    TableLoadError,
    ValidationResult,
)
from .profile_builder import build_profile, list_entities
from .schema import status_label
from .validator import validate_table

SEPARATOR_LINE = "=" * 64
THIN_LINE = "-" * 64


def configure_stdio() -> None:
    """Настраивает потоки вывода в UTF-8 для корректной кириллицы.

    Returns:
        None.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    """Запускает консольный сценарий построения профиля.

    Args:
        argv: Аргументы командной строки без имени программы.

    Returns:
        Код завершения процесса.
    """
    configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in {"-h", "--help", "/?"}:
        _print_usage()
        return 0

    _print_header()
    raw_path = args[0] if args else _ask_input_path()
    if raw_path is None:
        print("Ввод прерван.")
        return 0
    path = _clean_path(raw_path)
    if not str(path):
        print("Путь к файлу не указан.")
        return 1

    try:
        table = read_table(path)
        report = validate_table(table)
    except TableLoadError as exc:
        print(f"Ошибка загрузки файла: {exc}")
        return 1

    _print_check(table, report)
    if report.has_errors:
        print("Исправьте ошибки в файле и запустите проверку снова.")
        return 1

    confirmed = _ask_confirm("Продолжить построение профиля? [Y/n]: ")
    if confirmed is None:
        print("Ввод прерван.")
        return 0
    if not confirmed:
        print("Операция отменена пользователем.")
        return 0

    entities = list_entities(report.facts)
    if not entities:
        print("В таблице не найдено ни одной организации по ИНН.")
        return 1
    _print_entities(entities)
    target_inn = _ask_entity(entities)
    if target_inn is None:
        print("Ввод прерван.")
        return 0

    result = build_profile(
        report.facts,
        target_inn,
        duplicates_removed=report.duplicates_removed,
        source_row_count=len(table.rows),
    )
    _print_profile_preview(result)

    output_format = _ask_output_format()
    if output_format is None:
        print("Ввод прерван.")
        return 0
    output_path = _ask_output_path(target_inn, output_format)
    if output_path is None:
        print("Ввод прерван.")
        return 0
    try:
        saved = export_profile(result, output_path)
    except OSError as exc:
        print(f"Не удалось сохранить файл: {exc}")
        return 1

    print()
    print(THIN_LINE)
    print(f"Готово. Результат сохранён: {saved}")
    if saved.suffix.lower() == ".xlsx":
        print(
            "Формат XLSX содержит листы «Профиль», «Противоречия», «Аудит», "
            "«Сводка»."
        )
    else:
        print("Формат CSV содержит таблицу «Профиль».")
    print(THIN_LINE)
    return 0


def _print_usage() -> None:
    """Выводит краткую справку по запуску CLI.

    Returns:
        None.
    """
    print("Использование: CLI.bat [путь_к_файлу.csv|xlsx]")
    print("Без аргумента путь можно перетащить в терминал или ввести вручную.")


def _print_header() -> None:
    """Выводит приветствие и краткое описание сценария.

    Returns:
        None.
    """
    print(SEPARATOR_LINE)
    print("  ИНФОРМАЦИОННЫЙ ПРОФИЛЬ КОМПАНИИ")
    print(SEPARATOR_LINE)
    print("Программа читает таблицу CSV/TXT/XLSX, проверяет структуру и")
    print("показывает первые 10 строк, находит организации по ИНН и строит")
    print("профиль выбранной компании. Результат сохраняется в XLSX или CSV.")
    print("Поддерживаются файлы: .csv, .txt, .xlsx")
    print()


def _ask_input_path() -> str | None:
    """Запрашивает путь к файлу у пользователя.

    Returns:
        Введённая строка или None при завершении ввода.
    """
    print("Перетащите файл в окно терминала и нажмите Enter")
    print("или введите путь к файлу вручную.")
    return _prompt("Файл: ")


def _prompt(text: str) -> str | None:
    """Безопасно читает строку из стандартного ввода.

    Args:
        text: Текст приглашения.

    Returns:
        Введённая строка без крайних пробелов или None при EOF/прерывании.
    """
    try:
        return input(text).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def _clean_path(raw: str) -> Path:
    """Очищает путь от кавычек и пробелов после перетаскивания файла.

    Args:
        raw: Сырая строка пути.

    Returns:
        Путь Path.
    """
    cleaned = raw.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {'"', "'"}:
        cleaned = cleaned[1:-1].strip()
    return Path(cleaned).expanduser()


def _print_check(table: TableData, report: ValidationResult) -> None:
    """Выводит параметры файла, замечания проверки и предпросмотр строк.

    Args:
        table: Загруженная таблица.
        report: Результат проверки.

    Returns:
        None.
    """
    print(f"Файл: {table.path}")
    encoding = table.encoding or "—"
    delimiter = _delimiter_display(table.delimiter)
    sheet = table.sheet_name or "—"
    print(
        f"Формат: {table.file_format.upper()} | Кодировка: {encoding} | "
        f"Разделитель: {delimiter} | Лист: {sheet}"
    )
    print(
        f"Колонок: {len(table.headers)} | Строк данных: {len(table.rows)}"
    )
    print()

    if not report.issues:
        print("Проверка: замечаний нет.")
    else:
        errors = len(report.errors)
        warnings = len(report.warnings)
        print(f"Проверка: ошибок — {errors}, предупреждений — {warnings}.")
        for issue in report.issues:
            location = []
            if issue.row is not None:
                location.append(f"строка {issue.row}")
            if issue.column:
                location.append(f"колонка {issue.column}")
            prefix = f" ({', '.join(location)})" if location else ""
            print(f"  [{issue.severity_label}]{prefix}: {issue.message}")
    print()

    preview = table.preview(10)
    print(f"Предпросмотр первых {len(preview)} строк из {len(table.rows)}:")
    if preview:
        preview_width = 64 if len(table.headers) <= 4 else 24
        print(_table_text(table.headers, preview, max_col_width=preview_width))
    else:
        print("(строк данных нет)")
    print()


def _delimiter_display(delimiter: str | None) -> str:
    """Возвращает читаемое обозначение разделителя.

    Args:
        delimiter: Символ-разделитель или None.

    Returns:
        Подпись разделителя.
    """
    if delimiter is None:
        return "—"
    if delimiter == "\t":
        return "\\t (Tab)"
    return delimiter


def _truncate(text: str, width: int) -> str:
    """Обрезает строку до заданной ширины с многоточием.

    Args:
        text: Исходная строка.
        width: Максимальная ширина.

    Returns:
        Обрезанная строка.
    """
    clean = re.sub(r"\s+", " ", str(text)).strip()
    if len(clean) <= width:
        return clean
    if width <= 1:
        return clean[:width]
    return clean[: width - 1] + "…"


def _table_text(
    headers: list[str],
    rows: list[list[str]],
    max_col_width: int = 28,
) -> str:
    """Форматирует таблицу в текст для терминала.

    Args:
        headers: Заголовки колонок.
        rows: Строки данных.
        max_col_width: Максимальная ширина ячейки.

    Returns:
        Многострочный текст таблицы.
    """
    if not rows:
        return "(нет данных)"
    string_rows = [
        [
            _truncate(row[index] if index < len(row) else "", max_col_width)
            for index in range(len(headers))
        ]
        for row in rows
    ]
    widths = [len(_truncate(header, max_col_width)) for header in headers]
    for row in string_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(
        _truncate(header, max_col_width).ljust(widths[index])
        for index, header in enumerate(headers)
    )
    divider = "-+-".join("-" * width for width in widths)
    lines = [header_line, divider]
    for row in string_rows:
        lines.append(
            " | ".join(cell.ljust(widths[index]) for index, cell in enumerate(row))
        )
    return "\n".join(lines)


def _ask_confirm(prompt: str) -> bool | None:
    """Запрашивает подтверждение действия.

    Args:
        prompt: Текст приглашения.

    Returns:
        True для согласия, False для отказа, None при завершении ввода.
    """
    answer = _prompt(prompt)
    if answer is None:
        return None
    if not answer:
        return True
    return answer.casefold() not in {"n", "no", "нет", "н"}


def _print_entities(entities: list[EntitySummary]) -> None:
    """Выводит список найденных организаций по ИНН.

    Args:
        entities: Список организаций.

    Returns:
        None.
    """
    print("Найдены организации по ИНН:")
    for index, entity in enumerate(entities, start=1):
        names = ", ".join(entity.company_names) or "наименование не указано"
        sources = ", ".join(entity.source_ids) or "—"
        print(f"  {index}. {entity.inn} — {names}")
        print(
            f"     записей: {entity.fact_count}; источники: {sources}"
        )
    print()


def _ask_entity(entities: list[EntitySummary]) -> str | None:
    """Запрашивает выбор целевой организации по номеру или ИНН.

    Args:
        entities: Список найденных организаций.

    Returns:
        Выбранный ИНН или None при завершении ввода.
    """
    default = "1"
    while True:
        answer = _prompt(
            f"Выберите организацию: номер 1–{len(entities)} или ИНН [{default}]: "
        )
        if answer is None:
            return None
        if not answer:
            answer = default
        if answer.isdigit():
            number = int(answer)
            if 1 <= number <= len(entities):
                return entities[number - 1].inn
        for entity in entities:
            if entity.inn.casefold() == answer.casefold():
                return entity.inn
        print("Организация не найдена. Введите номер из списка или точный ИНН.")


def _print_profile_preview(result: ProfileResult) -> None:
    """Выводит предпросмотр профиля, противоречий и замечаний.

    Args:
        result: Построенный профиль.

    Returns:
        None.
    """
    print()
    print(THIN_LINE)
    company = ", ".join(result.company_names) or "наименование не указано"
    print(f"ПРОФИЛЬ: {company} | ИНН {result.target_inn}")
    print(THIN_LINE)
    headers = ["Показатель", "Значение", "Ед. изм.", "На дату", "Источники", "Статус"]
    rows = []
    for row in result.rows:
        value = "—" if row.value is None else _format_number(row.value)
        rows.append(
            [
                row.label,
                value,
                row.unit or "—",
                row.state_date or "—",
                ", ".join(row.source_ids) or "—",
                status_label(row.status),
            ]
        )
    print(_table_text(headers, rows, max_col_width=30))
    print()

    print("Обоснование:")
    for row in result.rows:
        print(f"  * {row.label}: {row.justification}")
    print()

    print("Неразрешённые противоречия:")
    if not result.contradictions:
        print("  нет")
    else:
        for item in result.contradictions:
            unit = f" {item.fact.unit}" if item.fact.unit else ""
            print(
                f"  * {item.label} — источник {item.fact.source_id}: "
                f"{_format_number(item.fact.value)}{unit}"
            )
            print(f"    {item.comment}")
    print()

    notes = []
    for row in result.rows:
        for issue in row.issues:
            if issue.kind in {"not_comparable", "copy"}:
                notes.append(f"{row.label}: {issue.reason}")
    print("Несопоставимые данные и копии:")
    if not notes:
        print("  нет")
    else:
        for note in notes:
            print(f"  * {note}")
    print()


def _format_number(value: object) -> str:
    """Форматирует число без лишних нулей.

    Args:
        value: Числовое значение.

    Returns:
        Строковое представление.
    """
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _safe_filename(value: str) -> str:
    """Преобразует строку в безопасное имя файла.

    Args:
        value: Исходная строка.

    Returns:
        Очищенное имя.
    """
    cleaned = re.sub(r"[^\w.-]+", "_", value, flags=re.UNICODE).strip("._")
    return cleaned or "profile"


def _ask_output_format() -> str | None:
    """Запрашивает формат сохраняемого файла.

    Returns:
        «xlsx» или «csv» или None при завершении ввода.
    """
    print("Выберите формат результата:")
    print("  1 — XLSX (листы «Профиль», «Противоречия», «Аудит», «Сводка»)")
    print("  2 — CSV (таблица «Профиль»)")
    while True:
        answer = _prompt("Формат [Enter = XLSX]: ")
        if answer is None:
            return None
        key = answer.casefold().strip()
        if not key or key in {"1", "xlsx", "excel"}:
            return "xlsx"
        if key in {"2", "csv"}:
            return "csv"
        print("Укажите 1 для XLSX или 2 для CSV.")


def _ask_output_path(target_inn: str, output_format: str) -> Path | None:
    """Запрашивает путь сохранения результата.

    Args:
        target_inn: Выбранный ИНН.
        output_format: Формат файла: «xlsx» или «csv».

    Returns:
        Путь сохранения или None при завершении ввода.
    """
    extension = "csv" if output_format == "csv" else "xlsx"
    default_name = f"profile_{_safe_filename(target_inn)}.{extension}"
    default_path = Path.cwd() / "data" / default_name
    print("Куда сохранить результат?")
    print(
        "Введите путь к файлу или папке; если оставить пустым, файл будет "
        f"создан в {default_path.parent}"
    )
    answer = _prompt(f"Путь [Enter = {default_path}]: ")
    if answer is None:
        return None
    if not answer:
        return default_path
    cleaned = answer.strip().strip('"').strip("'")
    path = Path(cleaned).expanduser()
    directory_hint = answer.endswith(("/", "\\"))
    if path.is_dir() or directory_hint:
        path = path / default_name
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".csv"}:
        path = path.with_suffix(f".{extension}")
    elif suffix:
        path = path.with_name(f"{path.name}.{extension}")
    else:
        path = path.with_suffix(f".{extension}")
    return path


if __name__ == "__main__":
    raise SystemExit(main())
