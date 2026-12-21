"""Shared pytest configuration for SugarLab MVP tests."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402


def pytest_configure(config) -> None:
    """Ensure a QApplication exists before any test creates QCoreApplication.

    Creating a QCoreApplication first in test_device.py prevents later UI tests
    from instantiating QWidget/QMainWindow in the same process.
    """
    if QApplication.instance() is None:
        QApplication([])
