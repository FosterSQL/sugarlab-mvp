"""Smoke tests for SugarLab MVP PySide6 UI."""

from __future__ import annotations

import csv
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QAbstractItemView, QApplication, QFileDialog, QMessageBox

from sugarlab.models import CapturedMeasurement, ConnectionState, Reading
from sugarlab.ui.main_window import SIMULATOR_PORT_NAME, MainWindow
from sugarlab.ui.widgets import APP_STYLESHEET

CSV_COLUMNS = [
    "id",
    "saved_at",
    "device_timestamp",
    "sugar_z",
    "angle_deg",
    "temp_c",
    "temp_is_default",
    "tube_mm",
    "tube_is_default",
    "wavelength_nm",
    "absorbance",
    "title",
    "description",
    "raw",
    "sha256",
]


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@dataclass
class StubConfig:
    port: str = "COM6"
    save_dir: str = ""
    poll_enabled: bool = True
    saved_paths: list[Path] | None = None

    def save(self, path: Path | str) -> None:
        if self.saved_paths is None:
            self.saved_paths = []
        self.saved_paths.append(Path(path))


class StubController(QObject):
    state_changed = Signal(object, str)
    reading_received = Signal(object)
    wavelength_changed = Signal(float)
    raw_line = Signal(str)
    command_sent = Signal(str)
    error = Signal(str)

    def __init__(self, reset_result: bool = True) -> None:
        super().__init__()
        self.connected_ports: list[str] = []
        self.disconnect_calls: int = 0
        self.request_reading_calls: int = 0
        self.request_plain_print_calls: int = 0
        self.toggle_wavelength_calls: int = 0
        self.polling_calls: list[bool] = []
        self.reset_calls: int = 0
        self.reset_result: bool = reset_result

    def connect_device(self, port: str) -> None:
        self.connected_ports.append(port)
        self.state_changed.emit(ConnectionState.CONNECTED, f"Conectado a {port}")

    def disconnect_device(self) -> None:
        self.disconnect_calls += 1
        self.state_changed.emit(ConnectionState.DISCONNECTED, "Desconectado")

    def request_reading(self) -> None:
        self.request_reading_calls += 1

    def request_plain_print(self) -> None:
        self.request_plain_print_calls += 1

    def set_polling(self, enabled: bool) -> None:
        self.polling_calls.append(enabled)

    def toggle_wavelength(self) -> None:
        self.toggle_wavelength_calls += 1

    def send_reset(self) -> bool:
        self.reset_calls += 1
        if not self.reset_result:
            self.error.emit("cmd_reset no configurado en modo real")
        return self.reset_result


class StubMeasurementStore:
    """Contract-compatible CSV store stub for isolated UI tests."""

    def __init__(self, save_dir: Path | str) -> None:
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.raw_lines: list[str] = []
        self._items: list[CapturedMeasurement] = []

    def set_save_dir(self, path: Path | str) -> None:
        self.save_dir = Path(path)
        self.save_dir.mkdir(parents=True, exist_ok=True)

    def _csv_path(self) -> Path:
        return self.save_dir / f"mediciones_{datetime.now():%Y-%m-%d}.csv"

    def save(self, reading: Reading, title: str, description: str) -> CapturedMeasurement:
        saved_at = datetime.now()
        mid = saved_at.strftime("%Y%m%d_%H%M%S_%f")
        payload = f"{reading.raw}|{reading.device_timestamp}|{reading.sugar_z}|{reading.angle_deg}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        item = CapturedMeasurement(
            id=mid,
            reading=reading,
            title=title,
            description=description,
            saved_at=saved_at,
            sha256=digest,
        )
        self._items.append(item)

        csv_path = self._csv_path()
        file_exists = csv_path.exists()
        with csv_path.open("a", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=",")
            if not file_exists:
                writer.writerow(CSV_COLUMNS)
            writer.writerow(
                [
                    item.id,
                    item.saved_at.isoformat(timespec="seconds"),
                    reading.device_timestamp,
                    reading.sugar_z,
                    reading.angle_deg,
                    reading.temp_c,
                    reading.temp_is_default,
                    "" if reading.tube_mm is None else reading.tube_mm,
                    reading.tube_is_default,
                    reading.wavelength_nm,
                    reading.absorbance,
                    item.title,
                    item.description,
                    reading.raw,
                    item.sha256,
                ]
            )
        return item

    def log_raw(self, line: str) -> None:
        self.raw_lines.append(line)

    def load_today(self) -> list[CapturedMeasurement]:
        return list(self._items)


