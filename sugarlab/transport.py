"""Transporte serial basado en pyserial para SugarLab MVP."""

from __future__ import annotations

import threading
import time
from typing import Optional

import serial
from serial.tools import list_ports as serial_list_ports

from sugarlab.models import Transport


class TransportError(OSError):
    """Error de transporte serial con mensaje claro para el usuario."""


class SerialTransport(Transport):
    """Implementación de :class:`Transport` usando un puerto serial real."""

    def __init__(
        self,
        port: str,
        baudrate: int = 9600,
        bytesize: int = 8,
        parity: str = "N",
        stopbits: float = 1,
        xonxoff: bool = False,
        rtscts: bool = False,
    ) -> None:
        self._port = port
        self._baudrate = baudrate
        self._bytesize = bytesize
        self._parity = parity
        self._stopbits = stopbits
        self._xonxoff = xonxoff
        self._rtscts = rtscts
        self._lock = threading.Lock()
        self._serial: Optional[serial.Serial] = None
        self._rx_buffer = bytearray()
        self._max_buffer_bytes = 4096

    def open(self) -> None:
        """Abre el puerto serial o lanza :class:`TransportError` en español."""
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                return
            self._rx_buffer.clear()
            try:
                self._serial = serial.Serial(
                    port=self._port,
                    baudrate=self._baudrate,
                    bytesize=self._bytesize,
                    parity=self._parity,
                    stopbits=self._stopbits,
                    xonxoff=self._xonxoff,
                    rtscts=self._rtscts,
                    timeout=0.5,
                    write_timeout=1.0,
                )
            except (serial.SerialException, OSError) as exc:
                self._serial = None
                raise TransportError(
                    f"No se pudo abrir el puerto {self._port}. "
                    "Verifique que el puerto exista y no esté ocupado por otro programa "
                    f"(p. ej. Hercules o Aquisys2). Detalle: {exc}"
                ) from exc
            try:
                self._serial.reset_input_buffer()
            except (serial.SerialException, OSError):
                pass

    def close(self) -> None:
        """Cierra el puerto serial de forma segura e idempotente."""
        with self._lock:
            ser = self._serial
            self._serial = None
            self._rx_buffer.clear()
        if ser is not None:
            try:
                if ser.is_open:
                    ser.close()
            except (serial.SerialException, OSError):
                pass

    @property
    def is_open(self) -> bool:
        """Devuelve ``True`` si el puerto serial está abierto."""
        with self._lock:
            return bool(self._serial is not None and self._serial.is_open)

    def write(self, data: bytes) -> None:
        """Envía bytes crudos al puerto serial."""
        with self._lock:
            ser = self._serial
        if ser is None or not ser.is_open:
            raise TransportError(f"El puerto {self._port} no está abierto.")
        try:
            ser.write(data)
            ser.flush()
        except (serial.SerialException, OSError) as exc:
            raise TransportError(
                f"Error al escribir en el puerto {self._port}: {exc}"
            ) from exc

    def _pop_complete_line(self, *, allow_trailing_cr: bool = False) -> Optional[str]:
        """Extrae una línea completa de ``_rx_buffer`` si existe (requiere ``self._lock``)."""
        buf = self._rx_buffer
        if not buf:
            return None

        lf_idx = buf.find(b"\n")
        cr_idx = buf.find(b"\r")

        if cr_idx != -1 and (lf_idx == -1 or cr_idx < lf_idx):
            if cr_idx + 1 < len(buf) and buf[cr_idx + 1] == 0x0A:
                raw_line = bytes(buf[: cr_idx + 2])
                del buf[: cr_idx + 2]
                return raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            if cr_idx + 1 < len(buf):
                raw_line = bytes(buf[: cr_idx + 1])
                del buf[: cr_idx + 1]
                return raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            if allow_trailing_cr:
                raw_line = bytes(buf[: cr_idx + 1])
                del buf[: cr_idx + 1]
                return raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            return None

        if lf_idx != -1:
            raw_line = bytes(buf[: lf_idx + 1])
            del buf[: lf_idx + 1]
            return raw_line.decode("utf-8", errors="replace").rstrip("\r\n")

        if len(buf) > self._max_buffer_bytes:
            raw_line = bytes(buf)
            buf.clear()
            return raw_line.decode("utf-8", errors="replace").rstrip("\r\n")

        return None

    def readline(self, timeout: float = 0.5) -> Optional[str]:
        """Acumula bytes y devuelve una línea completa sin ``\\r\\n`` finales, o ``None``."""
        with self._lock:
            ser = self._serial
            if ser is None or not ser.is_open:
                raise TransportError(f"El puerto {self._port} no está abierto.")
            ready = self._pop_complete_line(allow_trailing_cr=False)
            if ready is not None:
                return ready

        deadline = time.monotonic() + max(0.0, timeout)
        cr_deadline: Optional[float] = None
        first_pass = True

        while True:
            with self._lock:
                ser = self._serial
                if ser is None or not ser.is_open:
                    return None
                ready = self._pop_complete_line(allow_trailing_cr=False)
                if ready is not None:
                    return ready
                has_trailing_cr = bool(self._rx_buffer) and self._rx_buffer[-1] == 0x0D

            now = time.monotonic()
            if has_trailing_cr:
                if cr_deadline is None:
                    cr_deadline = now + 0.03
                if now >= cr_deadline:
                    with self._lock:
                        return self._pop_complete_line(allow_trailing_cr=True)
                step_timeout = min(0.03, max(0.0, cr_deadline - now))
            else:
                cr_deadline = None
                remaining = deadline - now
                if remaining <= 0 and not first_pass:
                    return None
                step_timeout = min(0.05, max(0.0, remaining))

            first_pass = False
            try:
                if ser.timeout != step_timeout:
                    ser.timeout = step_timeout
                waiting = getattr(ser, "in_waiting", 0)
                read_size = (
                    max(1, int(waiting))
                    if isinstance(waiting, int) and waiting > 0
                    else 1
                )
                chunk = ser.read(read_size)
            except (serial.SerialException, OSError) as exc:
                raise TransportError(
                    f"Error al leer del puerto {self._port}: {exc}"
                ) from exc

            if chunk:
                with self._lock:
                    if self._serial is None:
                        return None
                    self._rx_buffer.extend(chunk)
                    ready = self._pop_complete_line(allow_trailing_cr=False)
                    if ready is not None:
                        return ready
                    if self._rx_buffer and self._rx_buffer[-1] == 0x0D:
                        if cr_deadline is None:
                            cr_deadline = time.monotonic() + 0.03
                    else:
                        cr_deadline = None
            else:
                now_after = time.monotonic()
                if cr_deadline is not None:
                    if now_after >= cr_deadline:
                        with self._lock:
                            return self._pop_complete_line(allow_trailing_cr=True)
                    time.sleep(min(0.005, max(0.0, cr_deadline - now_after)))
                else:
                    if now_after >= deadline:
                        return None
                    time.sleep(min(0.005, max(0.0, deadline - now_after)))


def list_ports() -> list[str]:
    """Devuelve los nombres de puertos seriales disponibles ordenados."""
    try:
        ports = serial_list_ports.comports()
        return sorted(port.device for port in ports if port.device)
    except Exception:
        return []
