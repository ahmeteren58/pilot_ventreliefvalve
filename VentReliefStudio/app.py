"""Vent Relief Studio entry point."""

import multiprocessing
import sys


def main():
    from PyQt6.QtWidgets import QApplication

    from vrs.ui import theme
    from vrs.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Vent Relief Studio")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.stylesheet())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
