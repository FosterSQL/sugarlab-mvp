"""Pruebas unitarias para el parser del protocolo del polarímetro."""

from __future__ import annotations

import math

import pytest

from sugarlab.models import Reading, StatsLine, UnknownLine, WavelengthEvent
from sugarlab.protocol import parse_line


def test_parse_semicolon_reading_basic() -> None:
    raw = "11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.device_timestamp == "11.12.2026 15:59"
    assert result.sugar_z == 0.0
    assert result.angle_deg == 0.0
    assert result.temp_c == 23.53
    assert result.temp_is_default is False
    assert result.tube_mm == 200.0
    assert result.tube_is_default is False
    assert result.wavelength_nm == 589.44
    assert result.absorbance == 0.0
    assert result.raw == raw


def test_parse_semicolon_reading_defaults_and_negative_zero() -> None:
    raw = "11.12.2026 16:00;  -0.00;  -0.002;  20.00*; 200.0*;589.44;  0.0;"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.device_timestamp == "11.12.2026 16:00"
    assert result.sugar_z == 0.0
    assert math.copysign(1.0, result.sugar_z) > 0
    assert result.angle_deg == -0.002
    assert result.temp_c == 20.0
    assert result.temp_is_default is True
    assert result.tube_mm == 200.0
    assert result.tube_is_default is True
    assert result.wavelength_nm == 589.44
    assert result.absorbance == 0.0
    assert result.raw == raw


def test_parse_whitespace_reading_equivalent() -> None:
    raw = "11.12.2026 15:59    0.00    0.000   23.53  200.0 589.44   0.0"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.device_timestamp == "11.12.2026 15:59"
    assert result.sugar_z == 0.0
    assert result.angle_deg == 0.0
    assert result.temp_c == 23.53
    assert result.temp_is_default is False
    assert result.tube_mm == 200.0
    assert result.tube_is_default is False
    assert result.wavelength_nm == 589.44
    assert result.absorbance == 0.0
    assert result.raw == raw


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("589.44", 589.44),
        ("882.60", 882.60),
        ("  589.44  \r\n", 589.44),
    ],
)
def test_parse_wavelength_event(raw: str, expected: float) -> None:
    result = parse_line(raw)

    assert isinstance(result, WavelengthEvent)
    assert result.wavelength_nm == expected
    assert result.raw == raw.rstrip("\r\n")


@pytest.mark.parametrize("label", ["min", "max", "mean", "stdv"])
def test_parse_stats_line_with_label(label: str) -> None:
    raw = f"0.00   0.000 23.51        0.0               {label}"
    result = parse_line(raw)

    assert isinstance(result, StatsLine)
    assert result.label == label
    assert result.values == [0.0, 0.0, 23.51, 0.0]
    assert result.raw == raw


@pytest.mark.parametrize("label", ["MIN", "MAX", "MEAN", "STDV"])
def test_parse_stats_line_uppercase_label(label: str) -> None:
    raw = f"-0.00   0.001 23.51        -0.0               {label}"
    result = parse_line(raw)

    assert isinstance(result, StatsLine)
    assert result.label == label.lower()
    assert result.values == [0.0, 0.001, 23.51, 0.0]
    assert math.copysign(1.0, result.values[0]) > 0
    assert math.copysign(1.0, result.values[3]) > 0
    assert result.raw == raw


def test_parse_stats_line_dateless_row() -> None:
    raw = "0.00   0.000 23.51 200.0  0.0        589.44"
    result = parse_line(raw)

    assert isinstance(result, StatsLine)
    assert result.label is None
    assert result.values == [0.0, 0.0, 23.51, 200.0, 0.0, 589.44]
    assert result.raw == raw


@pytest.mark.parametrize(
    "raw",
    [
        "Serial port COM6 closed",
        "",
        "   ",
        "### basura ###",
        "nan",
        "inf",
        "12345",
        "min",
        "Serial port min",
        "11.12.2026 15:59; bad; 0.0; 23.53; 200.0; 589.44; 0.0;",
        "11.12.2026 15:59; 0.0; 0.0; 23.53; *; 589.44; 0.0;",
        ";;;;",
    ],
)
def test_parse_unknown_line(raw: str) -> None:
    result = parse_line(raw)

    assert isinstance(result, UnknownLine)
    assert result.raw == raw


def test_parse_attached_fields_and_crlf_and_trailing_semicolons() -> None:
    raw = "11.12.2026 15:59;   1.25;   0.432;  23.53; 200.0;589.44;-0.3;;;\r\n"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.sugar_z == 1.25
    assert result.angle_deg == 0.432
    assert result.temp_c == 23.53
    assert result.tube_mm == 200.0
    assert result.wavelength_nm == 589.44
    assert result.absorbance == -0.3
    assert result.raw == raw.rstrip("\r\n")


def test_parse_reading_with_seconds_and_mixed_crlf() -> None:
    raw = "11.12.2026 15:59:42;  -0.00;   0.010;  20.00*; 100.0;882.60; -0.0;\r\n\r"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.device_timestamp == "11.12.2026 15:59:42"
    assert math.copysign(1.0, result.sugar_z) > 0
    assert math.copysign(1.0, result.absorbance) > 0
    assert result.temp_is_default is True
    assert result.tube_mm == 100.0
    assert result.tube_is_default is False
    assert result.wavelength_nm == 882.60
    assert result.raw == raw.rstrip("\r\n")


def test_parse_reading_asterisk_only_on_tube() -> None:
    raw = "11.12.2026 16:01;   2.50;   0.865;  22.10; 200.0*;589.44;  0.1;"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.temp_c == 22.10
    assert result.temp_is_default is False
    assert result.tube_mm == 200.0
    assert result.tube_is_default is True


def test_parse_reading_empty_tube_in_semicolon_format() -> None:
    raw = "11.12.2026 16:02;   0.50;   0.173;  23.40;  ;589.44;  0.2;"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.tube_mm is None
    assert result.tube_is_default is False
    assert result.wavelength_nm == 589.44
    assert result.absorbance == 0.2


def test_parse_non_string_inputs_do_not_raise() -> None:
    assert parse_line(None) == UnknownLine(raw="")  # type: ignore[arg-type]

    res_int = parse_line(12345)  # type: ignore[arg-type]
    assert isinstance(res_int, UnknownLine)
    assert res_int.raw == "12345"

    res_bytes = parse_line(b"589.44\r\n")  # type: ignore[arg-type]
    assert isinstance(res_bytes, UnknownLine)
    assert res_bytes.raw == "b'589.44\\r\\n'"

    res_list = parse_line(["a", "b"])  # type: ignore[arg-type]
    assert isinstance(res_list, UnknownLine)


def test_parse_reading_accepts_single_digit_day_month_hour() -> None:
    raw = "2.12.2026 8:14   -0.03  -0.010   21.40  200.0 589.44 -0.5"
    result = parse_line(raw)

    assert isinstance(result, Reading)
    assert result.device_timestamp == "2.12.2026 8:14"
    assert result.sugar_z == -0.03
    assert result.angle_deg == -0.010
    assert result.temp_c == 21.40
    assert result.tube_mm == 200.0
    assert result.wavelength_nm == 589.44
    assert result.absorbance == -0.5
