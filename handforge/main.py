"""
main.py ─ Application entry point.

Bootstraps the Qt application, applies global settings, and launches
the MainWindow.  Keep this file minimal: real logic lives in gui.py and
the modules under app/.

Run with:
    python main.py
"""

import sys
import os

# ── Suppress MediaPipe / TensorFlow log noise ──────────────────────────────
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("GLOG_minloglevel",      "3")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore    import Qt
from PySide6.QtGui     import QIcon

from app.gui import MainWindow


def main():
    # High-DPI scaling (PySide6 handles this automatically on Qt 6)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("HandForge")
    app.setApplicationVersion("1.0")
    app.setOrganizationName("HandForge")

    # Use Fusion style as a clean cross-platform base before our QSS overrides
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
