"""Finestra principal i punt d'entrada de la GUI."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, Qt, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QTabWidget

from .. import APP_NAME, __version__, config, i18n
from ..i18n import tr
from .common import STYLESHEET, AppState, dark_palette
from .compare import CompareTab
from .duplicates_tab import DuplicatesTab
from .library import LibraryTab
from .queue_tab import QueueTab
from .settings_tab import SettingsTab


class MainWindow(QMainWindow):
    def __init__(self, settings: config.Settings | None = None, warning: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.state = AppState(settings or config.Settings())
        self.tabs = QTabWidget()
        self.library = LibraryTab(self.state)
        self.compare = CompareTab(self.state)
        self.queue = QueueTab(self.state, lambda: self.state.inventory.root if self.state.inventory else None)
        self.settings = SettingsTab(self.state)
        self.duplicates = DuplicatesTab()
        self.tabs.addTab(self.library, tr("app.tab.library"))
        self.tabs.addTab(self.compare, tr("app.tab.compare"))
        self.tabs.addTab(self.queue, tr("app.tab.queue"))
        self.tabs.addTab(self.settings, tr("app.tab.settings"))
        self.tabs.addTab(self.duplicates, tr("app.tab.duplicates"))
        self.library.open_compare.connect(lambda: self.tabs.setCurrentWidget(self.compare))
        self.setCentralWidget(self.tabs)
        self.resize(1400, 860)
        self.statusBar().showMessage(tr("app.status.ready"))
        if warning:
            self.statusBar().showMessage(warning)

    def closeEvent(self, e) -> None:
        if self.queue.task and self.queue.task.isRunning():
            r = QMessageBox.question(self, tr("app.close.title"), tr("app.close.text"))
            if r != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.queue.task.cancel()
            self.queue.task.wait(30_000)
        for t in (self.library.task, self.duplicates.task):
            if t and t.isRunning():
                t.cancel()
                t.wait(10_000)
        super().closeEvent(e)


# Icona opcional: si hi ha un icona.ico a l'arrel del projecte, és la de la finestra i la barra de tasques.
ICON_PATH = Path(__file__).resolve().parents[2] / "icona.ico"
# Identificador propi perquè Windows no l'agrupi amb altres programes de Python. L'accés directe del
# menú Inici ha de portar el mateix (vegeu tools\crea_acces_directe.ps1).
APP_USER_MODEL_ID = "WallpaperStudio.App"


def install_qt_translations(app: QApplication, lang: str) -> QTranslator | None:
    """Textos propis de Qt (botons Sí/No dels diàlegs, selector de color...) en l'idioma triat.
    Fa servir els fitxers que ja porta PySide6; si no hi són, Qt es queda en anglès."""
    if lang == i18n.DEFAULT_LANGUAGE:
        return None
    t = QTranslator(app)
    if t.load(f"qtbase_{lang}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(t)
        return t
    return None


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(STYLESHEET)
    settings, warning = config.load()
    i18n.set_language(settings.language)  # abans de crear cap widget
    install_qt_translations(app, i18n.language())
    w = MainWindow(settings, warning)
    w.show()
    return app.exec()
