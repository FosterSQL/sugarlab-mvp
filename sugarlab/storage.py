"""Almacenamiento append-only en CSV y bitácora cruda para SugarLab MVP."""

from __future__ import annotations

import csv
import hashlib
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from sugarlab.models import CapturedMeasurement, Reading

CSV_COLUMNS: tuple[str, ...] = (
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
)


def compute_sha256(reading: Reading) -> str:
    """Calcula un hash SHA-256 determinista sobre la trama cruda y los campos principales."""
    payload = {
        "raw": reading.raw,
        "device_timestamp": reading.device_timestamp,
        "sugar_z": reading.sugar_z,
        "angle_deg": reading.angle_deg,
        "temp_c": reading.temp_c,
        "temp_is_default": reading.temp_is_default,
        "tube_mm": reading.tube_mm,
        "tube_is_default": reading.tube_is_default,
        "wavelength_nm": reading.wavelength_nm,
        "absorbance": reading.absorbance,
    }
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _parse_bool(value: str) -> bool:
    """Convierte un valor textual CSV ('True'/'False') a booleano."""
    normalized = value.strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValueError(f"Valor booleano inválido en CSV: {value!r}")


def _parse_optional_float(value: str) -> Optional[float]:
    """Convierte un campo numérico opcional; cadena vacía equivale a None."""
    stripped = value.strip()
    if not stripped:
        return None
    return float(stripped)


def _detect_csv_delimiter(csv_path: Path, default: str = ",") -> str:
    """Detecta el delimitador (',' o ';') a partir del encabezado de un CSV existente."""
    fallback = default if default else ","
    if not csv_path.exists():
        return fallback
    try:
        if csv_path.stat().st_size == 0:
            return fallback
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            header_line = handle.readline()
    except OSError:
        return fallback

    if not header_line:
        return fallback
    comma_count = header_line.count(",")
    semicolon_count = header_line.count(";")
    if semicolon_count > comma_count and semicolon_count > 0:
        return ";"
    if comma_count > semicolon_count and comma_count > 0:
        return ","
    return fallback


class MeasurementStore:
    """Gestiona la persistencia diaria append-only de mediciones y tramas crudas."""

    def __init__(self, save_dir: Path | str, delimiter: str = ",") -> None:
        self._lock = threading.Lock()
        self._save_dir = Path(save_dir)
        self._delimiter = delimiter if delimiter else ","
        self._save_dir.mkdir(parents=True, exist_ok=True)

    @property
    def delimiter(self) -> str:
        """Delimitador por defecto usado al crear nuevos archivos CSV."""
        return self._delimiter

    @property
    def save_dir(self) -> Path:
        """Carpeta actual donde se guardan los archivos CSV y LOG."""
        return self._save_dir

    def set_save_dir(self, path: Path | str) -> None:
        """Cambia la carpeta de almacenamiento y la crea si no existe."""
        new_dir = Path(path)
        new_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._save_dir = new_dir

    def _csv_path_for(self, dt: datetime) -> Path:
        return self._save_dir / f"mediciones_{dt.strftime('%Y-%m-%d')}.csv"

    def _raw_log_path_for(self, dt: datetime) -> Path:
        return self._save_dir / f"raw_{dt.strftime('%Y-%m-%d')}.log"

    def save(self, reading: Reading, title: str, description: str) -> CapturedMeasurement:
        """Guarda una captura en modo append-only dentro del CSV del día actual."""
        saved_at = datetime.now()
        measurement_id = saved_at.strftime("%Y%m%d_%H%M%S_%f")
        sha256 = compute_sha256(reading)

        row = (
            measurement_id,
            saved_at.isoformat(),
            reading.device_timestamp,
            reading.sugar_z,
            reading.angle_deg,
            reading.temp_c,
            reading.temp_is_default,
            "" if reading.tube_mm is None else reading.tube_mm,
            reading.tube_is_default,
            reading.wavelength_nm,
            reading.absorbance,
            title,
            description,
            reading.raw,
            sha256,
        )

        with self._lock:
            self._save_dir.mkdir(parents=True, exist_ok=True)
            csv_path = self._csv_path_for(saved_at)
            write_header = not csv_path.exists() or csv_path.stat().st_size == 0

            if write_header:
                # Escribir BOM UTF-8 únicamente al crear o inicializar un archivo vacío.
                with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle, delimiter=self._delimiter, lineterminator="\n")
                    writer.writerow(CSV_COLUMNS)
                    writer.writerow(row)
            else:
                # Usar utf-8 sin BOM al anexar y respetar el delimitador del archivo existente.
                existing_delimiter = _detect_csv_delimiter(csv_path, self._delimiter)
                with csv_path.open("a", encoding="utf-8", newline="") as handle:
                    writer = csv.writer(handle, delimiter=existing_delimiter, lineterminator="\n")
                    writer.writerow(row)

        return CapturedMeasurement(
            id=measurement_id,
            reading=reading,
            title=title,
            description=description,
            saved_at=saved_at,
            sha256=sha256,
        )

    def log_raw(self, line: str) -> None:
        """Anexa una trama cruda a la bitácora diaria en UTF-8."""
        entry = line if line.endswith("\n") else f"{line}\n"
        with self._lock:
            self._save_dir.mkdir(parents=True, exist_ok=True)
            log_path = self._raw_log_path_for(datetime.now())
            with log_path.open("a", encoding="utf-8", newline="") as handle:
                handle.write(entry)

    def load_today(self) -> List[CapturedMeasurement]:
        """Carga las capturas registradas en el archivo CSV del día actual."""
        with self._lock:
            csv_path = self._csv_path_for(datetime.now())
            if not csv_path.exists() or csv_path.stat().st_size == 0:
                return []
            detected_delimiter = _detect_csv_delimiter(csv_path, self._delimiter)
            with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle, delimiter=detected_delimiter)
                rows = list(reader)

        measurements: List[CapturedMeasurement] = []
        for row in rows:
            saved_at = datetime.fromisoformat(row["saved_at"])
            reading = Reading(
                device_timestamp=row["device_timestamp"],
                sugar_z=float(row["sugar_z"]),
                angle_deg=float(row["angle_deg"]),
                temp_c=float(row["temp_c"]),
                temp_is_default=_parse_bool(row["temp_is_default"]),
                tube_mm=_parse_optional_float(row["tube_mm"]),
                tube_is_default=_parse_bool(row["tube_is_default"]),
                wavelength_nm=float(row["wavelength_nm"]),
                absorbance=float(row["absorbance"]),
                raw=row["raw"],
                received_at=saved_at,
            )
            measurements.append(
                CapturedMeasurement(
                    id=row["id"],
                    reading=reading,
                    title=row["title"],
                    description=row["description"],
                    saved_at=saved_at,
                    sha256=row["sha256"],
                )
            )
        return measurements
