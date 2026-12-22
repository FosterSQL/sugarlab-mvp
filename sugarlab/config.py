"""Configuración persistente en JSON para SugarLab MVP."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Optional


DEFAULT_SAVE_DIR = "Mediciones"


def format_save_dir_for_config(path: Path | str, base_dir: Path | str) -> str:
    """Devuelve ruta relativa (POSIX) si está dentro de ``base_dir``; si no, la ruta tal cual."""
    resolved_base = Path(base_dir).resolve()
    resolved_target = Path(path).resolve()
    try:
        rel = resolved_target.relative_to(resolved_base)
    except ValueError:
        return str(resolved_target)
    return "." if str(rel) == "." else rel.as_posix()


@dataclass
class AppConfig:
    """Configuración de puerto serial, comandos y almacenamiento."""

    port: str = "COM6"
    baudrate: int = 9600
    bytesize: int = 8
    parity: str = "N"
    stopbits: int = 1
    xonxoff: bool = False
    rtscts: bool = False
    save_dir: str = DEFAULT_SAVE_DIR
    csv_delimiter: str = ","
    cmd_wavelength: str = "x"
    cmd_read: Optional[str] = "n"
    cmd_print_plain: Optional[str] = "p"
    cmd_reset: Optional[str] = "0"
    line_ending: str = ""
    poll_enabled: bool = True
    poll_interval_ms: int = 1000
    reconnect_interval_ms: int = 3000

    def resolve_save_dir(self, base_dir: Path | str) -> Path:
        """Resuelve ``save_dir`` de forma relativa a ``base_dir`` si no es absoluta."""
        raw = Path(self.save_dir) if self.save_dir else Path(DEFAULT_SAVE_DIR)
        if raw.is_absolute():
            return raw
        return (Path(base_dir).resolve() / raw).resolve()

    @classmethod
    def load(cls, path: Path | str) -> AppConfig:
        """Carga la configuración desde JSON UTF-8 o la crea con valores por defecto."""
        config_path = Path(path)
        if not config_path.exists():
            default_config = cls()
            default_config.save(config_path)
            return default_config

        raw_text = config_path.read_text(encoding="utf-8")
        data: Any = json.loads(raw_text)
        if not isinstance(data, dict):
            raise ValueError(
                f"El archivo de configuración '{config_path}' debe contener un objeto JSON."
            )

        valid_fields = {f.name for f in fields(cls)}
        filtered = {key: value for key, value in data.items() if key in valid_fields}
        return cls(**filtered)

    def save(self, path: Path | str) -> None:
        """Guarda la configuración actual en JSON UTF-8 formateado."""
        config_path = Path(path)
        config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), indent=2, ensure_ascii=False)
        config_path.write_text(f"{payload}\n", encoding="utf-8")
