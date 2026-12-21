"""Shared data models and transport contracts for SugarLab MVP.

This module is owned by the Orchestrator (L0). Other agents must not edit it
directly; request changes via message to the Orchestrator.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional, Union


@dataclass(frozen=True)
class Reading:
    """Single polarimeter measurement parsed from the instrument output."""

    device_timestamp: str
    sugar_z: float
    angle_deg: float
    temp_c: float
    temp_is_default: bool
    tube_mm: Optional[float]
    tube_is_default: bool
    wavelength_nm: float
    absorbance: float
    raw: str
    received_at: datetime = field(default_factory=datetime.now)


@dataclass(frozen=True)
class WavelengthEvent:
    """Confirmation line emitted by the device after toggling wavelength."""

    wavelength_nm: float
    raw: str


@dataclass(frozen=True)
class StatsLine:
    """Summary/statistical line (e.g. min, max, mean, stdv) or dateless row."""

    label: Optional[str]
    values: List[float]
    raw: str


@dataclass(frozen=True)
class UnknownLine:
    """Unrecognized or informational line (never raises an exception)."""

    raw: str


ParsedLine = Union[Reading, WavelengthEvent, StatsLine, UnknownLine]


class ConnectionState(Enum):
    """High-level device connection lifecycle state."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


@dataclass(frozen=True)
class CapturedMeasurement:
    """Immutable captured reading persisted with user metadata and SHA-256."""

    id: str
    reading: Reading
    title: str
    description: str
    saved_at: datetime
    sha256: str


class Transport(ABC):
    """Abstract byte/line transport for serial or simulated devices."""

    @abstractmethod
    def open(self) -> None:
        """Open the underlying connection."""

    @abstractmethod
    def close(self) -> None:
        """Close the underlying connection safely."""

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """Return True if the transport is currently open."""

    @abstractmethod
    def write(self, data: bytes) -> None:
        """Send raw bytes to the device."""

    @abstractmethod
    def readline(self, timeout: float = 0.5) -> Optional[str]:
        """Read a single decoded line, or return None on timeout/no data."""
