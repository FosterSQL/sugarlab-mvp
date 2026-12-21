"""Pruebas unitarias para config.py y storage.py."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from sugarlab.config import AppConfig, format_save_dir_for_config
from sugarlab.models import Reading
from sugarlab.storage import CSV_COLUMNS, MeasurementStore, compute_sha256

UTF8_BOM = b"\xef\xbb\xbf"


def _make_reading(
    *,
    device_timestamp: str = "11.12.2026 15:59",
    sugar_z: float = 12.34,
    angle_deg: float = 4.27,
    temp_c: float = 23.53,
    temp_is_default: bool = False,
    tube_mm: float | None = 200.0,
    tube_is_default: bool = False,
    wavelength_nm: float = 589.44,
    absorbance: float = 0.0,
    raw: str = "11.12.2026 15:59;  12.34;   4.270;  23.53; 200.0;589.44;  0.0;",
    received_at: datetime | None = None,
) -> Reading:
    return Reading(
        device_timestamp=device_timestamp,
        sugar_z=sugar_z,
        angle_deg=angle_deg,
        temp_c=temp_c,
        temp_is_default=temp_is_default,
        tube_mm=tube_mm,
        tube_is_default=tube_is_default,
        wavelength_nm=wavelength_nm,
        absorbance=absorbance,
        raw=raw,
        received_at=received_at or datetime(2026, 12, 11, 15, 59, 0),
    )


def test_config_load_creates_default_file(tmp_path: Path) -> None:
    cfg_path = tmp_path / "nested" / "config.json"
    assert not cfg_path.exists()

    cfg = AppConfig.load(cfg_path)

    assert cfg_path.exists()
    assert cfg.port == "COM6"
    assert cfg.baudrate == 9600
    assert cfg.bytesize == 8
    assert cfg.parity == "N"
    assert cfg.stopbits == 1
    assert cfg.xonxoff is False
    assert cfg.rtscts is False
    assert cfg.save_dir == "Mediciones"
    assert cfg.resolve_save_dir(tmp_path) == (tmp_path / "Mediciones").resolve()
    assert format_save_dir_for_config(tmp_path / "datos" / "zafra", tmp_path) == "datos/zafra"
    assert cfg.cmd_wavelength == "x"
    assert cfg.cmd_read == "n"
    assert cfg.cmd_print_plain == "p"
    assert cfg.cmd_reset == "0"
    assert cfg.line_ending == ""
    assert cfg.poll_enabled is True
    assert cfg.poll_interval_ms == 1000
    assert cfg.reconnect_interval_ms == 3000

    saved_data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert saved_data["cmd_wavelength"] == "x"
    assert saved_data["cmd_read"] == "n"
    assert saved_data["cmd_print_plain"] == "p"
    assert saved_data["cmd_reset"] == "0"
    assert saved_data["poll_enabled"] is True


def test_config_save_load_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "settings" / "app.json"
    original = AppConfig(
        port="COM3",
        baudrate=19200,
        bytesize=7,
        parity="E",
        stopbits=2,
        xonxoff=True,
        rtscts=True,
        save_dir=str(tmp_path / "mediciones_ñ"),
        cmd_wavelength="W",
        cmd_read="R",
        cmd_print_plain="P",
        cmd_reset="Z",
        line_ending="\r\n",
        poll_enabled=False,
        poll_interval_ms=500,
        reconnect_interval_ms=1500,
    )

    original.save(cfg_path)
    loaded = AppConfig.load(cfg_path)

    assert loaded == original


def test_config_load_tolerates_unknown_and_missing_keys(tmp_path: Path) -> None:
    cfg_path = tmp_path / "partial.json"
    cfg_path.write_text(
        json.dumps(
            {
                "port": "COM9",
                "poll_interval_ms": 250,
                "unknown_option": "ignored",
                "extra_flag": True,
            }
        ),
        encoding="utf-8",
    )

    cfg = AppConfig.load(cfg_path)

    assert cfg.port == "COM9"
    assert cfg.poll_interval_ms == 250
    # Campos faltantes caen en sus valores por defecto.
    assert cfg.baudrate == 9600
    assert cfg.cmd_wavelength == "x"
    assert cfg.cmd_read == "n"
    assert cfg.cmd_print_plain == "p"
    assert cfg.cmd_reset == "0"
    assert cfg.poll_enabled is True
    assert cfg.reconnect_interval_ms == 3000


def test_compute_sha256_is_deterministic_and_ignores_metadata() -> None:
    r1 = _make_reading(received_at=datetime(2026, 12, 11, 10, 0, 0))
    r2 = _make_reading(received_at=datetime(2026, 12, 11, 18, 45, 30))
    r_diff = _make_reading(sugar_z=12.35)

    h1 = compute_sha256(r1)
    h2 = compute_sha256(r2)
    h3 = compute_sha256(r_diff)

    assert h1 == h2
    assert h1 != h3
    assert re.fullmatch(r"[0-9a-f]{64}", h1)


def test_store_save_utf8_bom_once_and_preserves_accents(tmp_path: Path) -> None:
    store = MeasurementStore(tmp_path / "meds")
    r1 = _make_reading(
        raw="11.12.2026 15:59;  12.34;   4.270;  23.53; 200.0;589.44;  0.0;"
    )
    r2 = _make_reading(
        sugar_z=0.0,
        angle_deg=-0.002,
        temp_c=20.0,
        temp_is_default=True,
        tube_mm=None,
        tube_is_default=True,
        wavelength_nm=882.60,
        absorbance=-0.3,
        raw="11.12.2026 16:00;   0.00;  -0.002;  20.00*;       ;882.60; -0.3;",
    )

    c1 = store.save(
        r1,
        title="Muestra caña #1 (ácida)",
        description="Concentración estándar; calibración con solución patrón — 20 °C",
    )
    c2 = store.save(
        r2,
        title="Blanco óptico ñ",
        description="Línea con comillas \"A\" y acentos: áéíóú ü",
    )

    assert c1.sha256 == compute_sha256(r1)
    assert c2.sha256 == compute_sha256(r2)
    assert c1.sha256 != c2.sha256
    assert re.fullmatch(r"\d{8}_\d{6}_\d{6}", c1.id)
    assert re.fullmatch(r"\d{8}_\d{6}_\d{6}", c2.id)

    csv_files = list(store.save_dir.glob("mediciones_*.csv"))
    assert len(csv_files) == 1
    raw_bytes = csv_files[0].read_bytes()

    assert raw_bytes.startswith(UTF8_BOM)
    assert raw_bytes.count(UTF8_BOM) == 1

    text = raw_bytes.decode("utf-8-sig")
    assert text.splitlines()[0] == ";".join(CSV_COLUMNS)
    assert "Muestra caña #1 (ácida)" in text
    assert "Blanco óptico ñ" in text
    assert "áéíóú ü" in text


def test_store_append_only_preserves_previous_bytes(tmp_path: Path) -> None:
    store = MeasurementStore(tmp_path / "append")
    r1 = _make_reading(sugar_z=1.0, raw="row-1")
    r2 = _make_reading(sugar_z=2.0, raw="row-2")
    r3 = _make_reading(sugar_z=3.0, raw="row-3")

    store.save(r1, "Primera", "Desc 1")
    csv_path = next(store.save_dir.glob("mediciones_*.csv"))
    after_first = csv_path.read_bytes()

    store.save(r2, "Segunda", "Desc 2")
    after_second = csv_path.read_bytes()
    assert after_second.startswith(after_first)
    assert len(after_second) > len(after_first)

    store.save(r3, "Tercera", "Desc 3")
    after_third = csv_path.read_bytes()
    assert after_third.startswith(after_second)
    assert len(after_third) > len(after_second)
    assert after_third.count(UTF8_BOM) == 1

    lines = after_third.decode("utf-8-sig").splitlines()
    assert len(lines) == 4  # encabezado + 3 filas


def test_store_load_today_empty_and_roundtrip(tmp_path: Path) -> None:
    store = MeasurementStore(tmp_path / "roundtrip")
    assert store.load_today() == []

    r1 = _make_reading(
        sugar_z=45.67,
        angle_deg=15.81,
        temp_c=24.10,
        temp_is_default=False,
        tube_mm=200.0,
        tube_is_default=False,
        wavelength_nm=589.44,
        absorbance=0.12,
        raw="11.12.2026 15:59;  45.67;  15.810;  24.10; 200.0;589.44; 0.12;",
        received_at=datetime.now() - timedelta(hours=2),
    )
    r2 = _make_reading(
        device_timestamp="11.12.2026 16:05",
        sugar_z=0.0,
        angle_deg=-0.002,
        temp_c=20.0,
        temp_is_default=True,
        tube_mm=None,
        tube_is_default=True,
        wavelength_nm=882.60,
        absorbance=-0.3,
        raw="11.12.2026 16:05;  -0.00;  -0.002;  20.00*;       ;882.60; -0.3;",
    )

    saved1 = store.save(r1, "Azúcar crudo", "Lote 12; ensayo A")
    saved2 = store.save(r2, "Control vacío", "Sin tubo definido")

    loaded = store.load_today()
    assert len(loaded) == 2

    assert loaded[0].id == saved1.id
    assert loaded[0].saved_at == saved1.saved_at
    assert loaded[0].title == "Azúcar crudo"
    assert loaded[0].description == "Lote 12; ensayo A"
    assert loaded[0].sha256 == saved1.sha256
    assert loaded[0].reading.device_timestamp == r1.device_timestamp
    assert loaded[0].reading.sugar_z == r1.sugar_z
    assert loaded[0].reading.angle_deg == r1.angle_deg
    assert loaded[0].reading.temp_c == r1.temp_c
    assert loaded[0].reading.temp_is_default is False
    assert loaded[0].reading.tube_mm == 200.0
    assert loaded[0].reading.tube_is_default is False
    assert loaded[0].reading.wavelength_nm == r1.wavelength_nm
    assert loaded[0].reading.absorbance == r1.absorbance
    assert loaded[0].reading.raw == r1.raw

    assert loaded[1].id == saved2.id
    assert loaded[1].sha256 == saved2.sha256
    assert loaded[1].reading.temp_is_default is True
    assert loaded[1].reading.tube_mm is None
    assert loaded[1].reading.tube_is_default is True
    assert loaded[1].reading.wavelength_nm == 882.60
    assert loaded[1].reading.absorbance == -0.3


def test_store_set_save_dir(tmp_path: Path) -> None:
    dir_a = tmp_path / "carpeta_a"
    dir_b = tmp_path / "nueva" / "carpeta_b"

    store = MeasurementStore(dir_a)
    assert store.save_dir == dir_a
    assert dir_a.is_dir()

    store.save(_make_reading(raw="raw-a"), "En A", "")
    assert len(store.load_today()) == 1

    store.set_save_dir(dir_b)
    assert store.save_dir == dir_b
    assert dir_b.is_dir()
    assert store.load_today() == []

    store.save(_make_reading(raw="raw-b"), "En B", "")
    assert len(store.load_today()) == 1
    assert len(list(dir_a.glob("mediciones_*.csv"))) == 1
    assert len(list(dir_b.glob("mediciones_*.csv"))) == 1


def test_store_log_raw_append_only_utf8(tmp_path: Path) -> None:
    store = MeasurementStore(tmp_path / "logs")
    store.log_raw("11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;")
    store.log_raw("Nota con ñ y acento: calibración\n")
    store.log_raw("589.44")

    today = datetime.now().strftime("%Y-%m-%d")
    log_path = store.save_dir / f"raw_{today}.log"
    assert log_path.exists()

    content = log_path.read_text(encoding="utf-8")
    assert content.splitlines() == [
        "11.12.2026 15:59;   0.00;   0.000;  23.53; 200.0;589.44;  0.0;",
        "Nota con ñ y acento: calibración",
        "589.44",
    ]
    assert content.endswith("\n")
