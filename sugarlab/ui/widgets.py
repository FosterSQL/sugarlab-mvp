"""Reusable high-contrast PySide6 widgets and theme for SugarLab MVP."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from sugarlab.models import ConnectionState, Reading

VIS_THRESHOLD_NM = 700.0
DEFAULT_RAW_LOG_MAX_LINES = 500

APP_STYLESHEET = """
QMainWindow, QWidget#rootContainer {
    background-color: #F1F5F9;
    color: #0F172A;
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
    font-size: 13px;
}

QFrame#topBar, QFrame#sectionCard, QFrame#livePanel, QFrame#folderBar, QFrame#logContainer {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
}

QFrame#metricCard {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
}

QFrame#metricCardPrimary {
    background-color: #F0F9FF;
    border: 2px solid #0284C7;
    border-radius: 12px;
}

QLabel#sectionTitle {
    color: #0F172A;
    font-size: 14px;
    font-weight: 700;
}

QLabel#subtleLabel {
    color: #475569;
    font-size: 12px;
}

QLabel#mutedLabel {
    color: #64748B;
    font-size: 12px;
}

QLabel#cardTitle {
    color: #475569;
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.4px;
}

QLabel#cardTitlePrimary {
    color: #0369A1;
    font-size: 13px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}

QLabel#cardValue {
    color: #0F172A;
    font-size: 26px;
    font-weight: 700;
}

QLabel#cardValuePrimary {
    color: #0C4A6E;
    font-size: 46px;
    font-weight: 800;
}

QLabel#cardUnit {
    color: #64748B;
    font-size: 13px;
    font-weight: 600;
}

QLabel#cardUnitPrimary {
    color: #0369A1;
    font-size: 18px;
    font-weight: 700;
}

QLabel#defaultBadge {
    background-color: #FEF3C7;
    color: #92400E;
    border: 1px solid #F59E0B;
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#simBadge {
    background-color: #FFEDD5;
    color: #9A3412;
    border: 1px solid #EA580C;
    border-radius: 6px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.4px;
}

QLabel#countBadge {
    background-color: #E2E8F0;
    color: #1E293B;
    border-radius: 10px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#noReadingBadge {
    background-color: #FEF9C3;
    color: #854D0E;
    border: 1px solid #EAB308;
    border-radius: 6px;
    padding: 2px 9px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#liveActiveBadge {
    background-color: #DCFCE7;
    color: #166534;
    border: 1px solid #22C55E;
    border-radius: 6px;
    padding: 2px 9px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#visTag {
    background-color: #E0F2FE;
    color: #0369A1;
    border: 1px solid #38BDF8;
    border-radius: 5px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 800;
}

QLabel#nirTag {
    background-color: #F3E8FF;
    color: #6B21A8;
    border: 1px solid #C084FC;
    border-radius: 5px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 800;
}

QLineEdit, QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 7px 10px;
    font-size: 13px;
    selection-background-color: #0284C7;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus {
    border: 2px solid #0284C7;
    padding: 6px 9px;
}

QLineEdit[readOnly="true"] {
    background-color: #F8FAFC;
    color: #334155;
}

QComboBox:disabled {
    background-color: #F1F5F9;
    color: #475569;
    border-color: #CBD5E1;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #CBD5E1;
    background-color: #F8FAFC;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    selection-background-color: #0284C7;
    selection-color: #FFFFFF;
    border: 1px solid #94A3B8;
    padding: 2px;
    outline: 0;
}

QCheckBox {
    color: #0F172A;
    font-size: 13px;
    font-weight: 600;
    spacing: 6px;
}

QCheckBox:disabled {
    color: #64748B;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1.5px solid #64748B;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QCheckBox::indicator:hover {
    border-color: #0284C7;
}

QCheckBox::indicator:checked {
    background-color: #0369A1;
    border-color: #075985;
}

QCheckBox::indicator:disabled {
    background-color: #E2E8F0;
    border-color: #CBD5E1;
}