def _make_store(tmp_path: Path):
    """Use real MeasurementStore if available, otherwise contract-compatible stub."""
    try:
        from sugarlab.storage import MeasurementStore

        return MeasurementStore(tmp_path)
    except ImportError:
        return StubMeasurementStore(tmp_path)


def _make_sample_reading(
    *,
    sugar_z: float = -0.0,
    angle_deg: float = -0.002,
    temp_c: float = 20.0,
    temp_is_default: bool = True,
    tube_mm: Optional[float] = 200.0,
    tube_is_default: bool = True,
    wavelength_nm: float = 589.44,
    absorbance: float = 0.0,
) -> Reading:
    return Reading(
        device_timestamp="11.12.2026 16:00",
        sugar_z=sugar_z,
        angle_deg=angle_deg,
        temp_c=temp_c,
        temp_is_default=temp_is_default,
        tube_mm=tube_mm,
        tube_is_default=tube_is_default,
        wavelength_nm=wavelength_nm,
        absorbance=absorbance,
        raw="11.12.2026 16:00;  -0.00;  -0.002;  20.00*; 200.0*;589.44;  0.0;",
    )


def _build_window(
    tmp_path: Path,
    *,
    simulate: bool = False,
    reset_result: bool = True,
) -> tuple[MainWindow, StubConfig, StubController, object]:
    config = StubConfig(port="COM6", save_dir=str(tmp_path))
    controller = StubController(reset_result=reset_result)
    store = _make_store(tmp_path)
    window = MainWindow(
        config=config,
        controller=controller,
        store=store,
        config_path=tmp_path / "config.json",
        port_lister=lambda: ["COM6", "COM7"],
        simulate=simulate,
    )
    return window, config, controller, store


def test_window_loads_with_capture_disabled_and_readonly_table(qapp, tmp_path: Path) -> None:
    window, _, controller, _ = _build_window(tmp_path, simulate=False)
    try:
        assert not window.capture_btn.isEnabled()
        assert window.live_panel.no_reading_label.isVisibleTo(window.live_panel)
        assert window.captures_table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
        assert window.captures_table.rowCount() == 0
        assert not window.raw_log_panel.is_expanded()
        assert not window.sim_badge.isVisibleTo(window)
    finally:
        window.close()
        assert controller.disconnect_calls == 1


def test_reading_normalizes_negative_zero_and_shows_default_badges(qapp, tmp_path: Path) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    try:
        reading = _make_sample_reading(
            sugar_z=-0.0,
            angle_deg=-0.002,
            temp_c=20.0,
            temp_is_default=True,
            tube_mm=200.0,
            tube_is_default=True,
            wavelength_nm=589.44,
            absorbance=-0.0,
        )
        controller.reading_received.emit(reading)

        assert window.capture_btn.isEnabled()
        assert window.live_panel.sugar_card.value_text() == "0.00"
        assert "-0.00" not in window.live_panel.sugar_card.value_text()
        assert window.live_panel.angle_card.value_text() == "-0.002"
        assert window.live_panel.temp_card.value_text() == "20.00"
        assert window.live_panel.temp_card.is_default_visible()
        assert "*" in window.live_panel.temp_card.default_badge.text()
        assert window.live_panel.tube_card.value_text() == "200.0"
        assert window.live_panel.tube_card.is_default_visible()
        assert window.live_panel.wavelength_card.value_text() == "589.44"
        assert window.live_panel.wavelength_card.tag_label.text() == "VIS"
        assert window.live_panel.absorbance_card.value_text() == "0.0"
        assert "11.12.2026 16:00" in window.live_panel.timestamp_label.text()

        # Verify missing tube renders em-dash and clears default badge
        reading_no_tube = _make_sample_reading(
            sugar_z=12.34,
            temp_c=23.53,
            temp_is_default=False,
            tube_mm=None,
            tube_is_default=False,
        )
        controller.reading_received.emit(reading_no_tube)
        assert window.live_panel.tube_card.value_text() == "—"
        assert not window.live_panel.temp_card.is_default_visible()
        assert not window.live_panel.tube_card.is_default_visible()
    finally:
        window.close()


