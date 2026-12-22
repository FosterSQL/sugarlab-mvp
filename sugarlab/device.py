"""Controlador Qt con hilo dedicado para comunicación con el polarímetro."""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, QThread, Signal, Slot

from sugarlab.config import AppConfig
from sugarlab.models import ConnectionState, ParsedLine, Reading, Transport, WavelengthEvent
from sugarlab.protocol import parse_line
from sugarlab.simulator import SimulatorTransport
from sugarlab.transport import SerialTransport, TransportError


class _DeviceWorker(QObject):
    """Trabajador ejecutado dentro de un :class:`QThread` dedicado."""

    state_changed = Signal(object, str)
    reading_received = Signal(object)
    wavelength_changed = Signal(float)
    raw_line = Signal(str)
    command_sent = Signal(str)
    error = Signal(str)
    finished = Signal()

    def __init__(
        self,
        port: str,
        config: AppConfig,
        cmd_read: Optional[str],
        cmd_print_plain: Optional[str],
        cmd_reset: Optional[str],
        poll_enabled: bool,
        transport_factory: Optional[Callable[[str], Transport]],
        simulate: bool,
        wavelength_settle_s: float = 2.5,
        command_gap_s: float = 0.15,
    ) -> None:
        super().__init__()
        self._port = port
        self._config = config
        self._cmd_wavelength = config.cmd_wavelength
        self._cmd_read = cmd_read
        self._cmd_print_plain = cmd_print_plain
        self._cmd_reset = cmd_reset
        self._line_ending = config.line_ending
        self._poll_interval_s = max(0.01, config.poll_interval_ms / 1000.0)
        self._reconnect_interval_s = max(0.01, config.reconnect_interval_ms / 1000.0)
        self._wavelength_settle_s = max(0.0, wavelength_settle_s)
        self._command_gap_s = max(0.0, command_gap_s)
        self._transport_factory = transport_factory
        self._simulate = simulate

        self._poll_event = threading.Event()
        if poll_enabled:
            self._poll_event.set()
        self._poll_reset_event = threading.Event()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._cmd_queue: queue.Queue[str] = queue.Queue()
        self._transport_lock = threading.Lock()
        self._transport: Optional[Transport] = None

    def set_polling(self, enabled: bool) -> None:
        """Activa o desactiva el polling automático en caliente (thread-safe)."""
        if enabled:
            if not self._poll_event.is_set():
                self._poll_reset_event.set()
            self._poll_event.set()
        else:
            self._poll_event.clear()
            self._poll_reset_event.clear()
        self._wake_event.set()

    def enqueue_command(self, cmd: str) -> None:
        """Encola un comando de forma segura desde cualquier hilo."""
        self._cmd_queue.put(cmd)
        self._wake_event.set()

    def stop(self) -> None:
        """Solicita la detención limpia y desbloquea el transporte actual."""
        self._stop_event.set()
        self._wake_event.set()
        with self._transport_lock:
            transport = self._transport
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass

    def _create_transport(self) -> Transport:
        if self._transport_factory is not None:
            return self._transport_factory(self._port)
        if self._simulate:
            return SimulatorTransport(
                cmd_wavelength=self._cmd_wavelength,
                cmd_read=self._cmd_read,
                cmd_read_alt="a",
                cmd_print_plain=self._cmd_print_plain,
                cmd_reset=self._cmd_reset,
            )
        return SerialTransport(
            port=self._port,
            baudrate=self._config.baudrate,
            bytesize=self._config.bytesize,
            parity=self._config.parity,
            stopbits=self._config.stopbits,
            xonxoff=self._config.xonxoff,
            rtscts=self._config.rtscts,
        )

    def _close_current_transport(self) -> None:
        with self._transport_lock:
            transport = self._transport
            self._transport = None
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass

    def _send_command(self, transport: Transport, cmd: str) -> None:
        payload = f"{cmd}{self._line_ending}".encode("utf-8")
        transport.write(payload)
        self.command_sent.emit(cmd)

    def _handle_line(self, line: str) -> ParsedLine:
        self.raw_line.emit(line)
        parsed = parse_line(line)
        if isinstance(parsed, Reading):
            self.reading_received.emit(parsed)
        elif isinstance(parsed, WavelengthEvent):
            self.wavelength_changed.emit(parsed.wavelength_nm)
        return parsed

    @Slot()
    def run(self) -> None:
        """Bucle principal de conexión, polling, lectura y reconexión."""
        first_attempt = True
        try:
            while not self._stop_event.is_set():
                msg = (
                    f"Conectando a {self._port}..."
                    if first_attempt
                    else f"Reintentando conexión a {self._port}..."
                )
                first_attempt = False
                self.state_changed.emit(ConnectionState.CONNECTING, msg)

                transport: Optional[Transport] = None
                try:
                    transport = self._create_transport()
                    transport.open()
                except (TransportError, OSError) as exc:
                    if transport is not None:
                        try:
                            transport.close()
                        except Exception:
                            pass
                    if self._stop_event.is_set():
                        break
                    error_msg = str(exc) or f"No se pudo conectar a {self._port}."
                    self.state_changed.emit(
                        ConnectionState.ERROR,
                        f"Error al conectar con {self._port}: {error_msg}",
                    )
                    self.error.emit(error_msg)
                    self._stop_event.wait(self._reconnect_interval_s)
                    continue

                with self._transport_lock:
                    if self._stop_event.is_set():
                        try:
                            transport.close()
                        except Exception:
                            pass
                        break
                    self._transport = transport

                self.state_changed.emit(
                    ConnectionState.CONNECTED,
                    f"Conectado a {self._port}.",
                )

                next_poll_at = time.monotonic()
                pending_single_read_at: Optional[float] = None
                lost_connection = False

                try:
                    while not self._stop_event.is_set():
                        self._wake_event.clear()

                        if self._poll_reset_event.is_set():
                            self._poll_reset_event.clear()
                            next_poll_at = time.monotonic()

                        while not self._stop_event.is_set():
                            try:
                                cmd = self._cmd_queue.get_nowait()
                            except queue.Empty:
                                break
                            self._send_command(transport, cmd)
                            now_cmd = time.monotonic()
                            if cmd == self._cmd_wavelength:
                                next_poll_at = max(
                                    next_poll_at, now_cmd + self._wavelength_settle_s
                                )
                                pending_single_read_at = None
                            else:
                                next_poll_at = max(
                                    next_poll_at, now_cmd + self._command_gap_s
                                )

                        if self._stop_event.is_set():
                            break

                        now = time.monotonic()
                        polling_active = self._poll_event.is_set() and self._cmd_read is not None
                        if polling_active and now >= next_poll_at:
                            self._send_command(transport, self._cmd_read)
                            next_poll_at = now + self._poll_interval_s
                            pending_single_read_at = None
                        elif (
                            pending_single_read_at is not None
                            and not polling_active
                            and self._cmd_read is not None
                            and now >= pending_single_read_at
                        ):
                            self._send_command(transport, self._cmd_read)
                            pending_single_read_at = None

                        if polling_active:
                            remaining = max(0.0, next_poll_at - time.monotonic())
                            read_timeout = max(0.02, min(0.1, remaining))
                        elif pending_single_read_at is not None:
                            remaining = max(0.0, pending_single_read_at - time.monotonic())
                            read_timeout = max(0.02, min(0.05, remaining))
                        else:
                            read_timeout = 0.05

                        line = transport.readline(timeout=read_timeout)
                        if line is not None:
                            parsed = self._handle_line(line)
                            if isinstance(parsed, WavelengthEvent):
                                now_wl = time.monotonic()
                                if polling_active:
                                    next_poll_at = min(next_poll_at, now_wl + 0.3)
                                elif self._cmd_read is not None:
                                    pending_single_read_at = now_wl + 0.3
                except (TransportError, OSError) as exc:
                    if not self._stop_event.is_set():
                        lost_connection = True
                        error_msg = str(exc) or f"Se perdió la conexión con {self._port}."
                        self.state_changed.emit(
                            ConnectionState.ERROR,
                            f"Conexión perdida con {self._port}: {error_msg}",
                        )
                        self.error.emit(error_msg)
                finally:
                    self._close_current_transport()

                if lost_connection and not self._stop_event.is_set():
                    self._stop_event.wait(self._reconnect_interval_s)
        finally:
            self._close_current_transport()
            self.state_changed.emit(ConnectionState.DISCONNECTED, "Desconectado.")
            self.finished.emit()
            current_thread = QThread.currentThread()
            if current_thread is not None:
                current_thread.quit()


