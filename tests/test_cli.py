"""Сквозные тесты консольного интерфейса."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

from info_profile.schema import SCHEMA_COLUMNS
from tests.helpers import fact_row, write_csv

ROOT = Path(__file__).resolve().parents[1]


def run_cli(
    args: list[str],
    stdin_text: str,
    cwd: Path = ROOT,
) -> subprocess.CompletedProcess[str]:
    """Запускает CLI в отдельном процессе с заданным вводом.

    Args:
        args: Аргументы командной строки.
        stdin_text: Текст, подаваемый в стандартный ввод.
        cwd: Рабочая директория процесса.

    Returns:
        Результат выполнения процесса.
    """
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "info_profile.cli", *args],
        input=stdin_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        cwd=str(cwd),
        env=env,
        timeout=90,
    )


def test_cli_help_returns_usage() -> None:
    """Проверяет вывод справки по ключу --help."""
    completed = run_cli(["--help"], "")
    assert completed.returncode == 0
    assert "Использование" in completed.stdout


def test_cli_full_cycle_with_file_argument(tmp_path: Path, dataset_csv: Path) -> None:
    """Проверяет полный цикл CLI: файл, предпросмотр, ИНН, XLSX."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    completed = run_cli([str(input_path)], "\n1\n\n\n", cwd=tmp_path)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Предпросмотр первых 6 строк из 6" in completed.stdout
    assert "Найдены организации по ИНН" in completed.stdout
    assert "Выручка (2025)" in completed.stdout
    assert "135" in completed.stdout
    assert "Неразрешённые противоречия" in completed.stdout
    assert "Выберите формат результата" in completed.stdout
    assert "Готово. Результат сохранён" in completed.stdout

    output_path = tmp_path / "data" / "profile_У-001.xlsx"
    assert output_path.exists()
    workbook = load_workbook(output_path, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Сводка", "Профиль", "Противоречия", "Аудит"]
    profile_rows = list(workbook["Профиль"].iter_rows(values_only=True))
    assert any(
        row[0] == "Выручка (2025)" and str(row[2]) == "135"
        for row in profile_rows[1:]
    )
    workbook.close()


def test_cli_drag_and_drop_path_in_quotes_can_be_cancelled(tmp_path: Path) -> None:
    """Проверяет путь в кавычках из drag-and-drop и отмену после проверки."""
    source = tmp_path / "source.csv"
    shutil.copyfile(ROOT / "data" / "sources.csv", source)
    completed = run_cli([], f'"{source}"\nn\n')
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Предпросмотр первых 6 строк" in completed.stdout
    assert "отменена" in completed.stdout
    assert not (tmp_path / "profile_У-001.xlsx").exists()


def test_cli_bad_file_returns_error(tmp_path: Path) -> None:
    """Проверяет сообщение об ошибке для отсутствующего файла."""
    completed = run_cli([str(tmp_path / "missing.csv")], "")
    assert completed.returncode == 1
    assert "Ошибка загрузки" in completed.stdout


def test_cli_invalid_rows_block_profile(tmp_path: Path) -> None:
    """Проверяет блокировку сценария при ошибках в данных."""
    headers = [column for column in SCHEMA_COLUMNS if column != "inn"]
    row = [
        fact_row()[index]
        for index, column in enumerate(SCHEMA_COLUMNS)
        if column != "inn"
    ]
    path = write_csv(tmp_path / "invalid.csv", [row], headers=headers)
    completed = run_cli([str(path)], "")
    assert completed.returncode == 1
    assert "Ошибка" in completed.stdout
    assert "Исправьте ошибки" in completed.stdout


def test_cli_saves_csv_to_requested_path(tmp_path: Path, dataset_csv: Path) -> None:
    """Проверяет сохранение результата в CSV по указанному пути."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    output_path = tmp_path / "result.csv"
    completed = run_cli(
        [str(input_path)],
        f"\n1\n2\n{output_path}\n",
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert output_path.exists()
    text = output_path.read_text(encoding="utf-8-sig")
    assert "Показатель;Период;Значение" in text
    assert "Выручка (2025);2025;135" in text


def test_cli_csv_by_default_creates_data_in_cwd(
    tmp_path: Path,
    dataset_csv: Path,
) -> None:
    """Проверяет CSV по умолчанию и создание папки data в рабочей директории."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    completed = run_cli(
        [str(input_path)],
        "\n1\n9\ncsv\n\n",
        cwd=tmp_path,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Укажите 1 для XLSX или 2 для CSV" in completed.stdout
    output_path = tmp_path / "data" / "profile_У-001.csv"
    assert output_path.exists()
    text = output_path.read_text(encoding="utf-8-sig")
    assert "Показатель;Период;Значение" in text
    assert "Выручка (2025);2025;135" in text


def test_cli_saves_to_explicit_directory(
    tmp_path: Path,
    dataset_csv: Path,
) -> None:
    """Проверяет сохранение в указанную пользователем папку."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    reports = tmp_path / "reports"
    reports.mkdir()
    completed = run_cli(
        [str(input_path)],
        f"\n1\n2\n{reports}\n",
        cwd=tmp_path,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert (reports / "profile_У-001.csv").exists()


def test_cli_xlsx_input_and_selection_by_inn(tmp_path: Path, project_root: Path) -> None:
    """Проверяет чтение XLSX и выбор организации по строке ИНН."""
    input_path = tmp_path / "sources.xlsx"
    shutil.copyfile(project_root / "data" / "sources.xlsx", input_path)
    completed = run_cli([str(input_path)], "\nУ-002\n\n\n", cwd=tmp_path)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Формат: XLSX" in completed.stdout
    assert "200" in completed.stdout
    assert (tmp_path / "data" / "profile_У-002.xlsx").exists()
