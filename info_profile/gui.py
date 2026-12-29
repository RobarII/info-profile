"""Графический интерфейс PyQt6 для информационного профиля."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .io_files import export_profile, read_table
from .models import (
    EntitySummary,
    ProfileResult,
    TableData,
    TableLoadError,
    ValidationResult,
)
from .profile_builder import (
    audit_table,
    build_profile,
    contradictions_table,
    list_entities,
    profile_table,
)
from .validator import validate_table

STYLESHEET = """
QMainWindow, QWidget#root {
    background: #FFF8EE;
}
QWidget {
    color: #2B2118;
    font-family: "Segoe UI", "Arial";
    font-size: 14px;
}
QWidget#page {
    background: transparent;
}
QMessageBox, QDialog {
    background-color: #FFF8EE;
}
QMessageBox QLabel {
    color: #2B2118;
    background-color: transparent;
}
QMessageBox QPushButton {
    background-color: #FFFFFF;
    color: #5C4630;
    border: 1px solid #E6CDAE;
    border-radius: 8px;
    padding: 7px 22px;
    min-width: 88px;
    font-weight: 600;
}
QMessageBox QPushButton:hover {
    background-color: #FFF4E3;
    border-color: #F59E0B;
}
QMessageBox QPushButton:default {
    background-color: #F59E0B;
    color: #FFFFFF;
    border-color: #F59E0B;
}
QMessageBox QPushButton:default:hover {
    background-color: #D97706;
    border-color: #D97706;
}
QMessageBox QPushButton:default:pressed {
    background-color: #B45309;
    border-color: #B45309;
}
QLabel#appTitle {
    font-size: 25px;
    font-weight: 700;
    color: #2B2118;
}
QLabel#appSubtitle {
    font-size: 13px;
    color: #7A6A58;
}
QLabel#pageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #2B2118;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 700;
    color: #2B2118;
}
QLabel#muted {
    color: #7A6A58;
    font-size: 13px;
}
QLabel#hint {
    color: #7A6A58;
    font-size: 13px;
}
QLabel#step {
    padding: 6px 13px;
    border-radius: 14px;
    font-weight: 600;
    font-size: 13px;
}
QLabel#step[state="active"] {
    background: #F59E0B;
    color: #FFFFFF;
}
QLabel#step[state="done"] {
    background: #FFE8C2;
    color: #92400E;
}
QLabel#step[state="pending"] {
    background: transparent;
    color: #A08E7B;
}
QFrame#dropZone {
    background: #FFFDF9;
    border: 2px dashed #F3B45A;
    border-radius: 18px;
}
QFrame#dropZone:hover, QFrame#dropZone[drag="true"] {
    background: #FFF3E0;
    border-color: #F59E0B;
}
QLabel#dropBadge {
    background: #FFF1DC;
    color: #B45309;
    border-radius: 10px;
    padding: 5px 12px;
    font-weight: 700;
    font-size: 13px;
}
QLabel#dropTitle {
    font-size: 21px;
    font-weight: 700;
    color: #2B2118;
}
QLabel#dropSubtitle {
    font-size: 14px;
    color: #7A6A58;
}
QFrame#statCard {
    background: #FFFFFF;
    border: 1px solid #F0DFC8;
    border-radius: 12px;
}
QLabel#statTitle {
    color: #8A7762;
    font-size: 12px;
    font-weight: 600;
}
QLabel#statValue {
    color: #5B340E;
    font-size: 17px;
    font-weight: 700;
}
QLabel#issuesLabel {
    padding: 10px 14px;
    border-radius: 10px;
    font-weight: 600;
}
QLabel#issuesLabel[state="ok"] {
    background: #F0F9EE;
    color: #2F6B2F;
}
QLabel#issuesLabel[state="warning"] {
    background: #FFF4DE;
    color: #92400E;
}
QLabel#issuesLabel[state="error"] {
    background: #FDECEC;
    color: #A12A2A;
}
QPushButton {
    padding: 9px 18px;
    border-radius: 8px;
    font-weight: 600;
}
QPushButton#primary {
    background: #F59E0B;
    color: #FFFFFF;
    border: 1px solid #F59E0B;
}
QPushButton#primary:hover {
    background: #D97706;
    border-color: #D97706;
}
QPushButton#primary:pressed {
    background: #B45309;
}
QPushButton#primary:disabled {
    background: #F4D9B4;
    border-color: #F4D9B4;
    color: #FFF9F0;
}
QPushButton#secondary {
    background: #FFFFFF;
    color: #5C4630;
    border: 1px solid #E6CDAE;
}
QPushButton#secondary:hover {
    background: #FFF4E3;
    border-color: #F59E0B;
}
QPushButton#secondary:pressed {
    background: #FFE8C2;
}
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #FFFBF5;
    border: 1px solid #F0DFC8;
    border-radius: 10px;
    gridline-color: #F5EADB;
    selection-background-color: #FFE7C2;
    selection-color: #2B2118;
    outline: 0;
}
QTableWidget::item {
    padding: 5px 7px;
}
QHeaderView {
    background: #FFF3E0;
    border: none;
}
QHeaderView::section {
    background: #FFF3E0;
    color: #7C4A12;
    border: none;
    border-right: 1px solid #F5E3CC;
    border-bottom: 1px solid #F0DFC8;
    padding: 7px 8px;
    font-weight: 600;
}
QTableCornerButton::section {
    background: #FFF3E0;
    border: none;
}
QTabWidget::pane {
    border: 1px solid #F0DFC8;
    border-radius: 10px;
    top: -1px;
    background: #FFFFFF;
}
QTabBar::tab {
    background: transparent;
    color: #7A6A58;
    padding: 8px 16px;
    border-bottom: 2px solid transparent;
    font-weight: 600;
}
QTabBar::tab:selected {
    color: #B45309;
    border-bottom: 2px solid #F59E0B;
}
QTabBar::tab:hover {
    color: #B45309;
}
QScrollBar:vertical {
    background: #FFF4E4;
    width: 10px;
    margin: 2px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #E7B675;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar:horizontal {
    background: #FFF4E4;
    height: 10px;
    margin: 2px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #E7B675;
    min-width: 28px;
    border-radius: 4px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
"""


def _show_message(
    parent: QWidget,
    icon: QMessageBox.Icon,
    title: str,
    text: str,
) -> None:
    """Показывает сообщение в светлом оформлении.

    Args:
        parent: Родительское окно.
        icon: Значок сообщения.
        title: Заголовок окна.
        text: Текст сообщения.

    Returns:
        None.
    """
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.exec()


def _create_light_palette() -> QPalette:
    """Создаёт светлую палитру, не зависящую от тёмной темы Windows.

    Returns:
        Палитра для QApplication с тёмным текстом на светлом фоне.
    """
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#FFF8EE",
        QPalette.ColorRole.WindowText: "#2B2118",
        QPalette.ColorRole.Base: "#FFFFFF",
        QPalette.ColorRole.AlternateBase: "#FFFBF5",
        QPalette.ColorRole.ToolTipBase: "#2B2118",
        QPalette.ColorRole.ToolTipText: "#FFFFFF",
        QPalette.ColorRole.Text: "#2B2118",
        QPalette.ColorRole.Button: "#FFFFFF",
        QPalette.ColorRole.ButtonText: "#5C4630",
        QPalette.ColorRole.BrightText: "#FFFFFF",
        QPalette.ColorRole.Highlight: "#F59E0B",
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: "#A08E7B",
        QPalette.ColorRole.Link: "#B45309",
        QPalette.ColorRole.LinkVisited: "#92400E",
        QPalette.ColorRole.Light: "#FFFFFF",
        QPalette.ColorRole.Midlight: "#FFF3E0",
        QPalette.ColorRole.Mid: "#E6CDAE",
        QPalette.ColorRole.Dark: "#C9A77C",
        QPalette.ColorRole.Shadow: "#8A7762",
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    return palette


def _repolish(widget: QWidget) -> None:
    """Переприменяет стиль виджета после изменения динамического свойства.

    Args:
        widget: Виджет, чьё свойство изменилось.
    

    Returns:
        None.
    """
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _create_app_icon() -> QIcon:
    """Рисует минималистичную иконку приложения программно.

    Returns:
        Иконка с оранжевым скруглённым квадратом и белым документом.
    """
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#F59E0B"))
    painter.drawRoundedRect(4, 4, 56, 56, 15, 15)
    painter.setBrush(QColor("#FFFFFF"))
    painter.drawRoundedRect(19, 13, 26, 38, 4, 4)
    pen = QPen(QColor("#F59E0B"), 4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(25, 25, 39, 25)
    painter.drawLine(25, 33, 39, 33)
    painter.drawLine(25, 41, 35, 41)
    painter.end()
    return QIcon(pixmap)


def _first_local_file(mime_data: object) -> str | None:
    """Возвращает путь к первому локальному файлу из drag-and-drop.

    Args:
        mime_data: Объект MIME-данных события.

    Returns:
        Путь к файлу или None.
    """
    has_urls = getattr(mime_data, "hasUrls", lambda: False)()
    if not has_urls:
        return None
    for url in mime_data.urls():
        if url.isLocalFile():
            local = url.toLocalFile()
            if local:
                return local
    return None


def _safe_filename(value: str) -> str:
    """Преобразует строку в безопасное имя файла.

    Args:
        value: Исходная строка.

    Returns:
        Очищенное имя.
    """
    cleaned = re.sub(r"[^\w.-]+", "_", value, flags=re.UNICODE).strip("._")
    return cleaned or "profile"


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
        return "Tab"
    return delimiter


def _new_table() -> QTableWidget:
    """Создаёт настроенную таблицу для отображения данных.

    Returns:
        Пустой виджет QTableWidget.
    """
    table = QTableWidget()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(30)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setStretchLastSection(False)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    return table


def _populate_table(
    widget: QTableWidget,
    headers: list[str],
    rows: list[list[str]],
    max_widths: list[int] | None = None,
    default_max_width: int = 240,
    wrap: bool = False,
    row_numbers_from: int | None = None,
) -> None:
    """Заполняет таблицу данными и настраивает ширину колонок.

    Args:
        widget: Целевая таблица.
        headers: Заголовки колонок.
        rows: Строки данных.
        max_widths: Максимальные ширины колонок по индексам.
        default_max_width: Максимальная ширина для колонок без ограничения.
        wrap: Включать ли перенос текста в ячейках.
        row_numbers_from: Первый номер для вертикального заголовка или None.
    

    Returns:
        None.
    """
    widget.clear()
    widget.setColumnCount(len(headers))
    widget.setRowCount(len(rows))
    widget.setHorizontalHeaderLabels(headers)
    widget.setWordWrap(wrap)

    for row_index, row in enumerate(rows):
        for column_index in range(len(headers)):
            text = str(row[column_index]) if column_index < len(row) else ""
            item = QTableWidgetItem(text)
            item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            if len(text) > 45:
                item.setToolTip(text)
            widget.setItem(row_index, column_index, item)

    if row_numbers_from is not None:
        widget.verticalHeader().setVisible(True)
        widget.setVerticalHeaderLabels(
            [str(row_numbers_from + index) for index in range(len(rows))]
        )
    else:
        widget.verticalHeader().setVisible(False)

    widget.resizeColumnsToContents()
    metrics = widget.fontMetrics()
    for column_index in range(len(headers)):
        cap = default_max_width
        if max_widths is not None and column_index < len(max_widths):
            cap = max_widths[column_index]
        header_width = metrics.horizontalAdvance(str(headers[column_index])) + 28
        content_width = widget.columnWidth(column_index) + 12
        width = max(min(max(content_width, 62), cap), header_width)
        widget.setColumnWidth(column_index, width)
    if wrap:
        widget.resizeRowsToContents()


class StatCard(QFrame):
    """Небольшая карточка со значением показателя."""

    def __init__(self, title: str, value: str = "") -> None:
        """Создаёт карточку с заголовком и значением.

        Args:
            title: Подпись показателя.
            value: Начальное значение.
        """
        super().__init__()
        self.setObjectName("statCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("statTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("statValue")
        self.value_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, value: str, tooltip: str | None = None) -> None:
        """Обновляет отображаемое значение карточки.

        Args:
            value: Новый текст значения.
            tooltip: Всплывающая подсказка или None.
        

        Returns:
            None.
        """
        self.value_label.setText(value)
        self.value_label.setToolTip(tooltip or "")


class DropZone(QFrame):
    """Область загрузки файла с поддержкой перетаскивания."""

    file_dropped = pyqtSignal(str)
    browse_requested = pyqtSignal()

    def __init__(self) -> None:
        """Создаёт область загрузки с минималистичным содержимым."""
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setProperty("drag", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(280)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(12)
        layout.addStretch(1)

        badge = QLabel("CSV · TXT · XLSX")
        badge.setObjectName("dropBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        badge_row = QHBoxLayout()
        badge_row.addStretch(1)
        badge_row.addWidget(badge)
        badge_row.addStretch(1)
        layout.addLayout(badge_row)

        title = QLabel("Перетащите файл сюда")
        title.setObjectName("dropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("или нажмите, чтобы выбрать таблицу с данными об организациях")
        subtitle.setObjectName("dropSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        layout.addStretch(1)

    def _set_drag(self, active: bool) -> None:
        """Меняет подсветку области при перетаскивании.

        Args:
            active: Активна ли подсветка.
        

        Returns:
            None.
        """
        self.setProperty("drag", active)
        _repolish(self)

    def mousePressEvent(self, event: object) -> None:
        """Открывает диалог выбора файла по нажатию на область.

        Args:
            event: Событие мыши.
        

        Returns:
            None.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.browse_requested.emit()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Принимает перетаскивание локального файла.

        Args:
            event: Событие входа с перетаскиваемым объектом.
        

        Returns:
            None.
        """
        if _first_local_file(event.mimeData()) is not None:
            event.acceptProposedAction()
            self._set_drag(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: object) -> None:
        """Снимает подсветку при уходе перетаскиваемого файла.

        Args:
            event: Событие выхода.
        

        Returns:
            None.
        """
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        """Передаёт путь к брошенному файлу в главное окно.

        Args:
            event: Событие сброса файла.
        

        Returns:
            None.
        """
        self._set_drag(False)
        path = _first_local_file(event.mimeData())
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self.file_dropped.emit(path)


class MainWindow(QMainWindow):
    """Главное окно приложения информационного профиля."""

    def __init__(self) -> None:
        """Создаёт окно, страницы сценария и пустые состояния."""
        super().__init__()
        self.setWindowTitle("Информационный профиль компании")
        self.setWindowIcon(_create_app_icon())
        self.setMinimumSize(1020, 700)
        self.resize(1180, 800)
        self.setAcceptDrops(True)

        self.table_data: TableData | None = None
        self.validation: ValidationResult | None = None
        self.entities: list[EntitySummary] = []
        self.selected_inn: str | None = None
        self.result: ProfileResult | None = None

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 20, 28, 22)
        outer.setSpacing(14)

        outer.addLayout(self._build_header())
        outer.addLayout(self._build_steps())

        self.stack = QStackedWidget()
        self.upload_page = self._build_upload_page()
        self.check_page = self._build_check_page()
        self.entity_page = self._build_entity_page()
        self.result_page = self._build_result_page()
        self.stack.addWidget(self.upload_page)
        self.stack.addWidget(self.check_page)
        self.stack.addWidget(self.entity_page)
        self.stack.addWidget(self.result_page)
        outer.addWidget(self.stack, 1)

        self._set_page(0)

    def _build_header(self) -> QHBoxLayout:
        """Создаёт верхний блок с названием и подзаголовком.

        Returns:
            Горизонтальный layout заголовка.
        """
        layout = QHBoxLayout()
        layout.setSpacing(12)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        title = QLabel("Информационный профиль компании")
        title.setObjectName("appTitle")
        subtitle = QLabel(
            "Загрузка таблицы, проверка структуры, выбор ИНН и сборка профиля из нескольких источников"
        )
        subtitle.setObjectName("appSubtitle")
        subtitle.setWordWrap(True)
        text_layout.addWidget(title)
        text_layout.addWidget(subtitle)
        layout.addLayout(text_layout, 1)
        return layout

    def _build_steps(self) -> QHBoxLayout:
        """Создаёт индикатор шагов сценария.

        Returns:
            Горизонтальный layout шагов.
        """
        layout = QHBoxLayout()
        layout.setSpacing(8)
        self.step_labels: list[QLabel] = []
        for text in ("1  Файл", "2  Проверка", "3  Компания", "4  Результат"):
            label = QLabel(text)
            label.setObjectName("step")
            label.setProperty("state", "pending")
            self.step_labels.append(label)
            layout.addWidget(label)
        layout.addStretch(1)
        return layout

    def _build_upload_page(self) -> QWidget:
        """Создаёт страницу загрузки файла.

        Returns:
            Виджет страницы.
        """
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.drop_zone = DropZone()
        self.drop_zone.file_dropped.connect(self._handle_file)
        self.drop_zone.browse_requested.connect(self._choose_file)
        layout.addWidget(self.drop_zone, 1)

        choose_row = QHBoxLayout()
        choose_row.addStretch(1)
        choose_button = QPushButton("Выбрать файл")
        choose_button.setObjectName("primary")
        choose_button.setCursor(Qt.CursorShape.PointingHandCursor)
        choose_button.clicked.connect(self._choose_file)
        choose_row.addWidget(choose_button)
        choose_row.addStretch(1)
        layout.addLayout(choose_row)

        hint = QLabel(
            "Ожидаемые колонки: source_id, source_type, publication_date, company_name, inn, "
            "indicator, period, state_date, definition, value, unit, copy_of, note. "
            "Обязательны source_id, source_type, inn, indicator и value."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        return page

    def _build_check_page(self) -> QWidget:
        """Создаёт страницу проверки файла и предпросмотра.

        Returns:
            Виджет страницы.
        """
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        title = QLabel("Проверка файла")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Проверьте параметры файла, замечания и первые 10 строк. При необходимости вернитесь к выбору файла."
        )
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_file = StatCard("Файл")
        self.card_format = StatCard("Параметры файла")
        self.card_size = StatCard("Строк / колонок")
        self.card_check = StatCard("Проверка")
        for card in (self.card_file, self.card_format, self.card_size, self.card_check):
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        section_row = QHBoxLayout()
        section_title = QLabel("Предпросмотр первых 10 строк")
        section_title.setObjectName("sectionTitle")
        self.preview_counter = QLabel("")
        self.preview_counter.setObjectName("muted")
        section_row.addWidget(section_title)
        section_row.addStretch(1)
        section_row.addWidget(self.preview_counter)
        layout.addLayout(section_row)

        self.issues_label = QLabel("")
        self.issues_label.setObjectName("issuesLabel")
        self.issues_label.setWordWrap(True)
        layout.addWidget(self.issues_label)

        self.issues_table = _new_table()
        self.issues_table.setMaximumHeight(132)
        layout.addWidget(self.issues_table)

        self.preview_table = _new_table()
        layout.addWidget(self.preview_table, 1)

        buttons = QHBoxLayout()
        cancel_button = QPushButton("Отмена")
        cancel_button.setObjectName("secondary")
        cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_button.clicked.connect(self._on_cancel_check)
        self.continue_button = QPushButton("Продолжить")
        self.continue_button.setObjectName("primary")
        self.continue_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.continue_button.clicked.connect(self._on_continue_to_entities)
        buttons.addWidget(cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(self.continue_button)
        layout.addLayout(buttons)
        return page

    def _build_entity_page(self) -> QWidget:
        """Создаёт страницу выбора целевой организации по ИНН.

        Returns:
            Виджет страницы.
        """
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        title = QLabel("Выбор компании")
        title.setObjectName("pageTitle")
        self.entity_subtitle = QLabel("")
        self.entity_subtitle.setObjectName("muted")
        self.entity_subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(self.entity_subtitle)

        self.entities_table = _new_table()
        self.entities_table.itemSelectionChanged.connect(self._update_build_button)
        self.entities_table.cellDoubleClicked.connect(self._on_entity_double_clicked)
        layout.addWidget(self.entities_table, 1)

        buttons = QHBoxLayout()
        back_button = QPushButton("Назад")
        back_button.setObjectName("secondary")
        back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        back_button.clicked.connect(lambda: self._set_page(1))
        self.build_button = QPushButton("Построить профиль")
        self.build_button.setObjectName("primary")
        self.build_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.build_button.clicked.connect(self._on_build_profile)
        buttons.addWidget(back_button)
        buttons.addStretch(1)
        buttons.addWidget(self.build_button)
        layout.addLayout(buttons)
        return page

    def _build_result_page(self) -> QWidget:
        """Создаёт страницу предпросмотра и сохранения результата.

        Returns:
            Виджет страницы.
        """
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        title = QLabel("Профиль компании")
        title.setObjectName("pageTitle")
        self.result_subtitle = QLabel("")
        self.result_subtitle.setObjectName("muted")
        self.result_subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(self.result_subtitle)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_indicators = StatCard("Показателей")
        self.card_contradictions = StatCard("Противоречий")
        self.card_incomparable = StatCard("Несопоставимых")
        self.card_excluded = StatCard("Исключено записей")
        for card in (
            self.card_indicators,
            self.card_contradictions,
            self.card_incomparable,
            self.card_excluded,
        ):
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.profile_table = _new_table()
        profile_tab = QWidget()
        profile_layout = QVBoxLayout(profile_tab)
        profile_layout.setContentsMargins(10, 10, 10, 10)
        profile_layout.addWidget(self.profile_table)
        self.tabs.addTab(profile_tab, "Профиль")

        contradictions_tab = QWidget()
        contradictions_layout = QVBoxLayout(contradictions_tab)
        contradictions_layout.setContentsMargins(10, 10, 10, 10)
        self.contradictions_label = QLabel("Неразрешённых противоречий не найдено.")
        self.contradictions_label.setObjectName("issuesLabel")
        self.contradictions_label.setProperty("state", "ok")
        self.contradictions_label.setWordWrap(True)
        self.contradictions_table = _new_table()
        contradictions_layout.addWidget(self.contradictions_label)
        contradictions_layout.addWidget(self.contradictions_table, 1)
        self.tabs.addTab(contradictions_tab, "Противоречия")

        audit_tab = QWidget()
        audit_layout = QVBoxLayout(audit_tab)
        audit_layout.setContentsMargins(10, 10, 10, 10)
        self.audit_table = _new_table()
        audit_layout.addWidget(self.audit_table)
        self.tabs.addTab(audit_tab, "Аудит")
        layout.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        back_button = QPushButton("Назад")
        back_button.setObjectName("secondary")
        back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        back_button.clicked.connect(lambda: self._set_page(2))
        new_file_button = QPushButton("Новый файл")
        new_file_button.setObjectName("secondary")
        new_file_button.setCursor(Qt.CursorShape.PointingHandCursor)
        new_file_button.clicked.connect(self._reset_to_upload)
        download_button = QPushButton("Скачать результат")
        download_button.setObjectName("primary")
        download_button.setCursor(Qt.CursorShape.PointingHandCursor)
        download_button.clicked.connect(self._on_download)
        buttons.addWidget(back_button)
        buttons.addWidget(new_file_button)
        buttons.addStretch(1)
        buttons.addWidget(download_button)
        layout.addLayout(buttons)
        return page

    def _set_page(self, index: int) -> None:
        """Переключает активную страницу и индикатор шагов.

        Args:
            index: Индекс страницы в QStackedWidget.
        

        Returns:
            None.
        """
        self.stack.setCurrentIndex(index)
        for step_index, label in enumerate(self.step_labels):
            if step_index < index:
                state = "done"
            elif step_index == index:
                state = "active"
            else:
                state = "pending"
            label.setProperty("state", state)
            _repolish(label)

    def _choose_file(self) -> None:
        """Открывает диалог выбора входной таблицы.

        Returns:
            None.
        """
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите таблицу с данными",
            "",
            "Таблицы (*.csv *.txt *.xlsx);;CSV и TXT (*.csv *.txt);;Excel (*.xlsx)",
        )
        if path:
            self._handle_file(path)

    def _handle_file(self, path: str) -> None:
        """Загружает и проверяет выбранный файл, открывая страницу проверки.

        Args:
            path: Путь к выбранному файлу.
        

        Returns:
            None.
        """
        try:
            table = read_table(path)
            report = validate_table(table)
        except TableLoadError as exc:
            _show_message(
                self,
                QMessageBox.Icon.Warning,
                "Не удалось открыть файл",
                str(exc),
            )
            return
        self.table_data = table
        self.validation = report
        self.entities = []
        self.selected_inn = None
        self.result = None
        self._populate_check_page()
        self._set_page(1)

    def _populate_check_page(self) -> None:
        """Заполняет страницу проверки параметрами, замечаниями и предпросмотром.

        Returns:
            None.
        """
        if self.table_data is None or self.validation is None:
            return
        table = self.table_data
        report = self.validation
        self.card_file.set_value(table.path.name, str(table.path))
        if table.file_format == "csv":
            format_value = (
                f"CSV · «{_delimiter_display(table.delimiter)}» · "
                f"{table.encoding or '—'}"
            )
        else:
            format_value = f"XLSX · лист «{table.sheet_name or '—'}»"
        self.card_format.set_value(format_value)
        self.card_size.set_value(f"{len(table.rows)} / {len(table.headers)}")
        if not report.issues:
            self.card_check.set_value("Ошибок нет")
            self.issues_label.setText("Структура и значения корректны.")
            self.issues_label.setProperty("state", "ok")
            _repolish(self.issues_label)
            self.issues_table.setVisible(False)
        else:
            errors = len(report.errors)
            warnings = len(report.warnings)
            if errors:
                self.card_check.set_value(f"Ошибок: {errors}")
                self.issues_label.setText(
                    f"Найдено ошибок: {errors}, предупреждений: {warnings}. Исправьте ошибки, чтобы продолжить."
                )
                self.issues_label.setProperty("state", "error")
            else:
                self.card_check.set_value(f"Предупреждений: {warnings}")
                self.issues_label.setText(
                    f"Ошибок нет, предупреждений: {warnings}. Построение профиля доступно."
                )
                self.issues_label.setProperty("state", "warning")
            _repolish(self.issues_label)
            issue_rows = [
                [
                    issue.severity_label,
                    str(issue.row) if issue.row is not None else "—",
                    issue.column or "—",
                    issue.message,
                ]
                for issue in report.issues
            ]
            _populate_table(
                self.issues_table,
                ["Уровень", "Строка", "Колонка", "Сообщение"],
                issue_rows,
                max_widths=[120, 70, 170, 720],
                wrap=True,
            )
            self.issues_table.setVisible(True)

        preview_rows = table.preview(10)
        self.preview_counter.setText(
            f"Показано {len(preview_rows)} из {len(table.rows)}"
        )
        compact_preview = len(table.headers) <= 4
        _populate_table(
            self.preview_table,
            table.headers,
            preview_rows,
            default_max_width=560 if compact_preview else 210,
            wrap=compact_preview,
            row_numbers_from=2,
        )
        self.continue_button.setEnabled(not report.has_errors and bool(report.facts))

    def _on_cancel_check(self) -> None:
        """Отменяет работу с текущим файлом и возвращает выбор файла.

        Returns:
            None.
        """
        self.table_data = None
        self.validation = None
        self.entities = []
        self.selected_inn = None
        self.result = None
        self._set_page(0)

    def _on_continue_to_entities(self) -> None:
        """Переходит к выбору организации по ИНН.

        Returns:
            None.
        """
        if self.validation is None or self.validation.has_errors:
            return
        entities = list_entities(self.validation.facts)
        if not entities:
            _show_message(
                self,
                QMessageBox.Icon.Warning,
                "Организации не найдены",
                "В таблице не найдено ни одной организации по ИНН.",
            )
            return
        self.entities = entities
        rows = [
            [
                entity.inn,
                ", ".join(entity.company_names) or "—",
                str(entity.fact_count),
                ", ".join(entity.source_ids) or "—",
            ]
            for entity in entities
        ]
        _populate_table(
            self.entities_table,
            ["ИНН", "Наименование", "Записей", "Источники"],
            rows,
            max_widths=[170, 420, 110, 360],
        )
        self.entity_subtitle.setText(
            f"Найдено организаций по ИНН: {len(entities)}. "
            "Выберите целевую компанию — профиль будет построен только по её ИНН; "
            "записи с другими ИНН попадут в аудит как исключённые."
        )
        if entities:
            self.entities_table.selectRow(0)
        self._update_build_button()
        self._set_page(2)

    def _update_build_button(self) -> None:
        """Включает кнопку построения, если организация выбрана.

        Returns:
            None.
        """
        self.build_button.setEnabled(self.entities_table.currentRow() >= 0)

    def _on_entity_double_clicked(self, row: int, column: int) -> None:
        """Строит профиль по двойному щелчку на строке организации.

        Args:
            row: Индекс выбранной строки.
            column: Индекс колонки.
        

        Returns:
            None.
        """
        if 0 <= row < len(self.entities):
            self._on_build_profile()

    def _on_build_profile(self) -> None:
        """Строит профиль выбранной организации и открывает результат.

        Returns:
            None.
        """
        if self.validation is None or self.table_data is None:
            return
        row_index = self.entities_table.currentRow()
        if row_index < 0 or row_index >= len(self.entities):
            return
        target = self.entities[row_index]
        self.selected_inn = target.inn
        self.result = build_profile(
            self.validation.facts,
            target.inn,
            duplicates_removed=self.validation.duplicates_removed,
            source_row_count=len(self.table_data.rows),
        )
        self._populate_result_page()
        self._set_page(3)

    def _populate_result_page(self) -> None:
        """Заполняет страницу результата таблицами профиля, противоречий и аудита.

        Returns:
            None.
        """
        if self.result is None:
            return
        result = self.result
        names = ", ".join(result.company_names) or "наименование не указано"
        self.result_subtitle.setText(f"ИНН {result.target_inn} · {names}")
        self.card_indicators.set_value(str(len(result.rows)))
        self.card_contradictions.set_value(str(len(result.contradictions)))
        self.card_incomparable.set_value(str(result.not_comparable_count))
        self.card_excluded.set_value(str(result.excluded_count))

        headers, rows = profile_table(result)
        _populate_table(
            self.profile_table,
            headers,
            rows,
            max_widths=[160, 58, 68, 74, 102, 94, 128, 350],
            wrap=True,
        )

        c_headers, c_rows = contradictions_table(result)
        if c_rows:
            self.contradictions_label.setVisible(False)
            self.contradictions_table.setVisible(True)
            _populate_table(
                self.contradictions_table,
                c_headers,
                c_rows,
                max_widths=[170, 58, 110, 120, 72, 70, 430],
                wrap=True,
            )
        else:
            self.contradictions_label.setText("Неразрешённых противоречий не найдено.")
            self.contradictions_label.setVisible(True)
            self.contradictions_table.setVisible(False)
        self.tabs.setTabText(1, f"Противоречия ({len(c_rows)})")

        a_headers, a_rows = audit_table(result)
        _populate_table(
            self.audit_table,
            a_headers,
            a_rows,
            max_widths=[
                96,
                148,
                66,
                156,
                150,
                58,
                72,
                74,
                118,
                330,
                108,
                104,
                170,
                88,
                220,
            ],
            wrap=False,
        )
        self.tabs.setTabText(2, f"Аудит ({len(a_rows)})")
        self.tabs.setCurrentIndex(0)

    def _reset_to_upload(self) -> None:
        """Сбрасывает текущий сценарий и возвращает страницу загрузки.

        Returns:
            None.
        """
        self.table_data = None
        self.validation = None
        self.entities = []
        self.selected_inn = None
        self.result = None
        self.preview_table.clear()
        self.preview_table.setRowCount(0)
        self.preview_table.setColumnCount(0)
        self.entities_table.clear()
        self.entities_table.setRowCount(0)
        self.entities_table.setColumnCount(0)
        self._set_page(0)

    def _on_download(self) -> None:
        """Открывает диалог сохранения и экспортирует результат в XLSX или CSV.

        Returns:
            None.
        """
        if self.result is None or self.table_data is None:
            return
        default_name = f"profile_{_safe_filename(self.result.target_inn)}.xlsx"
        default_path = self.table_data.path.with_name(default_name)
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Сохранить результат",
            str(default_path),
            "Excel (*.xlsx);;CSV (*.csv)",
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() not in {".xlsx", ".csv"}:
            target = target.with_suffix(".csv" if "CSV" in selected_filter else ".xlsx")
        try:
            saved = export_profile(self.result, target)
        except OSError as exc:
            _show_message(
                self,
                QMessageBox.Icon.Critical,
                "Ошибка сохранения",
                str(exc),
            )
            return
        message = f"Результат сохранён:\n{saved}"
        if saved.suffix.lower() == ".xlsx":
            message += "\n\nЛисты: Профиль, Противоречия, Аудит, Сводка."
        _show_message(
            self,
            QMessageBox.Icon.Information,
            "Файл сохранён",
            message,
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Принимает файл, брошенный в любое место окна.

        Args:
            event: Событие входа с перетаскиваемым объектом.
        

        Returns:
            None.
        """
        if _first_local_file(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        """Загружает файл, брошенный в окно приложения.

        Args:
            event: Событие сброса файла.
        

        Returns:
            None.
        """
        path = _first_local_file(event.mimeData())
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self._handle_file(path)


def main() -> int:
    """Запускает графическое приложение.

    Returns:
        Код завершения процесса.
    """
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(_create_light_palette())
    app.setWindowIcon(_create_app_icon())
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