def test_capture_adds_table_row_and_writes_csv_with_sha256(qapp, tmp_path: Path) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    try:
        controller.reading_received.emit(_make_sample_reading(sugar_z=15.42))
        window.title_edit.setText("Lote 42")
        window.description_edit.setText("Tanque principal")

        window.capture_btn.click()

        assert window.captures_table.rowCount() == 1
        assert window.captures_table.item(0, 2).text() == "15.42"
        assert window.captures_table.item(0, 4).text() == "20.00*"
        assert window.captures_table.item(0, 5).text() == "200.0*"
        assert window.captures_table.item(0, 8).text() == "Lote 42"
        assert window.captures_table.item(0, 9).text() == "Tanque principal"

        sha_item = window.captures_table.item(0, 10)
        assert len(sha_item.text()) == 10
        assert len(sha_item.toolTip()) == 64
        assert sha_item.toolTip().startswith(sha_item.text())

        # Inputs cleared for rapid next sample
        assert window.title_edit.text() == ""
        assert window.description_edit.text() == ""
        assert "1 captura" in window.count_badge.text()

        # Verify CSV persisted in tmp_path with sha256 column
        csv_files = list(tmp_path.glob("mediciones_*.csv"))
        assert len(csv_files) == 1
        with csv_files[0].open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh, delimiter=",")
            assert reader.fieldnames is not None
            assert "sha256" in reader.fieldnames
            rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["title"] == "Lote 42"
        assert rows[0]["sha256"] == sha_item.toolTip()
    finally:
        window.close()


def test_reset_cancelled_does_not_call_send_reset(qapp, tmp_path: Path, monkeypatch) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    captured_args: dict[str, object] = {}

    def fake_question(parent, title, text, buttons, default_button):
        captured_args["title"] = title
        captured_args["text"] = text
        captured_args["default_button"] = default_button
        return QMessageBox.No

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    try:
        controller.state_changed.emit(ConnectionState.CONNECTED, "Conectado")
        window.reset_btn.click()
        assert controller.reset_calls == 0
        assert captured_args["title"] == "Confirmar Reset"
        assert captured_args["default_button"] == QMessageBox.No
    finally:
        window.close()


def test_reset_confirmed_calls_send_reset_and_warns_on_false(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    window, _, controller, _ = _build_window(tmp_path, reset_result=False)
    warnings: list[str] = []

    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, text, *args, **kwargs: warnings.append(f"{title}: {text}"),
    )
    try:
        controller.state_changed.emit(ConnectionState.CONNECTED, "Conectado")
        window.reset_btn.click()
        assert controller.reset_calls == 1
        assert len(warnings) == 1
        assert "cmd_reset" in warnings[0]
    finally:
        window.close()


def test_wavelength_button_and_signal_update_card(qapp, tmp_path: Path) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    try:
        # Controles deshabilitados estando desconectado
        assert not window.wavelength_btn.isEnabled()
        assert not window.request_reading_btn.isEnabled()
        assert not window.request_plain_btn.isEnabled()
        assert not window.reset_btn.isEnabled()

        controller.state_changed.emit(ConnectionState.CONNECTED, "Conectado")
        assert window.wavelength_btn.isEnabled()
        assert window.request_reading_btn.isEnabled()
        assert window.request_plain_btn.isEnabled()
        assert window.reset_btn.isEnabled()

        window.wavelength_btn.click()
        assert controller.toggle_wavelength_calls == 1

        controller.wavelength_changed.emit(882.60)
        assert window.live_panel.wavelength_card.value_text() == "882.60"
        assert window.live_panel.wavelength_card.tag_label.text() == "NIR"

        controller.wavelength_changed.emit(589.44)
        assert window.live_panel.wavelength_card.value_text() == "589.44"
        assert window.live_panel.wavelength_card.tag_label.text() == "VIS"
    finally:
        window.close()


def test_plain_print_button_and_live_polling_checkbox(qapp, tmp_path: Path) -> None:
    window, config, controller, _ = _build_window(tmp_path)
    try:
        controller.state_changed.emit(ConnectionState.CONNECTED, "Conectado")

        window.request_reading_btn.click()
        assert controller.request_reading_calls == 1

        window.request_plain_btn.click()
        assert controller.request_plain_print_calls == 1

        assert window.live_poll_checkbox.isChecked()
        window.live_poll_checkbox.setChecked(False)
        assert config.poll_enabled is False
        assert controller.polling_calls[-1] is False
        assert config.saved_paths == [tmp_path / "config.json"]
    finally:
        window.close()


