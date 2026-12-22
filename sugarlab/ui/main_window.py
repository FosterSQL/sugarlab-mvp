"""Main desktop window for SugarLab MVP (PySide6)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sugarlab.config import format_save_dir_for_config
from sugarlab.models import CapturedMeasurement, ConnectionState, Reading
from sugarlab.ui.widgets import (
    APP_STYLESHEET,
    DEFAULT_RAW_LOG_MAX_LINES,
    ConnectionStatusIndicator,
    LiveReadingPanel,
    RawLogPanel,
    SimulationBadge,
    format_reading_value,
)

if TYPE_CHECKING:
    from sugarlab.config import AppConfig
    from sugarlab.device import DeviceController
    from sugarlab.storage import MeasurementStore

SIMULATOR_PORT_NAME = "SIMULADOR"

TABLE_HEADERS = [
    "Hora guardado",
    "Fecha equipo",
    "°Z",
    "Ángulo (°)",
    "Temp (°C)",
    "Tubo (mm)",
    "λ (nm)",
    "Abs.",
    "Título",
    "Descripción",
    "SHA-256",
]


class MainWindow(QMainWindow):
    """High-contrast operator interface designed for >150 samples/day."""

    def __init__(
        self,
        config: AppConfig,
        controller: DeviceController,
        store: MeasurementStore,
        config_path: Path | str,
        port_lister: Optional[Callable[[], list[str]]] = None,
        simulate: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._controller = controller
        self._store = store
        self._config_path = Path(config_path)
        self._port_lister = port_lister
        self._simulate = simulate

        self._connection_state = ConnectionState.DISCONNECTED
        self._latest_reading: Optional[Reading] = None
        self._last_error: str = ""
        self._awaiting_manual_prompt: bool = False
        self._current_save_dir = Path(getattr(store, "save_dir", config.save_dir))

        self.setWindowTitle(
            "SugarLab MVP — Polarímetro" + (" [SIMULACIÓN]" if simulate else "")
        )
        self.resize(1120, 720)
        self.setMinimumSize(900, 620)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_ui()
        self._setup_shortcuts()
        self._connect_signals()

        self.refresh_ports()
        self._update_save_dir_display()
        self.load_today_measurements()
        self._set_connection_controls(ConnectionState.DISCONNECTED, "")

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root_widget = QWidget(self)
        root_widget.setObjectName("rootContainer")
        self.setCentralWidget(root_widget)

        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(14, 12, 14, 10)
        root_layout.setSpacing(10)

        root_layout.addWidget(self._build_connection_bar())
        root_layout.addWidget(self._build_live_panel())
        root_layout.addWidget(self._build_capture_panel())
        root_layout.addWidget(self._build_folder_bar())
        root_layout.addWidget(self._build_table_section(), stretch=1)
        root_layout.addWidget(self._build_raw_log_panel())

        status_bar = QStatusBar(self)
        self.setStatusBar(status_bar)
        status_bar.showMessage("Listo. Conecte el polarímetro para iniciar lecturas.")

    def _build_connection_bar(self) -> QFrame:
        bar = QFrame(self)
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(10)

        self.status_indicator = ConnectionStatusIndicator(bar)
        layout.addWidget(self.status_indicator)

        self.sim_badge = SimulationBadge(bar)
        self.sim_badge.setVisible(self._simulate)
        layout.addWidget(self.sim_badge)

        layout.addStretch(1)

        port_label = QLabel("Puerto:", bar)
        port_label.setObjectName("subtleLabel")
        port_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(port_label)

        self.port_combo = QComboBox(bar)
        self.port_combo.setMinimumWidth(145)
        self.port_combo.setToolTip("Seleccione el puerto serial del polarímetro.")
        layout.addWidget(self.port_combo)

        self.refresh_ports_btn = QPushButton("Refrescar", bar)
        self.refresh_ports_btn.setAutoDefault(False)
        self.refresh_ports_btn.setToolTip("Actualizar la lista de puertos COM disponibles.")
        self.refresh_ports_btn.clicked.connect(self.refresh_ports)
        layout.addWidget(self.refresh_ports_btn)

        self.connect_btn = QPushButton("Conectar", bar)
        self.connect_btn.setObjectName("connectButton")
        self.connect_btn.setAutoDefault(False)
        self.connect_btn.setMinimumWidth(115)
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        layout.addWidget(self.connect_btn)

        self.live_poll_checkbox = QCheckBox("Lectura en vivo", bar)
        self.live_poll_checkbox.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.live_poll_checkbox.setChecked(bool(getattr(self._config, "poll_enabled", True)))
        self.live_poll_checkbox.setToolTip(
            "Envía periódicamente el comando de lectura con delimitador ('n' por defecto) "
            "para actualizar las tarjetas en tiempo real."
        )
        self.live_poll_checkbox.toggled.connect(self._on_live_polling_toggled)
        layout.addWidget(self.live_poll_checkbox)

        return bar

    def _build_live_panel(self) -> LiveReadingPanel:
        self.live_panel = LiveReadingPanel(self)
        return self.live_panel

    def _build_capture_panel(self) -> QFrame:
        card = QFrame(self)
        card.setObjectName("sectionCard")
        root = QVBoxLayout(card)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Operator input row
        inputs_row = QHBoxLayout()
        inputs_row.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        title_label = QLabel("Título de la muestra", card)
        title_label.setObjectName("subtleLabel")
        title_label.setStyleSheet("font-weight: 700;")
        self.title_edit = QLineEdit(card)
        self.title_edit.setPlaceholderText("Ej. Tanque 1 — lote 42 (Enter para capturar)")
        self.title_edit.setClearButtonEnabled(True)
        self.title_edit.returnPressed.connect(self.capture_current_reading)
        title_col.addWidget(title_label)
        title_col.addWidget(self.title_edit)

        desc_col = QVBoxLayout()
        desc_col.setSpacing(3)
        desc_label = QLabel("Descripción / observaciones", card)
        desc_label.setObjectName("subtleLabel")
        desc_label.setStyleSheet("font-weight: 700;")
        self.description_edit = QLineEdit(card)
        self.description_edit.setPlaceholderText("Notas opcionales del operador…")
        self.description_edit.setClearButtonEnabled(True)
        self.description_edit.returnPressed.connect(self.capture_current_reading)
        desc_col.addWidget(desc_label)
        desc_col.addWidget(self.description_edit)

        inputs_row.addLayout(title_col, stretch=2)
        inputs_row.addLayout(desc_col, stretch=3)
        root.addLayout(inputs_row)

        # Action buttons row
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)

        self.capture_btn = QPushButton("Capturar y Guardar (Enter / F5)", card)
        self.capture_btn.setObjectName("primaryButton")
        self.capture_btn.setAutoDefault(False)
        self.capture_btn.setEnabled(False)
        self.capture_btn.setMinimumHeight(38)
        self.capture_btn.setToolTip(
            "Guarda la lectura actual con el título y descripción en el CSV del día."
        )
        self.capture_btn.clicked.connect(self.capture_current_reading)
        buttons_row.addWidget(self.capture_btn, stretch=2)

        wl_cmd = getattr(self._config, "cmd_wavelength", "1")
        self.wavelength_btn = QPushButton("Cambiar λ (F2)", card)
        self.wavelength_btn.setObjectName("wavelengthButton")
        self.wavelength_btn.setAutoDefault(False)
        self.wavelength_btn.setMinimumHeight(38)
        self.wavelength_btn.setToolTip(
            f"Envía '{wl_cmd}' al equipo para alternar longitud de onda "
            "(VIS 589.44 nm / NIR 882.60 nm)."
        )
        self.wavelength_btn.clicked.connect(self._on_toggle_wavelength)
        buttons_row.addWidget(self.wavelength_btn, stretch=1)

        self.request_reading_btn = QPushButton("Leer con delimitador (F6)", card)
        self.request_reading_btn.setAutoDefault(False)
        self.request_reading_btn.setMinimumHeight(38)
        self.request_reading_btn.setToolTip("Envía 'n' al equipo.")
        self.request_reading_btn.clicked.connect(self._on_request_reading)
        buttons_row.addWidget(self.request_reading_btn, stretch=1)

        self.request_plain_btn = QPushButton("Leer sin delimitador (F7)", card)
        self.request_plain_btn.setAutoDefault(False)
        self.request_plain_btn.setMinimumHeight(38)
        self.request_plain_btn.setToolTip("Envía 'p' al equipo.")
        self.request_plain_btn.clicked.connect(self._on_request_plain_print)
        buttons_row.addWidget(self.request_plain_btn, stretch=1)

        self.reset_btn = QPushButton("Reset", card)
        self.reset_btn.setObjectName("dangerButton")
        self.reset_btn.setAutoDefault(False)
        self.reset_btn.setMinimumHeight(38)
        self.reset_btn.setMinimumWidth(96)
        self.reset_btn.setToolTip(
            "Envía '0' al equipo para hacer RESET (requiere confirmación)."
        )
        self.reset_btn.clicked.connect(self._on_reset_clicked)
        buttons_row.addWidget(self.reset_btn)

        root.addLayout(buttons_row)
        return card

    def _build_folder_bar(self) -> QFrame:
        bar = QFrame(self)
        bar.setObjectName("folderBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 7, 14, 7)
        layout.setSpacing(10)

        label = QLabel("Carpeta de guardado:", bar)
        label.setObjectName("subtleLabel")
        label.setStyleSheet("font-weight: 700;")
        layout.addWidget(label)

        self.save_dir_edit = QLineEdit(bar)
        self.save_dir_edit.setReadOnly(True)
        self.save_dir_edit.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout.addWidget(self.save_dir_edit, stretch=1)

        self.change_dir_btn = QPushButton("Carpeta de guardado…", bar)
        self.change_dir_btn.setAutoDefault(False)
        self.change_dir_btn.clicked.connect(self._on_choose_save_dir)
        layout.addWidget(self.change_dir_btn)

        self.open_dir_btn = QPushButton("Abrir carpeta", bar)
        self.open_dir_btn.setAutoDefault(False)
        self.open_dir_btn.clicked.connect(self._on_open_save_dir)
        layout.addWidget(self.open_dir_btn)

        return bar

    def _build_table_section(self) -> QFrame:
        card = QFrame(self)
        card.setObjectName("sectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Capturas de hoy", card)
        title.setObjectName("sectionTitle")
        header.addWidget(title)

        self.count_badge = QLabel("0 capturas", card)
        self.count_badge.setObjectName("countBadge")
        header.addWidget(self.count_badge)

        header.addStretch(1)

        ro_hint = QLabel("Solo lectura · Integridad verificada con SHA-256", card)
        ro_hint.setObjectName("mutedLabel")
        header.addWidget(ro_hint)

        layout.addLayout(header)

        self.captures_table = QTableWidget(0, len(TABLE_HEADERS), card)
        self.captures_table.setHorizontalHeaderLabels(TABLE_HEADERS)
        self.captures_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.captures_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.captures_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.captures_table.setAlternatingRowColors(True)
        self.captures_table.verticalHeader().setVisible(False)
        self.captures_table.verticalHeader().setDefaultSectionSize(28)
        self.captures_table.setWordWrap(False)

        hh = self.captures_table.horizontalHeader()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)

        col_widths = [92, 130, 74, 82, 82, 78, 76, 60, 150, 170, 98]
        for idx, width in enumerate(col_widths):
            self.captures_table.setColumnWidth(idx, width)

        layout.addWidget(self.captures_table, stretch=1)
        return card

    def _build_raw_log_panel(self) -> RawLogPanel:
        self.raw_log_panel = RawLogPanel(max_lines=DEFAULT_RAW_LOG_MAX_LINES, parent=self)
        return self.raw_log_panel

    def _setup_shortcuts(self) -> None:
        self._shortcut_capture = QShortcut(QKeySequence("F5"), self)
        self._shortcut_capture.activated.connect(self.capture_current_reading)

        self._shortcut_wavelength = QShortcut(QKeySequence("F2"), self)
        self._shortcut_wavelength.activated.connect(self._on_toggle_wavelength)

        self._shortcut_request = QShortcut(QKeySequence("F6"), self)
        self._shortcut_request.activated.connect(self._on_request_reading)

        self._shortcut_request_plain = QShortcut(QKeySequence("F7"), self)
        self._shortcut_request_plain.activated.connect(self._on_request_plain_print)

    def _connect_signals(self) -> None:
        self._controller.state_changed.connect(self._on_state_changed)
        self._controller.reading_received.connect(self._on_reading_received)
        self._controller.wavelength_changed.connect(self._on_wavelength_changed)
        self._controller.raw_line.connect(self._on_raw_line)
        cmd_sent_sig = getattr(self._controller, "command_sent", None)
        if cmd_sent_sig is not None:
            cmd_sent_sig.connect(self._on_command_sent)
        self._controller.error.connect(self._on_controller_error)

    # ------------------------------------------------------------------
    # Port Management & Connection Slots
    # ------------------------------------------------------------------

    def refresh_ports(self) -> None:
        previous = self.port_combo.currentText().strip()
        ports: list[str] = []

        if self._simulate:
            ports.append(SIMULATOR_PORT_NAME)

        if self._port_lister is not None:
            try:
                discovered = list(self._port_lister())
            except Exception as exc:
                self._notify_status(f"Error al listar puertos: {exc}")
                discovered = []
            for port in discovered:
                clean_port = port.strip() if isinstance(port, str) else ""
                if clean_port and clean_port not in ports:
                    ports.append(clean_port)

        if not self._simulate and self._config.port and self._config.port not in ports:
            ports.insert(0, self._config.port)

        if previous and previous not in ports:
            if self._simulate or previous != SIMULATOR_PORT_NAME:
                ports.append(previous)

        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        self.port_combo.addItems(ports)
        if previous and previous in ports:
            self.port_combo.setCurrentText(previous)
        elif self._simulate and SIMULATOR_PORT_NAME in ports:
            self.port_combo.setCurrentText(SIMULATOR_PORT_NAME)
        elif self._config.port in ports:
            self.port_combo.setCurrentText(self._config.port)
        elif ports:
            self.port_combo.setCurrentIndex(0)
        self.port_combo.blockSignals(False)

    def _on_connect_clicked(self) -> None:
        if self._connection_state in (ConnectionState.CONNECTED, ConnectionState.CONNECTING):
            self._controller.disconnect_device()
            return

        port = self.port_combo.currentText().strip()
        if not port:
            QMessageBox.warning(
                self,
                "Sin puerto seleccionado",
                "Seleccione un puerto COM válido o refresque la lista de puertos.",
            )
            return

        if not self._simulate and port != self._config.port:
            self._config.port = port
            self._safe_save_config()

        self._awaiting_manual_prompt = not self.live_poll_checkbox.isChecked()
        self._controller.connect_device(port)

    def _set_connection_controls(self, state: ConnectionState, message: str) -> None:
        self._connection_state = state
        self.status_indicator.set_state(state, message)

        is_active = state in (ConnectionState.CONNECTED, ConnectionState.CONNECTING)
        self.connect_btn.setText("Desconectar" if is_active else "Conectar")
        target_name = "disconnectButton" if is_active else "connectButton"
        self.connect_btn.setObjectName(target_name)
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)

        self.port_combo.setEnabled(not is_active)
        self.refresh_ports_btn.setEnabled(not is_active)

        is_connected = state == ConnectionState.CONNECTED
        self.wavelength_btn.setEnabled(is_connected)
        self.request_reading_btn.setEnabled(is_connected)
        self.request_plain_btn.setEnabled(is_connected)
        self.reset_btn.setEnabled(is_connected)

    # ------------------------------------------------------------------
    # Controller Signal Handlers
    # ------------------------------------------------------------------

    def _on_state_changed(self, state: ConnectionState, message: str) -> None:
        self._set_connection_controls(state, message)
        if message:
            self._notify_status(message)

        if state == ConnectionState.CONNECTED:
            if not self.live_poll_checkbox.isChecked() and self._latest_reading is None:
                self.live_panel.set_no_reading_message(
                    "Conectado (manual) — pulse F6 o F7 para iniciar lectura"
                )
            if self._awaiting_manual_prompt:
                self._awaiting_manual_prompt = False
                self._prompt_manual_initial_reading()
        elif state == ConnectionState.DISCONNECTED:
            self._awaiting_manual_prompt = False
            if self._latest_reading is None:
                self.live_panel.set_no_reading_message(
                    "Sin lectura reciente — conecte el equipo o solicite lectura"
                )

    def _prompt_manual_initial_reading(self) -> None:
        reply = QMessageBox.question(
            self,
            "Iniciar lectura",
            "Equipo conectado en modo manual (Lectura en vivo desactivada).\n\n"
            "¿Desea iniciar lectura ahora?\n"
            "También puede usar F6 (con delimitador) o F7 (sin delimitador).",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply == QMessageBox.Yes:
            self._notify_status("Iniciando lectura manual…")
            self._controller.request_reading()
        else:
            self._notify_status(
                "Conectado en modo manual — pulse F6 o F7 para iniciar lectura."
            )

    def _on_reading_received(self, reading: Reading) -> None:
        self._latest_reading = reading
        self.live_panel.update_reading(reading)
        self.capture_btn.setEnabled(True)

    def _on_wavelength_changed(self, wavelength_nm: float) -> None:
        self.live_panel.update_wavelength(wavelength_nm)
        self._notify_status(
            f"Longitud de onda confirmada: {format_reading_value(wavelength_nm, 2)} nm "
            "(actualizando lectura…)"
        )

    def _on_raw_line(self, line: str) -> None:
        self.raw_log_panel.append_line(line)
        try:
            self._store.log_raw(line)
        except Exception as exc:
            self._notify_status(f"No se pudo escribir el log crudo: {exc}")

    def _on_command_sent(self, command: str) -> None:
        self.raw_log_panel.append_tx(command)

    def _on_controller_error(self, message: str) -> None:
        self._last_error = message
        self._notify_status(f"Error: {message}")

    # ------------------------------------------------------------------
    # Capture & Instrument Control Actions
    # ------------------------------------------------------------------

    def capture_current_reading(self) -> Optional[CapturedMeasurement]:
        if self._latest_reading is None:
            return None

        title = self.title_edit.text().strip()
        description = self.description_edit.text().strip()

        try:
            measurement = self._store.save(self._latest_reading, title, description)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al guardar",
                f"No se pudo guardar la medición en la carpeta configurada:\n{exc}",
            )
            return None

        self._insert_measurement_row(measurement, row=0)
        self._update_count_badge()

        sugar_txt = format_reading_value(measurement.reading.sugar_z, 2)
        saved_time = measurement.saved_at.strftime("%H:%M:%S")
        label = f" — {title}" if title else ""
        self._notify_status(f"Guardado: {sugar_txt} °Z{label} ({saved_time})")

        self.title_edit.clear()
        self.description_edit.clear()
        self.title_edit.setFocus(Qt.FocusReason.OtherFocusReason)
        return measurement

    def _on_toggle_wavelength(self) -> None:
        wl_cmd = getattr(self._config, "cmd_wavelength", "1")
        self._notify_status(f"Solicitando cambio de longitud de onda ('{wl_cmd}')…")
        self._controller.toggle_wavelength()

    def _on_request_reading(self) -> None:
        self._controller.request_reading()

    def _on_request_plain_print(self) -> None:
        self._controller.request_plain_print()

    def _on_live_polling_toggled(self, checked: bool) -> None:
        self._config.poll_enabled = bool(checked)
        self._controller.set_polling(bool(checked))
        self._safe_save_config()
        state_txt = "activada" if checked else "pausada"
        self._notify_status(f"Lectura en vivo {state_txt}.")

    def _on_reset_clicked(self) -> None:
        reply = QMessageBox.question(
            self,
            "Confirmar Reset",
            "¿Seguro que desea enviar RESET al equipo?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            self._notify_status("Reset cancelado por el operador.")
            return

        self._last_error = ""
        sent = self._controller.send_reset()
        if not sent:
            detail = (
                f"\n\nDetalle: {self._last_error}"
                if self._last_error
                else ""
            )
            QMessageBox.warning(
                self,
                "Reset no enviado",
                "No se pudo enviar el comando RESET al equipo. "
                "Verifique que 'cmd_reset' esté configurado y el equipo conectado."
                f"{detail}",
            )
        else:
            self._notify_status("Comando RESET enviado al equipo.")

    # ------------------------------------------------------------------
    # Save Directory & Table Management
    # ------------------------------------------------------------------

    def _update_save_dir_display(self) -> None:
        path_str = str(self._current_save_dir)
        self.save_dir_edit.setText(path_str)
        self.save_dir_edit.setToolTip(path_str)

    def _on_choose_save_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta de guardado",
            str(self._current_save_dir),
        )
        if not selected:
            return

        try:
            self._store.set_save_dir(selected)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Carpeta inválida",
                f"No se pudo usar la carpeta seleccionada:\n{exc}",
            )
            return

        self._current_save_dir = Path(selected).resolve()
        self._config.save_dir = format_save_dir_for_config(
            self._current_save_dir, self._config_path.resolve().parent
        )
        self._safe_save_config()
        self._update_save_dir_display()
        self.load_today_measurements()
        self._notify_status(f"Carpeta de guardado actualizada: {self._current_save_dir}")

    def _on_open_save_dir(self) -> None:
        try:
            self._current_save_dir.mkdir(parents=True, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(str(self._current_save_dir))  # type: ignore[attr-defined]
            else:
                raise OSError("Abrir carpeta solo está disponible directamente en Windows.")
        except Exception as exc:
            QMessageBox.warning(
                self,
                "No se pudo abrir la carpeta",
                f"No fue posible abrir:\n{self._current_save_dir}\n\n{exc}",
            )

    def load_today_measurements(self) -> None:
        self.captures_table.setRowCount(0)
        try:
            measurements = self._store.load_today()
        except Exception as exc:
            self._notify_status(f"Error al cargar capturas de hoy: {exc}")
            self._update_count_badge()
            return

        # Display newest entries at the top for fast verification during capture
        for measurement in reversed(measurements):
            row = self.captures_table.rowCount()
            self._insert_measurement_row(measurement, row=row)
        self._update_count_badge()

    def _insert_measurement_row(self, measurement: CapturedMeasurement, row: int) -> None:
        r = measurement.reading
        self.captures_table.insertRow(row)

        temp_txt = format_reading_value(r.temp_c, 2) + ("*" if r.temp_is_default else "")
        if r.tube_mm is None:
            tube_txt = "—"
        else:
            tube_txt = format_reading_value(r.tube_mm, 1) + ("*" if r.tube_is_default else "")

        sha_full = measurement.sha256 or ""
        sha_short = sha_full[:10]

        values = [
            measurement.saved_at.strftime("%H:%M:%S"),
            r.device_timestamp,
            format_reading_value(r.sugar_z, 2),
            format_reading_value(r.angle_deg, 3),
            temp_txt,
            tube_txt,
            format_reading_value(r.wavelength_nm, 2),
            format_reading_value(r.absorbance, 1),
            measurement.title,
            measurement.description,
            sha_short,
        ]

        mono_font = QFont("Consolas")
        mono_font.setStyleHint(QFont.StyleHint.Monospace)

        for col, text in enumerate(values):
            item = QTableWidgetItem(text)
            if col in (2, 3, 4, 5, 6, 7):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            elif col == 0:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if col == 10:
                item.setFont(mono_font)
                item.setToolTip(sha_full)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif col in (8, 9) and text:
                item.setToolTip(text)
            self.captures_table.setItem(row, col, item)

    def _update_count_badge(self) -> None:
        count = self.captures_table.rowCount()
        suffix = "captura" if count == 1 else "capturas"
        self.count_badge.setText(f"{count} {suffix}")

    def _safe_save_config(self) -> None:
        try:
            self._config.save(self._config_path)
        except Exception as exc:
            self._notify_status(f"No se pudo guardar config.json: {exc}")

    def _notify_status(self, message: str) -> None:
        status_bar = self.statusBar()
        if status_bar is not None:
            status_bar.showMessage(message, 8000)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        try:
            self._controller.disconnect_device()
        except Exception:
            pass
        event.accept()
