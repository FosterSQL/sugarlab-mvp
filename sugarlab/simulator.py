"""Simulador thread-safe del polarímetro para desarrollo y pruebas."""

from __future__ import annotations

import queue
import random
import threading
from datetime import datetime
from typing import Optional

from sugarlab.models import Transport
from sugarlab.transport import TransportError

WAVELENGTH_YELLOW_NM = 589.44
WAVELENGTH_NIR_NM = 882.60
ANGLE_PER_SUGAR_Z = 0.3462
DEFAULT_TUBE_MM = 200.0


class SimulatorTransport(Transport):
    """Transporte simulado que responde a comandos básicos del polarímetro."""

    def __init__(
        self,
        cmd_wavelength: str = "x",
        cmd_read: Optional[str] = "n",
        cmd_read_alt: Optional[str] = "a",
        cmd_print_plain: Optional[str] = "p",
        cmd_reset: Optional[str] = "0",
        seed: Optional[int] = None,
    ) -> None:
        self._cmd_wavelength = cmd_wavelength
        self._cmd_read = cmd_read
        self._cmd_read_alt = cmd_read_alt
        self._cmd_print_plain = cmd_print_plain
        self._cmd_reset = cmd_reset
        self._rng = random.Random(seed)
        self._lock = threading.Lock()
        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self._open = False

        self._wavelength_nm = WAVELENGTH_YELLOW_NM
        self._sugar_z = 0.0
        self._angle_deg = 0.0
        self._temp_c = 23.50
        self._absorbance = 0.0

    def open(self) -> None:
        """Abre el simulador y limpia cualquier señal de cierre previa."""
        with self._lock:
            self._open = True
            pending: list[str] = []
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                if item is not None:
                    pending.append(item)
            for item in pending:
                self._queue.put(item)

    def close(self) -> None:
        """Cierra el simulador de forma segura e idempotente."""
        with self._lock:
            if not self._open:
                return
            self._open = False
        self._queue.put(None)

    @property
    def is_open(self) -> bool:
        """Indica si el simulador está abierto."""
        with self._lock:
            return self._open

    def inject_line(self, line: str) -> None:
        """Encola una línea cruda (sin ``\\r\\n`` finales) para pruebas."""
        self._queue.put(line.rstrip("\r\n"))

    def write(self, data: bytes) -> None:
        """Procesa un comando enviado al polarímetro simulado."""
        cmd = data.decode("utf-8", errors="ignore").rstrip("\r\n")
        response: Optional[str] = None

        with self._lock:
            if not self._open:
                raise TransportError("El simulador no está abierto.")

            if (
                (self._cmd_read is not None and cmd == self._cmd_read)
                or (self._cmd_read_alt is not None and cmd == self._cmd_read_alt)
            ):
                self._sugar_z = round(self._rng.uniform(10.00, 20.00), 2)
                self._angle_deg = round(self._sugar_z * ANGLE_PER_SUGAR_Z, 3)
                self._temp_c = round(self._rng.uniform(22.00, 25.00), 2)
                self._absorbance = round(self._rng.uniform(0.00, 0.50), 2)
                response = self._format_reading(
                    sugar_z=self._sugar_z,
                    angle_deg=self._angle_deg,
                    temp_c=self._temp_c,
                    wavelength_nm=self._wavelength_nm,
                    absorbance=self._absorbance,
                )
            elif self._cmd_print_plain is not None and cmd == self._cmd_print_plain:
                self._sugar_z = round(self._rng.uniform(10.00, 20.00), 2)
                self._angle_deg = round(self._sugar_z * ANGLE_PER_SUGAR_Z, 3)
                self._temp_c = round(self._rng.uniform(22.00, 25.00), 2)
                self._absorbance = round(self._rng.uniform(0.00, 0.50), 2)
                response = self._format_plain_reading(
                    sugar_z=self._sugar_z,
                    angle_deg=self._angle_deg,
                    temp_c=self._temp_c,
                    wavelength_nm=self._wavelength_nm,
                    absorbance=self._absorbance,
                )
            elif self._cmd_wavelength is not None and cmd == self._cmd_wavelength:
                self._wavelength_nm = (
                    WAVELENGTH_NIR_NM
                    if self._wavelength_nm == WAVELENGTH_YELLOW_NM
                    else WAVELENGTH_YELLOW_NM
                )
                response = f"{self._wavelength_nm:.2f}"
            elif self._cmd_reset is not None and cmd == self._cmd_reset:
                self._sugar_z = 0.0
                self._angle_deg = 0.0
                self._absorbance = 0.0
                response = self._format_reading(
                    sugar_z=0.0,
                    angle_deg=0.0,
                    temp_c=self._temp_c,
                    wavelength_nm=self._wavelength_nm,
                    absorbance=0.0,
                )

        if response is not None:
            self._queue.put(response)

    def readline(self, timeout: float = 0.5) -> Optional[str]:
        """Devuelve la siguiente línea encolada o ``None`` si expira o se cierra."""
        if not self.is_open:
            return None
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is None or not self.is_open:
            return None
        return item

    @staticmethod
    def _format_reading(
        sugar_z: float,
        angle_deg: float,
        temp_c: float,
        wavelength_nm: float,
        absorbance: float,
    ) -> str:
        ts = datetime.now().strftime("%d.%m.%Y %H:%M")
        return (
            f"{ts};{sugar_z:7.2f};{angle_deg:8.3f};{temp_c:7.2f};"
            f"{DEFAULT_TUBE_MM:6.1f};{wavelength_nm:6.2f};{absorbance:5.1f};"
        )

    @staticmethod
    def _format_plain_reading(
        sugar_z: float,
        angle_deg: float,
        temp_c: float,
        wavelength_nm: float,
        absorbance: float,
    ) -> str:
        ts = datetime.now().strftime("%d.%m.%Y %H:%M")
        return (
            f"{ts}   {sugar_z:6.2f}   {angle_deg:7.3f}  {temp_c:6.2f} "
            f"{DEFAULT_TUBE_MM:6.1f} {wavelength_nm:6.2f}  {absorbance:4.1f}"
        )