def test_simulate_mode_raw_log_and_change_save_dir(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    new_dir = tmp_path / "otras_mediciones"
    window, config, controller, _ = _build_window(tmp_path, simulate=True)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args, **kwargs: str(new_dir))
    try:
        assert window.sim_badge.isVisibleTo(window)
        assert window.port_combo.currentText() == SIMULATOR_PORT_NAME

        controller.raw_line.emit("11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;")
        assert "589.44" in window.raw_log_panel.log_view.toPlainText()
        assert not window.raw_log_panel.is_expanded()
        window.raw_log_panel.set_expanded(True)
        assert window.raw_log_panel.is_expanded()

        window.change_dir_btn.click()
        assert config.save_dir == "otras_mediciones"
        assert config.saved_paths == [tmp_path / "config.json"]
        assert window.save_dir_edit.text() == str(new_dir.resolve())
    finally:
        window.close()


def test_stylesheet_defines_combobox_popup_and_checkbox_contrast() -> None:
    assert "QComboBox QAbstractItemView" in APP_STYLESHEET
    assert "QCheckBox" in APP_STYLESHEET
    assert "QMessageBox" in APP_STYLESHEET


def test_ports_and_live_poll_checkbox_remain_visible_after_reconnect_cycles(
    qapp, tmp_path: Path
) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    try:
        window.show()
        qapp.processEvents()

        for _ in range(3):
            window.connect_btn.click()
            qapp.processEvents()
            assert not window.status_indicator.status_label.text().startswith(
                "Conectado — Conectado"
            )
            window.connect_btn.click()
            qapp.processEvents()
            window.refresh_ports()
            qapp.processEvents()

        assert window.port_combo.count() >= 2
        assert window.port_combo.itemText(0) == "COM6"
        assert window.live_poll_checkbox.isVisibleTo(window)
        assert window.live_poll_checkbox.text() == "Lectura en vivo"
    finally:
        window.close()


def test_expanding_raw_log_preserves_metric_card_minimum_heights(
    qapp, tmp_path: Path
) -> None:
    window, _, _, _ = _build_window(tmp_path)
    try:
        window.show()
        window.raw_log_panel.set_expanded(True)
        qapp.processEvents()

        cards = (
            window.live_panel.sugar_card,
            window.live_panel.angle_card,
            window.live_panel.temp_card,
            window.live_panel.tube_card,
            window.live_panel.wavelength_card,
            window.live_panel.absorbance_card,
        )
        for card in cards:
            assert card.minimumHeight() >= 70
        assert window.live_panel.sugar_card.minimumHeight() >= 120
    finally:
        window.close()


def test_manual_mode_connect_prompts_iniciar_lectura_and_requests_on_yes(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    prompts: list[tuple[str, str]] = []

    def fake_question(parent, title, text, buttons, default_button):
        prompts.append((title, text))
        return QMessageBox.Yes

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    try:
        window.live_poll_checkbox.setChecked(False)
        window.connect_btn.click()

        assert len(prompts) == 1
        assert prompts[0][0] == "Iniciar lectura"
        assert controller.request_reading_calls == 1
    finally:
        window.close()


def test_manual_mode_connect_prompt_declined_waits_for_f6_f7(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.No)
    try:
        window.live_poll_checkbox.setChecked(False)
        window.connect_btn.click()

        assert controller.request_reading_calls == 0
        assert "F6" in window.live_panel.no_reading_label.text()
    finally:
        window.close()


def test_auto_mode_connect_does_not_show_manual_prompt(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    prompts: list[str] = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda parent, title, *args, **kwargs: (prompts.append(title), QMessageBox.No)[1],
    )
    try:
        assert window.live_poll_checkbox.isChecked()
        window.connect_btn.click()
        assert prompts == []
        assert controller.request_reading_calls == 0
    finally:
        window.close()


def test_tx_command_logged_and_wavelength_recorded_in_csv(qapp, tmp_path: Path) -> None:
    window, _, controller, _ = _build_window(tmp_path)
    try:
        controller.command_sent.emit("1")
        assert "TX → '1'" in window.raw_log_panel.log_view.toPlainText()

        reading_nir = _make_sample_reading(sugar_z=14.25, wavelength_nm=882.60)
        controller.reading_received.emit(reading_nir)
        window.title_edit.setText("Muestra NIR")
        window.capture_btn.click()

        csv_files = list(tmp_path.glob("mediciones_*.csv"))
        assert len(csv_files) == 1
        with csv_files[0].open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh, delimiter=","))
        assert len(rows) == 1
        assert float(rows[0]["wavelength_nm"]) == pytest.approx(882.60)
    finally:
        window.close()
