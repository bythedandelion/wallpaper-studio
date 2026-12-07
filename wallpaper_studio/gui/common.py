"""Peces compartides de la GUI: estat, tasques en segon pla, conversió d'imatges, tema."""
from __future__ import annotations

import io
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageCms
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPalette

from .. import config, errors
from ..geometry import FitMode, aspect_matches
from ..i18n import tr
from ..imageio import SRGB_ICC_BYTES
from ..inventory import Inventory, InventoryItem


@dataclass
class Decision:
    approved: bool = False
    mode: FitMode | None = None
    anchor: tuple[float, float] = (0.5, 0.5)


class AppState(QObject):
    """Estat de la sessió. Les rutes NO es desen a disc."""

    inventory_changed = Signal()
    decisions_changed = Signal()
    current_changed = Signal(str)
    settings_changed = Signal()

    def __init__(self, settings: config.Settings) -> None:
        super().__init__()
        self.settings = settings
        self.inventory: Inventory | None = None
        self.decisions: dict[str, Decision] = {}
        self.current: str | None = None
        self.out_dir: Path | None = None

    # -- consultes
    def target(self) -> tuple[int, int]:
        return self.settings.target().size

    def item(self, rel: str | None) -> InventoryItem | None:
        if not self.inventory or rel is None:
            return None
        return next((i for i in self.inventory.items if i.rel_path == rel), None)

    def decision(self, rel: str) -> Decision:
        return self.decisions.setdefault(rel, Decision())

    def needs_composition(self, item: InventoryItem) -> bool:
        return item.ok and not aspect_matches((item.width, item.height), self.target())

    def is_ready(self, item: InventoryItem) -> bool:
        d = self.decision(item.rel_path)
        return item.ok and d.approved and (d.mode is not None or not self.needs_composition(item))

    def approved_items(self) -> list[InventoryItem]:
        if not self.inventory:
            return []
        return [i for i in self.inventory.items if i.ok and self.decision(i.rel_path).approved]

    # -- canvis
    def set_inventory(self, inv: Inventory) -> None:
        self.inventory = inv
        self.decisions = {i.rel_path: Decision() for i in inv.items}
        self.current = None
        self.inventory_changed.emit()

    def set_current(self, rel: str | None) -> None:
        self.current = rel
        self.current_changed.emit(rel or "")


class Task(QThread):
    """Executa `fn(progress, cancel)` fora del fil de la interfície.

    Els senyals s'emeten des del fil de treball i Qt els lliura en cua al fil principal.
    """

    progress = Signal(int, int, str, object)
    succeeded = Signal(object)
    failed = Signal(str, str)  # codi, missatge

    def __init__(self, fn: Callable[[Callable, threading.Event], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def _emit_progress(self, i: int, n: int, text: str = "", payload: object = None) -> None:
        self.progress.emit(i, n, text, payload)

    def run(self) -> None:
        try:
            self.succeeded.emit(self._fn(self._emit_progress, self.cancel_event))
        except errors.WSError as e:
            self.failed.emit(e.code, e.message + (tr("error.detail", detail=e.detail) if e.detail else ""))
        except MemoryError:
            self.failed.emit("MEMORY", tr("error.memory"))
        except Exception as e:  # visible, no amagat
            self.failed.emit("UNEXPECTED", tr("error.unexpected", error=repr(e)) + f"\n\n{traceback.format_exc(limit=3)}")

    def delete_when_done(self, forget: Callable[["Task"], None]) -> None:
        """En acabar, `forget(self)` treu la referència que en guarda el propietari i després
        s'allibera l'objecte C++. Sense aquest ordre, una referència vella apunta a un objecte
        esborrat i `isRunning()` llança RuntimeError."""
        def done() -> None:
            forget(self)
            self.deleteLater()
        self.finished.connect(done)


def to_display_srgb(img: Image.Image, icc: bytes | None) -> Image.Image:
    """Per mostrar en pantalla: si la imatge porta un perfil no sRGB (política «conservar»),
    es converteix a sRGB només per a la vista. El fitxer exportat no es veu afectat."""
    if not icc or icc == SRGB_ICC_BYTES:
        return img
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        alpha = img.getchannel("A") if img.mode in ("RGBA", "LA") else None
        base = img.convert("RGB") if img.mode != "L" else img
        out = ImageCms.profileToProfile(base, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
        if alpha is not None:
            out.putalpha(alpha)
        return out
    except Exception:
        return img


def pil_to_qimage(img: Image.Image) -> QImage:
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    if img.mode == "RGB":
        data = img.tobytes("raw", "RGB")
        q = QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888)
    else:
        data = img.tobytes("raw", "RGBA")
        q = QImage(data, img.width, img.height, img.width * 4, QImage.Format.Format_RGBA8888)
    return q.copy()  # desvincula del buffer de Python


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def dark_palette() -> QPalette:
    p = QPalette()
    bg, base, text = QColor(30, 31, 34), QColor(22, 23, 25), QColor(232, 232, 232)
    accent = QColor(94, 156, 255)
    for role, col in [
        (QPalette.ColorRole.Window, bg), (QPalette.ColorRole.WindowText, text),
        (QPalette.ColorRole.Base, base), (QPalette.ColorRole.AlternateBase, QColor(36, 37, 41)),
        (QPalette.ColorRole.ToolTipBase, QColor(45, 46, 50)), (QPalette.ColorRole.ToolTipText, text),
        (QPalette.ColorRole.Text, text), (QPalette.ColorRole.Button, QColor(45, 46, 50)),
        (QPalette.ColorRole.ButtonText, text), (QPalette.ColorRole.BrightText, QColor(255, 120, 120)),
        (QPalette.ColorRole.Highlight, accent), (QPalette.ColorRole.HighlightedText, QColor(10, 10, 10)),
        (QPalette.ColorRole.Link, accent), (QPalette.ColorRole.PlaceholderText, QColor(150, 150, 150)),
    ]:
        p.setColor(role, col)
    dis = QColor(130, 130, 130)
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, dis)
    return p


STYLESHEET = """
QWidget { font-size: 10pt; }
QToolTip { border: 1px solid #5e9cff; }
QPushButton { padding: 5px 12px; border: 1px solid #55575c; border-radius: 4px; }
QPushButton:focus, QComboBox:focus, QCheckBox:focus, QRadioButton:focus, QTableView:focus { border: 1px solid #5e9cff; }
QPushButton:default { border: 1px solid #5e9cff; }
QLabel[role="warn"] { color: #ffcc66; }
QLabel[role="error"] { color: #ff8a80; }
QLabel[role="muted"] { color: #a8a8a8; }
QLabel[role="title"] { font-size: 12pt; font-weight: 600; }
"""