QMessageBox {
    background-color: #FFFFFF;
    color: #0F172A;
}

QMessageBox QLabel {
    background-color: transparent;
    color: #0F172A;
}

QPushButton {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #94A3B8;
    border-radius: 7px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #64748B;
}

QPushButton:pressed {
    background-color: #E2E8F0;
}

QPushButton:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
    border-color: #CBD5E1;
}

QPushButton#primaryButton {
    background-color: #0369A1;
    color: #FFFFFF;
    border: 1px solid #075985;
    font-weight: 700;
    padding: 9px 18px;
}

QPushButton#primaryButton:hover {
    background-color: #075985;
}

QPushButton#primaryButton:pressed {
    background-color: #0C4A6E;
}

QPushButton#primaryButton:disabled {
    background-color: #94A3B8;
    color: #F8FAFC;
    border-color: #94A3B8;
}

QPushButton#connectButton {
    background-color: #15803D;
    color: #FFFFFF;
    border: 1px solid #166534;
    font-weight: 700;
}

QPushButton#connectButton:hover {
    background-color: #166534;
}

QPushButton#disconnectButton {
    background-color: #475569;
    color: #FFFFFF;
    border: 1px solid #334155;
    font-weight: 700;
}

QPushButton#disconnectButton:hover {
    background-color: #334155;
}

QPushButton#wavelengthButton {
    background-color: #F0F9FF;
    color: #0369A1;
    border: 1px solid #38BDF8;
    font-weight: 700;
}

QPushButton#wavelengthButton:hover {
    background-color: #E0F2FE;
}

QPushButton#dangerButton {
    background-color: #FEF2F2;
    color: #B91C1C;
    border: 1px solid #DC2626;
    font-weight: 700;
}

QPushButton#dangerButton:hover {
    background-color: #FEE2E2;
}

QPushButton#dangerButton:pressed {
    background-color: #FECACA;
}

QToolButton#logToggleButton {
    background: transparent;
    color: #334155;
    border: none;
    font-size: 13px;
    font-weight: 700;
    padding: 4px 6px;
}

QToolButton#logToggleButton:hover {
    color: #0F172A;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    color: #0F172A;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    selection-background-color: #E0F2FE;
    selection-color: #0F172A;
    font-size: 12px;
}

QTableWidget::item {
    padding: 4px 8px;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #334155;
    font-weight: 700;
    font-size: 12px;
    border: none;
    border-right: 1px solid #CBD5E1;
    border-bottom: 2px solid #CBD5E1;
    padding: 6px 8px;
}

QPlainTextEdit#rawLogView {
    background-color: #0F172A;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
    font-size: 12px;
    padding: 6px;
}

