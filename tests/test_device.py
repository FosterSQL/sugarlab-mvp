"""Pruebas unitarias para DeviceController."""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable, Optional

import pytest
from PySide6.QtCore import QCoreApplication

from sugarlab.config import AppConfig
from sugarlab.device import DeviceController
from sugarlab.models import ConnectionState, Reading, Transport
from sugarlab.transport import TransportError


def _get_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


def _wait_until(
    predicate: Callable[[], bool],
    timeout: float = 3.0,
) -> bool:
    app = _get_app()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


class _RecordingTransport(Transport):
    """Transporte fake para verificar comandos y fallos controlados."""

    def __init__(
        self,
        fail_open: bool = False,
        fail_read_error: Optional[Exception] = None,
        lines: Optional[list[str]] = None,
    ) -> None:
        self._fail_open = fail_open
        self._fail_read_error = fail_read_error
        self._open = False
        self._lock = threading.Lock()
        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self.written: list[bytes] = []
        self.open_count = 0
        self.close_count = 0
        if lines:
            for line in lines:
                self._queue.put(line)

    def open(self) -> None:
        with self._lock:
            self.open_count += 1
            if self._fail_open:
                raise TransportError("Fallo simulado al abrir puerto.")
            self._open = True

    def close(self) -> None:
        with self._lock:
            self.close_count += 1
            if not self._open:
                return
            self._open = False
        self._queue.put(None)

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._open

    def write(self, data: bytes) -> None:
        with self._lock:
            if not self._open:
                raise TransportError("Puerto fake cerrado.")
            self.written.append(data)

    def readline(self, timeout: float = 0.5) -> Optional[str]:
        if not self.is_open:
            return None
        if self._fail_read_error is not None:
            err = self._fail_read_error
            self._fail_read_error = None
            raise err
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is None or not self.is_open:
            return None
        return item

    def push_line(self, line: str) -> None:
        self._queue.put(line)


def test_connect_polling_and_clean_disconnect() -> None:
    _get_app()
    cfg = AppConfig(poll_interval_ms=80, reconnect_interval_ms=100)
    controller = DeviceController(config=cfg, simulate=True)

    states: list[ConnectionState] = []
    readings: list[Reading] = []
    raw_lines: list[str] = []

    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.reading_received.connect(readings.append)
    controller.raw_line.connect(raw_lines.append)

    try:
        controller.connect_device("SIM")
        assert _wait_until(lambda: len(readings) >= 2, timeout=3.0)
        assert ConnectionState.CONNECTED in states
        assert len(raw_lines) >= 2
        assert all(isinstance(r, Reading) for r in readings)
        assert all(10.0 <= r.sugar_z <= 20.0 for r in readings)
    finally:
        controller.disconnect_device()
        # Segunda desconexión debe ser segura
        controller.disconnect_device()

    assert _wait_until(
        lambda: len(states) > 0 and states[-1] == ConnectionState.DISCONNECTED,
        timeout=1.0,
    )


def test_toggle_wavelength_alternates() -> None:
    _get_app()
    cfg = AppConfig(poll_interval_ms=2000, reconnect_interval_ms=100)
    controller = DeviceController(config=cfg, simulate=True)

    states: list[ConnectionState] = []
    wavelengths: list[float] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.wavelength_changed.connect(wavelengths.append)

    try:
        controller.connect_device("SIM")
        assert _wait_until(lambda: ConnectionState.CONNECTED in states, timeout=2.0)

        controller.toggle_wavelength()
        assert _wait_until(lambda: len(wavelengths) >= 1, timeout=2.0)
        assert wavelengths[0] == pytest.approx(882.60)

        controller.toggle_wavelength()
        assert _wait_until(lambda: len(wavelengths) >= 2, timeout=2.0)
        assert wavelengths[1] == pytest.approx(589.44)
    finally:
        controller.disconnect_device()


def test_send_reset_in_simulator_produces_zero_reading() -> None:
    _get_app()
    cfg = AppConfig(poll_interval_ms=5000, reconnect_interval_ms=100)
    controller = DeviceController(config=cfg, simulate=True)

    states: list[ConnectionState] = []
    readings: list[Reading] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.reading_received.connect(readings.append)

    try:
        controller.connect_device("SIM")
        assert _wait_until(lambda: len(readings) >= 1, timeout=2.0)

        sent = controller.send_reset()
        assert sent is True
        assert _wait_until(
            lambda: any(
                r.sugar_z == pytest.approx(0.0)
                and r.angle_deg == pytest.approx(0.0)
                and r.absorbance == pytest.approx(0.0)
                for r in readings
            ),
            timeout=2.0,
        )
    finally:
        controller.disconnect_device()


