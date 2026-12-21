"""Pruebas unitarias para SimulatorTransport."""

from __future__ import annotations

import threading
import time

import pytest

from sugarlab.simulator import SimulatorTransport
from sugarlab.transport import TransportError


def _parse_semicolon_reading(line: str) -> list[str]:
    parts = [part.strip() for part in line.split(";")]
    # Último elemento vacío por el ';' final
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def test_open_close_is_open_and_reopen() -> None:
    sim = SimulatorTransport(seed=42)
    assert not sim.is_open

    sim.open()
    assert sim.is_open

    # Cierre idempotente
    sim.close()
    assert not sim.is_open
    sim.close()
    assert not sim.is_open

    # Reapertura limpia no conserva sentinela de cierre
    sim.open()
    assert sim.is_open
    sim.write(b"n")
    line = sim.readline(timeout=0.5)
    assert line is not None
    assert ";" in line
    sim.close()


def test_write_when_closed_raises_error() -> None:
    sim = SimulatorTransport()
    with pytest.raises((TransportError, OSError)):
        sim.write(b"n")

    sim.open()
    sim.close()
    with pytest.raises((TransportError, OSError)):
        sim.write(b"x")


def test_readline_timeout_and_closed() -> None:
    sim = SimulatorTransport()
    assert sim.readline(timeout=0.05) is None

    sim.open()
    start = time.monotonic()
    assert sim.readline(timeout=0.08) is None
    elapsed = time.monotonic() - start
    assert elapsed >= 0.05
    sim.close()


def test_cmd_read_format_and_ranges() -> None:
    sim = SimulatorTransport(seed=123)
    sim.open()
    try:
        sim.write(b"n\r\n")
        line = sim.readline(timeout=0.5)
        assert line is not None
        assert line.endswith(";")

        parts = _parse_semicolon_reading(line)
        assert len(parts) == 7

        timestamp, sugar_s, angle_s, temp_s, tube_s, wl_s, abs_s = parts
        assert "." in timestamp and ":" in timestamp

        sugar_z = float(sugar_s)
        angle_deg = float(angle_s)
        temp_c = float(temp_s)
        tube_mm = float(tube_s)
        wavelength_nm = float(wl_s)
        absorbance = float(abs_s)

        assert 10.00 <= sugar_z <= 20.00
        assert abs(angle_deg - round(sugar_z * 0.3462, 3)) < 0.002
        assert 22.00 <= temp_c <= 25.00
        assert tube_mm == pytest.approx(200.0)
        assert wavelength_nm == pytest.approx(589.44)
        assert 0.00 <= absorbance <= 0.50
    finally:
        sim.close()


def test_cmd_read_alt_and_plain_print() -> None:
    protocol = pytest.importorskip("sugarlab.protocol")
    from sugarlab.models import Reading

    sim = SimulatorTransport(seed=321)
    sim.open()
    try:
        sim.write(b"a")
        delim_line = sim.readline(timeout=0.5)
        assert delim_line is not None
        assert ";" in delim_line
        parsed_delim = protocol.parse_line(delim_line)
        assert isinstance(parsed_delim, Reading)

        sim.write(b"p")
        plain_line = sim.readline(timeout=0.5)
        assert plain_line is not None
        assert ";" not in plain_line
        parsed_plain = protocol.parse_line(plain_line)
        assert isinstance(parsed_plain, Reading)
        assert 10.00 <= parsed_plain.sugar_z <= 20.00
        assert 22.00 <= parsed_plain.temp_c <= 25.00
        assert parsed_plain.wavelength_nm == pytest.approx(589.44)
    finally:
        sim.close()


def test_cmd_wavelength_toggles() -> None:
    sim = SimulatorTransport(seed=7)
    sim.open()
    try:
        sim.write(b"x")
        assert sim.readline(timeout=0.5) == "882.60"

        sim.write(b"n")
        reading_nir = sim.readline(timeout=0.5)
        assert reading_nir is not None
        assert "882.60" in reading_nir

        sim.write(b"x\r")
        assert sim.readline(timeout=0.5) == "589.44"

        sim.write(b"n")
        reading_vis = sim.readline(timeout=0.5)
        assert reading_vis is not None
        assert "589.44" in reading_vis
    finally:
        sim.close()


def test_cmd_reset_zeroes_values() -> None:
    sim = SimulatorTransport(seed=99)
    sim.open()
    try:
        sim.write(b"n")
        assert sim.readline(timeout=0.5) is not None

        sim.write(b"0")
        line = sim.readline(timeout=0.5)
        assert line is not None

        parts = _parse_semicolon_reading(line)
        assert len(parts) == 7
        assert float(parts[1]) == pytest.approx(0.0)
        assert float(parts[2]) == pytest.approx(0.0)
        assert float(parts[6]) == pytest.approx(0.0)
    finally:
        sim.close()


def test_inject_line_strips_crlf() -> None:
    sim = SimulatorTransport()
    sim.open()
    try:
        sim.inject_line("589.44\r\n")
        assert sim.readline(timeout=0.5) == "589.44"
    finally:
        sim.close()


def test_thread_safety_concurrent_reads_and_writes() -> None:
    sim = SimulatorTransport(seed=2026)
    sim.open()
    num_threads = 6
    writes_per_thread = 15
    total = num_threads * writes_per_thread
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for _ in range(writes_per_thread):
                sim.write(b"n")
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(num_threads)]
    for t in threads:
        t.start()

    lines: list[str] = []
    deadline = time.monotonic() + 3.0
    try:
        while len(lines) < total and time.monotonic() < deadline:
            line = sim.readline(timeout=0.1)
            if line is not None:
                lines.append(line)
    finally:
        for t in threads:
            t.join(timeout=2.0)
        sim.close()

    assert not errors
    assert len(lines) == total


def test_simulated_lines_parse_with_protocol() -> None:
    protocol = pytest.importorskip("sugarlab.protocol")
    from sugarlab.models import Reading, WavelengthEvent

    sim = SimulatorTransport(seed=5)
    sim.open()
    try:
        sim.write(b"n")
        reading_line = sim.readline(timeout=0.5)
        assert reading_line is not None
        parsed_reading = protocol.parse_line(reading_line)
        assert isinstance(parsed_reading, Reading)
        assert 10.0 <= parsed_reading.sugar_z <= 20.0
        assert parsed_reading.wavelength_nm == pytest.approx(589.44)

        sim.write(b"x")
        wl_line = sim.readline(timeout=0.5)
        assert wl_line is not None
        parsed_wl = protocol.parse_line(wl_line)
        assert isinstance(parsed_wl, WavelengthEvent)
        assert parsed_wl.wavelength_nm == pytest.approx(882.60)
    finally:
        sim.close()