QStatusBar {
    background-color: #E2E8F0;
    color: #1E293B;
    border-top: 1px solid #CBD5E1;
    font-size: 12px;
}
"""


def normalize_zero(value: float, decimals: int = 2) -> float:
    """Normalize negative zero (including values rounding to -0.0) to 0.0."""
    rounded = round(float(value), decimals)
    return 0.0 if rounded == 0.0 else float(value)


def format_reading_value(value: float, decimals: int) -> str:
    """Format a numeric measurement value avoiding a negative sign on zero."""
    normalized = normalize_zero(value, decimals)
    text = f"{normalized:.{decimals}f}"
    # Guard against edge formatting cases like "-0.00"
    if float(text) == 0.0:
        return f"{0.0:.{decimals}f}"
    return text


def is_nir_wavelength(wavelength_nm: float) -> bool:
    """Return True if wavelength corresponds to NIR (e.g. 882.60 nm)."""
    return wavelength_nm >= VIS_THRESHOLD_NM


class _StatusDot(QWidget):
    """Painted circular LED indicator for crisp rendering across DPI scales."""

    def __init__(self, diameter: int = 12, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._color = QColor("#64748B")
        self._diameter = diameter
        self.setFixedSize(diameter + 4, diameter + 4)

    def set_color(self, hex_color: str) -> None:
        self._color = QColor(hex_color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self._color.darker(125), 1.2)
        painter.setPen(pen)
        painter.setBrush(self._color)
        painter.drawEllipse(2, 2, self._diameter, self._diameter)


class ConnectionStatusIndicator(QWidget):
    """Visual dot + descriptive Spanish label reflecting ConnectionState."""

    _STATE_MAP: dict[ConnectionState, tuple[str, str]] = {
        ConnectionState.CONNECTED: ("#16A34A", "Conectado"),
        ConnectionState.CONNECTING: ("#D97706", "Conectando…"),
        ConnectionState.ERROR: ("#DC2626", "Error"),
        ConnectionState.DISCONNECTED: ("#64748B", "Desconectado"),
    }

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMaximumWidth(340)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        self.dot = _StatusDot(12, self)
        self.status_label = QLabel("Desconectado", self)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.status_label.setStyleSheet("font-weight: 700; color: #334155;")

        layout.addWidget(self.dot)
        layout.addWidget(self.status_label)

        self.set_state(ConnectionState.DISCONNECTED)

    def set_state(self, state: ConnectionState, message: str = "") -> None:
        color, default_text = self._STATE_MAP.get(state, ("#64748B", "Desconectado"))
        self.dot.set_color(color)
        clean_msg = message.strip()
        base_prefix = default_text.rstrip("….").lower()
        if not clean_msg:
            text = default_text
        elif clean_msg.lower().startswith(base_prefix):
            text = clean_msg
        else:
            text = f"{default_text} — {clean_msg}"
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"font-weight: 700; color: {color};")
        self.status_label.setToolTip(text)


class SimulationBadge(QLabel):
    """High-visibility badge shown while running with --simulate."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__("MODO SIMULACIÓN", parent)
        self.setObjectName("simBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setToolTip(
            "La aplicación está conectada a un polarímetro simulado; "
            "no se envía tráfico a ningún puerto serial físico."
        )