def test_send_reset_real_mode_without_cmd_reset_emits_error_and_does_not_write() -> None:
    _get_app()
    cfg = AppConfig(
        cmd_read=None,
        cmd_reset=None,
        poll_interval_ms=100,
        reconnect_interval_ms=100,
    )
    fake = _RecordingTransport()
    controller = DeviceController(
        config=cfg,
        transport_factory=lambda _port: fake,
        simulate=False,
    )

    states: list[ConnectionState] = []
    errors: list[str] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.error.connect(errors.append)

    try:
        controller.connect_device("COM99")
        assert _wait_until(lambda: ConnectionState.CONNECTED in states, timeout=2.0)

        result = controller.send_reset()
        assert result is False
        assert _wait_until(lambda: len(errors) >= 1, timeout=1.0)
        assert "cmd_reset" in errors[0]

        # En modo escucha pasiva, request_reading no escribe nada y emite error claro
        controller.request_reading()
        assert _wait_until(lambda: any("cmd_read" in e for e in errors), timeout=1.0)
        time.sleep(0.15)
        assert fake.written == []
    finally:
        controller.disconnect_device()


def test_real_mode_keybind_commands_and_polling_toggle() -> None:
    _get_app()
    cfg = AppConfig(
        poll_enabled=False,
        poll_interval_ms=60,
        reconnect_interval_ms=100,
    )
    fake = _RecordingTransport()
    controller = DeviceController(
        config=cfg,
        transport_factory=lambda _port: fake,
        simulate=False,
    )

    states: list[ConnectionState] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))

    try:
        controller.connect_device("COM99")
        assert _wait_until(lambda: ConnectionState.CONNECTED in states, timeout=2.0)

        # Con poll_enabled=False no debe haber escrituras automáticas
        time.sleep(0.18)
        assert fake.written == []

        controller.toggle_wavelength()
        controller.request_reading()
        controller.request_plain_print()
        assert controller.send_reset() is True
        assert _wait_until(lambda: len(fake.written) >= 4, timeout=1.5)
        assert fake.written[:4] == [b"1", b"n", b"p", b"0"]

        # Al activar polling en caliente debe enviar b"n" periódicamente
        controller.set_polling(True)
        assert _wait_until(lambda: len(fake.written) >= 6, timeout=1.5)
        assert fake.written[4] == b"n"
    finally:
        controller.disconnect_device()


def test_auto_reconnect_after_open_failure() -> None:
    _get_app()
    cfg = AppConfig(
        cmd_read=None,
        poll_interval_ms=100,
        reconnect_interval_ms=50,
    )
    attempts = 0
    second_transport = _RecordingTransport(
        lines=["11.12.2026 15:59;  12.34;   4.272;  23.10; 200.0;589.44;  0.1;"]
    )

    def factory(_port: str) -> Transport:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return _RecordingTransport(fail_open=True)
        return second_transport

    controller = DeviceController(
        config=cfg,
        transport_factory=factory,
        simulate=False,
    )

    states: list[ConnectionState] = []
    errors: list[str] = []
    readings: list[Reading] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.error.connect(errors.append)
    controller.reading_received.connect(readings.append)

    try:
        controller.connect_device("COM99")
        assert _wait_until(lambda: len(readings) >= 1, timeout=3.0)
        assert attempts >= 2
        assert ConnectionState.ERROR in states
        assert ConnectionState.CONNECTED in states
        assert len(errors) >= 1
        assert readings[0].sugar_z == pytest.approx(12.34)
    finally:
        controller.disconnect_device()


def test_auto_reconnect_after_mid_session_drop() -> None:
    _get_app()
    cfg = AppConfig(
        cmd_read=None,
        poll_interval_ms=100,
        reconnect_interval_ms=50,
    )
    attempts = 0

    def factory(_port: str) -> Transport:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return _RecordingTransport(
                fail_read_error=TransportError("Cable desconectado.")
            )
        return _RecordingTransport(
            lines=["11.12.2026 16:05;  15.00;   5.193;  24.00; 200.0;589.44;  0.2;"]
        )

    controller = DeviceController(
        config=cfg,
        transport_factory=factory,
        simulate=False,
    )

    states: list[ConnectionState] = []
    readings: list[Reading] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.reading_received.connect(readings.append)

    try:
        controller.connect_device("COM99")
        assert _wait_until(lambda: len(readings) >= 1, timeout=3.0)
        assert attempts >= 2
        assert ConnectionState.ERROR in states
        assert states.count(ConnectionState.CONNECTED) >= 2
        assert readings[0].sugar_z == pytest.approx(15.00)
    finally:
        controller.disconnect_device()


