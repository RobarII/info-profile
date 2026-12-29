"""Смоук-тесты графического интерфейса без показа окна."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication

from info_profile.gui import MainWindow
from info_profile.schema import SCHEMA_COLUMNS
from tests.helpers import fact_row, write_csv


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    """Создаёт единственный экземпляр QApplication для тестов.

    Returns:
        Экземпляр приложения Qt.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest"])
    return app


def test_gui_full_cycle_offscreen(
    tmp_path: Path,
    qapp: QApplication,
    dataset_csv: Path,
) -> None:
    """Проверяет полный сценарий GUI на эталонном датасете."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    window = MainWindow()
    window._handle_file(str(input_path))
    assert window.stack.currentIndex() == 1
    assert window.preview_table.rowCount() == 6
    assert window.preview_table.columnCount() == 3
    assert window.preview_table.horizontalHeaderItem(0).text() == "Источник"
    assert window.preview_table.horizontalHeaderItem(2).text() == "Сведения"
    assert window.continue_button.isEnabled()
    assert window.card_check.value_label.text() == "Ошибок нет"
    assert window.issues_label.property("state") == "ok"
    assert window.issues_table.isHidden()

    window._on_continue_to_entities()
    assert window.stack.currentIndex() == 2
    assert window.entities_table.rowCount() == 2
    assert window.entities_table.currentRow() == 0
    assert window.build_button.isEnabled()

    window._on_build_profile()
    assert window.stack.currentIndex() == 3
    assert window.result is not None
    assert window.result.target_inn == "У-001"
    assert window.profile_table.rowCount() == 7
    assert window.contradictions_table.rowCount() == 1
    assert window.audit_table.rowCount() == 13
    assert window.card_indicators.value_label.text() == "7"
    assert window.card_contradictions.value_label.text() == "1"
    assert window.card_incomparable.value_label.text() == "3"
    assert window.card_excluded.value_label.text() == "1"
    assert window.tabs.tabText(1) == "Противоречия (1)"
    window.close()


def test_gui_cancel_preview_returns_to_upload(
    tmp_path: Path,
    qapp: QApplication,
    dataset_csv: Path,
) -> None:
    """Проверяет отмену после предпросмотра."""
    source = tmp_path / "source.csv"
    shutil.copyfile(dataset_csv, source)
    window = MainWindow()
    window._handle_file(str(source))
    assert window.stack.currentIndex() == 1
    window._on_cancel_check()
    assert window.stack.currentIndex() == 0
    assert window.table_data is None
    assert window.validation is None
    window.close()


def test_gui_invalid_file_disables_continue(
    tmp_path: Path,
    qapp: QApplication,
) -> None:
    """Проверяет отображение ошибок и блокировку продолжения."""
    headers = [column for column in SCHEMA_COLUMNS if column != "inn"]
    row = [
        fact_row()[index]
        for index, column in enumerate(SCHEMA_COLUMNS)
        if column != "inn"
    ]
    path = write_csv(tmp_path / "invalid.csv", [row], headers=headers)
    window = MainWindow()
    window._handle_file(str(path))
    assert window.stack.currentIndex() == 1
    assert not window.continue_button.isEnabled()
    assert window.issues_label.property("state") == "error"
    assert not window.issues_table.isHidden()
    assert window.issues_table.rowCount() >= 1
    window.close()


def test_gui_selects_namesake_and_resets(
    tmp_path: Path,
    qapp: QApplication,
    dataset_csv: Path,
) -> None:
    """Проверяет выбор тёзки, пересчёт профиля и сброс сценария."""
    input_path = tmp_path / "sources.csv"
    shutil.copyfile(dataset_csv, input_path)
    window = MainWindow()
    window._handle_file(str(input_path))
    window._on_continue_to_entities()
    window.entities_table.selectRow(1)
    window._on_build_profile()
    assert window.result is not None
    assert window.result.target_inn == "У-002"
    assert window.profile_table.rowCount() == 1
    assert window.contradictions_table.rowCount() == 0
    assert window.card_excluded.value_label.text() == "12"
    assert window.tabs.tabText(1) == "Противоречия (0)"
    window._reset_to_upload()
    assert window.stack.currentIndex() == 0
    assert window.result is None
    window.close()