class MetricCard(QFrame):
    """Read-only KPI card displaying a single live polarimeter value."""

    def __init__(
        self,
        title: str,
        unit: str = "",
        *,
        primary: bool = False,
        default_badge_text: str = "*",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._primary = primary
        self._base_object_name = "metricCardPrimary" if primary else "metricCard"
        self.setObjectName(self._base_object_name)
        self.setMinimumHeight(124 if primary else 74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        root = QVBoxLayout(self)
        root.setContentsMargins(16 if primary else 12, 12 if primary else 10, 16 if primary else 12, 12 if primary else 10)
        root.setSpacing(6 if primary else 4)

        # Header row: title + optional tag / default badge
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("cardTitlePrimary" if primary else "cardTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)

        self.tag_label = QLabel("", self)
        self.tag_label.setVisible(False)
        header.addWidget(self.tag_label)

        self.default_badge = QLabel(default_badge_text, self)
        self.default_badge.setObjectName("defaultBadge")
        self.default_badge.setToolTip("El equipo reportó este parámetro como valor por defecto (*).")
        self.default_badge.setVisible(False)
        header.addWidget(self.default_badge)

        root.addLayout(header)

        # Value row: numeric readout + unit
        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(6)

        self.value_label = QLabel("—", self)
        self.value_label.setObjectName("cardValuePrimary" if primary else "cardValue")
        self.value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value_row.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignBaseline)

        self.unit_label = QLabel(unit, self)
        self.unit_label.setObjectName("cardUnitPrimary" if primary else "cardUnit")
        self.unit_label.setVisible(bool(unit))
        value_row.addWidget(self.unit_label, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)

        root.addLayout(value_row)
        if primary:
            root.addStretch(1)

    def set_value(
        self,
        text: str,
        *,
        is_default: bool = False,
        tag_text: Optional[str] = None,
        tag_object_name: Optional[str] = None,
        card_style: Optional[str] = None,
        value_color: Optional[str] = None,
    ) -> None:
        self.value_label.setText(text)
        self.default_badge.setVisible(is_default)

        if tag_text:
            self.tag_label.setText(tag_text)
            if tag_object_name:
                self.tag_label.setObjectName(tag_object_name)
                self.tag_label.style().unpolish(self.tag_label)
                self.tag_label.style().polish(self.tag_label)
            self.tag_label.setVisible(True)
        else:
            self.tag_label.setVisible(False)

        if card_style is not None:
            self.setStyleSheet(card_style)
        else:
            self.setStyleSheet("")

        if value_color is not None:
            self.value_label.setStyleSheet(f"color: {value_color};")
        else:
            self.value_label.setStyleSheet("")

    def clear(self) -> None:
        self.set_value("—", is_default=False, tag_text=None)

    def value_text(self) -> str:
        return self.value_label.text()

    def is_default_visible(self) -> bool:
        return self.default_badge.isVisibleTo(self)


class LiveReadingPanel(QFrame):
    """Dashboard panel displaying all six live fields of the latest Reading."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("livePanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(10)

        # Header strip
        header = QHBoxLayout()
        header.setSpacing(10)

        title = QLabel("Lectura en vivo", self)
        title.setObjectName("sectionTitle")
        header.addWidget(title)

        self.no_reading_label = QLabel("Sin lectura reciente — conecte el equipo o solicite lectura", self)
        self.no_reading_label.setObjectName("noReadingBadge")
        header.addWidget(self.no_reading_label)

        self.live_badge = QLabel("Lectura recibida", self)
        self.live_badge.setObjectName("liveActiveBadge")
        self.live_badge.setVisible(False)
        header.addWidget(self.live_badge)

        header.addStretch(1)

        self.timestamp_label = QLabel("Fecha/hora equipo: —", self)
        self.timestamp_label.setObjectName("subtleLabel")
        header.addWidget(self.timestamp_label)

        root.addLayout(header)

        # Cards grid: hero °Z on left spanning 2 rows, 5 secondary cards on right
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        self.sugar_card = MetricCard("Sugar (°Z)", "°Z", primary=True, parent=self)
        self.angle_card = MetricCard("Ángulo óptico", "°", parent=self)
        self.temp_card = MetricCard(
            "Temperatura",
            "°C",
            default_badge_text="* Valor por defecto",
            parent=self,
        )
        self.tube_card = MetricCard(
            "Tubo",
            "mm",
            default_badge_text="*",
            parent=self,
        )
        self.wavelength_card = MetricCard("Longitud de onda", "nm", parent=self)
        self.absorbance_card = MetricCard("Absorbancia", "Abs.", parent=self)

        grid.addWidget(self.sugar_card, 0, 0, 2, 1)
        grid.addWidget(self.angle_card, 0, 1)
        grid.addWidget(self.temp_card, 0, 2)
        grid.addWidget(self.tube_card, 0, 3)
        grid.addWidget(self.wavelength_card, 1, 1, 1, 2)
        grid.addWidget(self.absorbance_card, 1, 3)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)

        root.addLayout(grid)

    def update_reading(self, reading: Reading) -> None:
        self.no_reading_label.setVisible(False)
        self.live_badge.setVisible(True)
        ts = reading.device_timestamp or "—"
        self.timestamp_label.setText(f"Fecha/hora equipo: {ts}")

        self.sugar_card.set_value(format_reading_value(reading.sugar_z, 2))
        self.angle_card.set_value(format_reading_value(reading.angle_deg, 3))
        self.temp_card.set_value(
            format_reading_value(reading.temp_c, 2),
            is_default=reading.temp_is_default,
        )

        if reading.tube_mm is None:
            tube_text = "—"
        else:
            tube_text = format_reading_value(reading.tube_mm, 1)
        self.tube_card.set_value(tube_text, is_default=reading.tube_is_default)

        self.update_wavelength(reading.wavelength_nm)
        self.absorbance_card.set_value(format_reading_value(reading.absorbance, 1))

    def update_wavelength(self, wavelength_nm: float) -> None:
        formatted = format_reading_value(wavelength_nm, 2)
        if is_nir_wavelength(wavelength_nm):
            self.wavelength_card.set_value(
                formatted,
                tag_text="NIR",
                tag_object_name="nirTag",
                card_style=(
                    "QFrame#metricCard { background-color: #FAF5FF; "
                    "border: 1.5px solid #A855F7; border-radius: 10px; }"
                ),
                value_color="#6B21A8",
            )
        else:
            self.wavelength_card.set_value(
                formatted,
                tag_text="VIS",
                tag_object_name="visTag",
                card_style=(
                    "QFrame#metricCard { background-color: #F0F9FF; "
                    "border: 1.5px solid #0EA5E9; border-radius: 10px; }"
                ),
                value_color="#0369A1",
            )

    def set_no_reading_message(self, text: str) -> None:
        self.no_reading_label.setText(text)

    def clear(self) -> None:
        self.no_reading_label.setVisible(True)
        self.live_badge.setVisible(False)
        self.timestamp_label.setText("Fecha/hora equipo: —")
        for card in (
            self.sugar_card,
            self.angle_card,
            self.temp_card,
            self.tube_card,
            self.wavelength_card,
            self.absorbance_card,
        ):
            card.clear()


class RawLogPanel(QFrame):
    """Collapsible read-only diagnostic panel retaining the last N raw serial lines."""

    def __init__(
        self,
        max_lines: int = DEFAULT_RAW_LOG_MAX_LINES,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("logContainer")
        self._max_lines = max_lines
        self._line_count = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 6)
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.toggle_button = QToolButton(self)
        self.toggle_button.setObjectName("logToggleButton")
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(False)
        self.toggle_button.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle_button.setText("Log crudo serial (0 líneas)")
        self.toggle_button.toggled.connect(self._on_toggled)
        header.addWidget(self.toggle_button)

        header.addStretch(1)

        self.hint_label = QLabel(f"Últimas {max_lines} líneas", self)
        self.hint_label.setObjectName("mutedLabel")
        self.hint_label.setVisible(False)
        header.addWidget(self.hint_label)

        self.clear_button = QPushButton("Limpiar log", self)
        self.clear_button.setVisible(False)
        self.clear_button.clicked.connect(self.clear)
        header.addWidget(self.clear_button)

        root.addLayout(header)

        self.log_view = QPlainTextEdit(self)
        self.log_view.setObjectName("rawLogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(max_lines)
        self.log_view.setMinimumHeight(85)
        self.log_view.setMaximumHeight(135)
        self.log_view.setPlaceholderText("Sin tramas recibidas todavía…")
        self.log_view.setVisible(False)
        root.addWidget(self.log_view)

    def _on_toggled(self, checked: bool) -> None:
        self.toggle_button.setArrowType(
            Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
        )
        self.log_view.setVisible(checked)
        self.clear_button.setVisible(checked)
        self.hint_label.setVisible(checked)

    def set_expanded(self, expanded: bool) -> None:
        self.toggle_button.setChecked(expanded)

    def is_expanded(self) -> bool:
        return self.toggle_button.isChecked()

    def append_line(self, line: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {line}")
        self._line_count = min(self._line_count + 1, self._max_lines)
        self._update_title()

    def append_tx(self, command: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] TX → {command!r}")
        self._line_count = min(self._line_count + 1, self._max_lines)
        self._update_title()

    def clear(self) -> None:
        self.log_view.clear()
        self._line_count = 0
        self._update_title()

    def _update_title(self) -> None:
        suffix = "línea" if self._line_count == 1 else "líneas"
        self.toggle_button.setText(f"Log crudo serial ({self._line_count} {suffix})")
