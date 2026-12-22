"""Parser del protocolo de salida del polarímetro para SugarLab MVP.

Convierte líneas crudas recibidas por puerto serial o simulador en modelos
tipados (`Reading`, `WavelengthEvent`, `StatsLine`, `UnknownLine`) sin lanzar
excepciones bajo ninguna entrada.
"""

from __future__ import annotations

import math
import re
from typing import List, Optional, Tuple

from sugarlab.models import (
    ParsedLine,
    Reading,
    StatsLine,
    UnknownLine,
    WavelengthEvent,
)

_FLOAT_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_POSITIVE_DECIMAL_RE = re.compile(r"^\d+(?:\.\d+)?$")
_TIMESTAMP_PATTERN = (
    r"(?:\d{1,2}[./]\d{1,2}[./]\d{4}\s+\d{1,2}:\d{2}(?::\d{2})?"
    r"|\d{4}-\d{1,2}-\d{1,2}[T\s]\d{1,2}:\d{2}(?::\d{2})?)"
)
_TIMESTAMP_FULL_RE = re.compile(rf"^{_TIMESTAMP_PATTERN}$")
_TIMESTAMP_PREFIX_RE = re.compile(rf"^({_TIMESTAMP_PATTERN})\s+(.+)$")

_STATS_LABELS = frozenset({"min", "max", "mean", "stdv"})
_MIN_WAVELENGTH_NM = 200.0
_MAX_WAVELENGTH_NM = 2000.0


def _normalize_zero(value: float) -> float:
    """Convierte ``-0.0`` a ``0.0`` para evitar signos negativos en cero."""
    return 0.0 if value == 0.0 else value


def _parse_float(token: str) -> Optional[float]:
    """Convierte un token numérico finito a float, normalizando ``-0.0``."""
    text = token.strip()
    if not text or not _FLOAT_RE.fullmatch(text):
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return _normalize_zero(value)


def _parse_flagged_float(token: str) -> Optional[Tuple[float, bool]]:
    """Convierte un número con asterisco opcional (p. ej. ``20.00*``)."""
    text = token.strip()
    if not text:
        return None
    is_default = text.endswith("*")
    if is_default:
        text = text[:-1].strip()
    value = _parse_float(text)
    if value is None:
        return None
    return value, is_default


def _parse_reading_fields(
    timestamp: str,
    fields: List[str],
    raw: str,
    *,
    allow_empty_tube: bool,
) -> Optional[Reading]:
    """Construye un ``Reading`` a partir de la marca de tiempo y 6 campos."""
    if len(fields) != 6:
        return None

    sugar_z = _parse_float(fields[0])
    angle_deg = _parse_float(fields[1])
    temp_parsed = _parse_flagged_float(fields[2])
    wavelength_nm = _parse_float(fields[4])
    absorbance = _parse_float(fields[5])

    if (
        sugar_z is None
        or angle_deg is None
        or temp_parsed is None
        or wavelength_nm is None
        or absorbance is None
    ):
        return None

    tube_token = fields[3].strip()
    if not tube_token:
        if not allow_empty_tube:
            return None
        tube_mm: Optional[float] = None
        tube_is_default = False
    else:
        tube_parsed = _parse_flagged_float(tube_token)
        if tube_parsed is None:
            return None
        tube_mm, tube_is_default = tube_parsed

    temp_c, temp_is_default = temp_parsed
    return Reading(
        device_timestamp=timestamp,
        sugar_z=sugar_z,
        angle_deg=angle_deg,
        temp_c=temp_c,
        temp_is_default=temp_is_default,
        tube_mm=tube_mm,
        tube_is_default=tube_is_default,
        wavelength_nm=wavelength_nm,
        absorbance=absorbance,
        raw=raw,
    )


def _parse_semicolon_reading(stripped: str, raw: str) -> Optional[Reading]:
    """Intenta parsear una lectura separada por punto y coma (``;``)."""
    parts = [part.strip() for part in stripped.split(";")]
    while parts and parts[-1] == "":
        parts.pop()
    while parts and parts[0] == "":
        parts.pop(0)
    if len(parts) != 7:
        return None

    timestamp = parts[0]
    if not _TIMESTAMP_FULL_RE.fullmatch(timestamp):
        return None

    return _parse_reading_fields(timestamp, parts[1:], raw, allow_empty_tube=True)


def _parse_whitespace_reading(stripped: str, raw: str) -> Optional[Reading]:
    """Intenta parsear una lectura separada por espacios."""
    match = _TIMESTAMP_PREFIX_RE.fullmatch(stripped)
    if not match:
        return None
    timestamp = match.group(1).strip()
    value_tokens = match.group(2).split()
    return _parse_reading_fields(timestamp, value_tokens, raw, allow_empty_tube=False)


def _parse_wavelength_event(stripped: str, raw: str) -> Optional[WavelengthEvent]:
    """Intenta parsear una confirmación de longitud de onda aislada."""
    candidate = stripped.rstrip(";").strip()
    if not candidate or ";" in candidate:
        return None
    if not _POSITIVE_DECIMAL_RE.fullmatch(candidate):
        return None
    value = _parse_float(candidate)
    if value is None:
        return None
    if not (_MIN_WAVELENGTH_NM <= value <= _MAX_WAVELENGTH_NM):
        return None
    return WavelengthEvent(wavelength_nm=value, raw=raw)


def _parse_stats_line(stripped: str, raw: str) -> Optional[StatsLine]:
    """Intenta parsear una línea estadística (min/max/mean/stdv) o fila sin fecha."""
    if ";" in stripped:
        tokens = [part.strip() for part in stripped.split(";") if part.strip()]
    else:
        tokens = stripped.split()

    if len(tokens) < 2:
        return None

    last_lower = tokens[-1].lower()
    if last_lower in _STATS_LABELS:
        value_tokens = tokens[:-1]
        label: Optional[str] = last_lower
    else:
        value_tokens = tokens
        label = None

    if not value_tokens:
        return None

    values: List[float] = []
    for token in value_tokens:
        parsed = _parse_flagged_float(token)
        if parsed is None:
            return None
        values.append(parsed[0])

    return StatsLine(label=label, values=values, raw=raw)


def parse_line(raw: str) -> ParsedLine:
    """Parsea una línea cruda del polarímetro en un objeto ``ParsedLine``.

    Nunca lanza excepciones: cualquier entrada vacía, no textual o malformada
    se devuelve como ``UnknownLine``. Preserva ``raw`` sin ``\\r\\n`` finales.
    """
    clean_raw = ""
    try:
        if raw is None:
            return UnknownLine(raw="")
        if not isinstance(raw, str):
            return UnknownLine(raw=str(raw).rstrip("\r\n"))

        clean_raw = raw.rstrip("\r\n")
        stripped = clean_raw.strip()
        if not stripped:
            return UnknownLine(raw=clean_raw)

        if ";" in stripped:
            reading = _parse_semicolon_reading(stripped, clean_raw)
            if reading is not None:
                return reading
        else:
            reading = _parse_whitespace_reading(stripped, clean_raw)
            if reading is not None:
                return reading

        wavelength_event = _parse_wavelength_event(stripped, clean_raw)
        if wavelength_event is not None:
            return wavelength_event

        stats_line = _parse_stats_line(stripped, clean_raw)
        if stats_line is not None:
            return stats_line

        return UnknownLine(raw=clean_raw)
    except Exception:
        return UnknownLine(raw=clean_raw)