def test_toggle_wavelength_pauses_polling_until_confirmation() -> None:
    _get_app()
    cfg = AppConfig(
        poll_enabled=True,
        poll_interval_ms=50,
        reconnect_interval_ms=100,
    )
    fake = _RecordingTransport()
    controller = DeviceController(
        config=cfg,
        transport_factory=lambda _port: fake,
        simulate=False,
        wavelength_settle_s=0.8,
    )

    states: list[ConnectionState] = []
    wavelengths: list[float] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.wavelength_changed.connect(wavelengths.append)

    try:
        controller.connect_device("COM6")
        assert _wait_until(lambda: b"n" in fake.written, timeout=2.0)

        controller.toggle_wavelength()
        assert _wait_until(lambda: b"1" in fake.written, timeout=1.5)
        idx_x = fake.written.index(b"1")

        # Durante la ventana de asentamiento no debe dispararse b"n" tras b"x".
        time.sleep(0.25)
        assert fake.written[idx_x + 1 :] == []

        # Al llegar la confirmación de longitud de onda debe reanudar el polling pronto.
        fake.push_line("882.60")
        assert _wait_until(lambda: len(wavelengths) >= 1, timeout=1.5)
        assert wavelengths[0] == pytest.approx(882.60)
        assert _wait_until(lambda: b"n" in fake.written[idx_x + 1 :], timeout=1.5)
    finally:
        controller.disconnect_device()


def test_toggle_wavelength_resumes_polling_after_settle_window_without_reply() -> None:
    _get_app()
    cfg = AppConfig(
        poll_enabled=True,
        poll_interval_ms=50,
        reconnect_interval_ms=100,
    )
    fake = _RecordingTransport()
    controller = DeviceController(
        config=cfg,
        transport_factory=lambda _port: fake,
        simulate=False,
        wavelength_settle_s=0.25,
    )

    try:
        controller.connect_device("COM6")
        assert _wait_until(lambda: b"n" in fake.written, timeout=2.0)

        controller.toggle_wavelength()
        assert _wait_until(lambda: b"1" in fake.written, timeout=1.5)
        idx_x = fake.written.index(b"1")

        # Mientras dure la pausa no debe enviar b"n".
        time.sleep(0.12)
        assert fake.written[idx_x + 1 :] == []

        # Al vencer la ventana de asentamiento, el polling se reanuda solo.
        assert _wait_until(lambda: b"n" in fake.written[idx_x + 1 :], timeout=1.5)
    finally:
        controller.disconnect_device()


def test_manual_mode_wavelength_change_triggers_single_fresh_reading_and_tx_signal() -> None:
    _get_app()
    cfg = AppConfig(
        poll_enabled=False,
        poll_interval_ms=2000,
        reconnect_interval_ms=100,
    )
    controller = DeviceController(config=cfg, simulate=True)

    states: list[ConnectionState] = []
    wavelengths: list[float] = []
    readings: list[Reading] = []
    sent_cmds: list[str] = []
    controller.state_changed.connect(lambda st, _msg: states.append(st))
    controller.wavelength_changed.connect(wavelengths.append)
    controller.reading_received.connect(readings.append)
    controller.command_sent.connect(sent_cmds.append)

    try:
        controller.connect_device("SIM")
        assert _wait_until(lambda: ConnectionState.CONNECTED in states, timeout=2.0)

        # En modo manual no debe haber lecturas automáticas antes de pedirlas.
        time.sleep(0.15)
        assert readings == []

        # Al cambiar longitud de onda, envía "1", confirma 882.60 y dispara 1 lectura fresca.
        controller.toggle_wavelength()
        assert _wait_until(lambda: len(wavelengths) >= 1, timeout=2.0)
        assert wavelengths[0] == pytest.approx(882.60)
        assert _wait_until(lambda: len(readings) >= 1, timeout=2.0)
        assert readings[-1].wavelength_nm == pytest.approx(882.60)
        assert "1" in sent_cmds
        assert "n" in sent_cmds
    finally:
        controller.disconnect_device()
