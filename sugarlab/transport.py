"""Transporte serial basado en pyserial para SugarLab MVP."""

from __future__ import annotations

import threading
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

    def open(self) -> None:
        """Abre el puerto serial o lanza :class:`TransportError` en español."""
        with self._lock:
            if self._serial is not None and self._serial.is_open:
                return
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

    def close(self) -> None:
        """Cierra el puerto serial de forma segura e idempotente."""
        with self._lock:
            ser = self._serial
            self._serial = None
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
        except (serial.SerialException, OSError) as exc:
            raise TransportError(
                f"Error al escribir en el puerto {self._port}: {exc}"
            ) from exc

    def readline(self, timeout: float = 0.5) -> Optional[str]:
        """Lee una línea decodificada sin ``\\r\\n`` finales, o ``None`` por timeout."""
        with self._lock:
            ser = self._serial
        if ser is None or not ser.is_open:
            raise TransportError(f"El puerto {self._port} no está abierto.")
        try:
            if ser.timeout != timeout:
                ser.timeout = timeout
            raw = ser.readline()
        except (serial.SerialException, OSError) as exc:
            raise TransportError(
                f"Error al leer del puerto {self._port}: {exc}"
            ) from exc
        if not raw:
            return None
        return raw.decode("utf-8", errors="replace").rstrip("\r\n")


def list_ports() -> list[str]:
    """Devuelve los nombres de puertos seriales disponibles ordenados."""
    try:
        ports = serial_list_ports.comports()
        return sorted(port.device for port in ports if port.device)
    except Exception:
        return []