class DeviceController(QObject):
    """Controlador Qt de alto nivel para el polarímetro real o simulado."""

    state_changed = Signal(object, str)
    reading_received = Signal(object)
    wavelength_changed = Signal(float)
    raw_line = Signal(str)
    command_sent = Signal(str)
    error = Signal(str)

    def __init__(
        self,
        config: AppConfig,
        transport_factory: Optional[Callable[[str], Transport]] = None,
        simulate: bool = False,
        parent: Optional[QObject] = None,
        *,
        wavelength_settle_s: float = 2.5,
        command_gap_s: float = 0.15,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._transport_factory = transport_factory
        self._simulate = simulate
        self._wavelength_settle_s = wavelength_settle_s
        self._command_gap_s = command_gap_s

        self._effective_cmd_read: Optional[str] = (
            config.cmd_read if config.cmd_read is not None else ("n" if simulate else None)
        )
        self._effective_cmd_print_plain: Optional[str] = (
            config.cmd_print_plain
            if config.cmd_print_plain is not None
            else ("p" if simulate else None)
        )
        self._effective_cmd_reset: Optional[str] = (
            config.cmd_reset if config.cmd_reset is not None else ("0" if simulate else None)
        )
        self._poll_enabled: bool = bool(config.poll_enabled)

        self._thread: Optional[QThread] = None
        self._worker: Optional[_DeviceWorker] = None

    @Slot(str)
    def connect_device(self, port: str) -> None:
        """Inicia la conexión en un hilo dedicado."""
        self.disconnect_device()

        thread = QThread()
        worker = _DeviceWorker(
            port=port,
            config=self._config,
            cmd_read=self._effective_cmd_read,
            cmd_print_plain=self._effective_cmd_print_plain,
            cmd_reset=self._effective_cmd_reset,
            poll_enabled=self._poll_enabled,
            transport_factory=self._transport_factory,
            simulate=self._simulate,
            wavelength_settle_s=self._wavelength_settle_s,
            command_gap_s=self._command_gap_s,
        )
        worker.moveToThread(thread)

        worker.state_changed.connect(self.state_changed)
        worker.reading_received.connect(self.reading_received)
        worker.wavelength_changed.connect(self.wavelength_changed)
        worker.raw_line.connect(self.raw_line)
        worker.command_sent.connect(self.command_sent)
        worker.error.connect(self.error)
        worker.finished.connect(thread.quit)
        thread.started.connect(worker.run)

        self._thread = thread
        self._worker = worker
        thread.start()

    @Slot()
    def disconnect_device(self) -> None:
        """Desconecta limpiamente y espera la finalización del hilo."""
        worker = self._worker
        thread = self._thread
        self._worker = None
        self._thread = None

        if worker is not None:
            worker.stop()
        if thread is not None:
            thread.quit()
            thread.wait(5000)
        if worker is not None:
            worker.deleteLater()
        if thread is not None:
            thread.deleteLater()

    @Slot(bool)
    def set_polling(self, enabled: bool) -> None:
        """Activa o desactiva la lectura en vivo automática (polling)."""
        self._poll_enabled = bool(enabled)
        if self._worker is not None:
            self._worker.set_polling(self._poll_enabled)

    @Slot()
    def request_reading(self) -> None:
        """Solicita una lectura con delimitador (``cmd_read``)."""
        if self._effective_cmd_read is None:
            self.error.emit("Configure cmd_read en config.json.")
            return
        if self._worker is None:
            return
        self._worker.enqueue_command(self._effective_cmd_read)

    @Slot()
    def request_plain_print(self) -> None:
        """Solicita una lectura sin delimitador (``cmd_print_plain``)."""
        if self._effective_cmd_print_plain is None:
            self.error.emit("Configure cmd_print_plain en config.json.")
            return
        if self._worker is None:
            return
        self._worker.enqueue_command(self._effective_cmd_print_plain)

    @Slot()
    def toggle_wavelength(self) -> None:
        """Envía el comando para alternar longitud de onda (589.44 ↔ 882.60)."""
        if self._worker is None:
            return
        self._worker.enqueue_command(self._config.cmd_wavelength)

    @Slot(result=bool)
    def send_reset(self) -> bool:
        """Envía el comando de reset si está configurado; en caso contrario avisa."""
        if self._effective_cmd_reset is None:
            self.error.emit("Configure cmd_reset en config.json antes de usar Reset.")
            return False
        if self._worker is None:
            self.error.emit("No hay ningún dispositivo conectado.")
            return False
        self._worker.enqueue_command(self._effective_cmd_reset)
        return True
