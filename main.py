"""Entry point for SugarLab MVP desktop application."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from sugarlab.config import AppConfig
from sugarlab.device import DeviceController
from sugarlab.storage import MeasurementStore
from sugarlab.transport import list_ports
from sugarlab.ui.main_window import SIMULATOR_PORT_NAME, MainWindow


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sugarlab",
        description="SugarLab MVP — Captura de lecturas del polarímetro.",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Ejecutar usando el polarímetro simulado en lugar del puerto serial real.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setStyle("Fusion")
    app.setApplicationName("SugarLab MVP")
    app.setOrganizationName("SugarProject")

    base_dir = Path(__file__).resolve().parent
    config_path = base_dir / "config.json"
    config = AppConfig.load(config_path)

    resolved_save_dir = config.resolve_save_dir(base_dir)
    try:
        store = MeasurementStore(resolved_save_dir, delimiter=config.csv_delimiter)
    except OSError:
        # Si config.json venía con una ruta absoluta de otra PC que no existe/no se puede crear,
        # usar la carpeta relativa local 'Mediciones' y persistirla.
        fallback_dir = (base_dir / "Mediciones").resolve()
        store = MeasurementStore(fallback_dir, delimiter=config.csv_delimiter)
        config.save_dir = "Mediciones"
        config.save(config_path)
    controller = DeviceController(config, simulate=args.simulate)

    window = MainWindow(
        config=config,
        controller=controller,
        store=store,
        config_path=config_path,
        port_lister=list_ports,
        simulate=args.simulate,
    )
    window.show()

    if args.simulate:
        controller.connect_device(SIMULATOR_PORT_NAME)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
