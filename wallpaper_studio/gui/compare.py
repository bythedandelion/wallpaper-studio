"""Pestanya Comparador: dues vistes sincronitzades a la mateixa mida de sortida.

Zoom honest: a «100 %» un píxel de la imatge ocupa exactament un píxel físic de la pantalla
(es compensa l'escalat de Windows, devicePixelRatio) i no s'interpola (veí més proper).
«Ajusta» redueix la imatge per encabir-la i ho indica clarament.
"""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut, QTransform
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

from .. import engines
from ..pipeline import RenderOptions, render_path
from .common import AppState, Task, pil_to_qimage, to_display_srgb

ZOOMS = [("Ajusta a la finestra (reduït, no és al píxel)", None), ("100 % (1 píxel = 1 píxel de pantalla)", 1.0),
         ("200 %", 2.0), ("400 %", 4.0), ("800 %", 8.0)]
CACHE_MAX = 6  # ~15 MB per QHD RGBA: límit de memòria explícit


class ImageView(QGraphicsView):
    def __init__(self) -> None:
        super().__init__()
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.item = QGraphicsPixmapItem()
        self.scene_.addItem(self.item)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(Qt.GlobalColor.black)
        self.zoom: float | None = None

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self.item.setPixmap(pm or QPixmap())
        if pm:
            self.scene_.setSceneRect(self.item.boundingRect())
        self.apply_zoom(self.zoom)

    def apply_zoom(self, zoom: float | None) -> None:
        self.zoom = zoom
        if self.item.pixmap().isNull():
            return
        if zoom is None:
            self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            self.fitInView(self.item, Qt.AspectRatioMode.KeepAspectRatio)
        else:
            dpr = self.devicePixelRatioF() or 1.0
            self.item.setTransformationMode(Qt.TransformationMode.FastTransformation)  # sense interpolar
            self.setTransform(QTransform.fromScale(zoom / dpr, zoom / dpr))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.zoom is None:
            self.apply_zoom(None)


class Pane(QWidget):
    def __init__(self, title: str, default_engine: str) -> None:
        super().__init__()
        self.combo = QComboBox()
        self.combo.setAccessibleName(f"Motor de la vista {title}")
        for e in engines.all_engines():
            ok, why = e.availability()
            self.combo.addItem(e.label + (" · NEURONAL" if e.neural else "") + ("" if ok else " (no disponible)"), e.id)
            if not ok:
                self.combo.setItemData(self.combo.count() - 1, why, Qt.ItemDataRole.ToolTipRole)
        self.combo.setCurrentIndex(max(0, self.combo.findData(default_engine)))
        self.chk_sharp = QCheckBox("+ nitidesa (paràmetres de Configuració)")
        self.view = ImageView()
        self.info = QLabel("—")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        # alçada fixa: les dues vistes han de tenir exactament el mateix viewport perquè
        # el desplaçament sincronitzat mostri la mateixa zona
        self.info.setFixedHeight(self.info.fontMetrics().lineSpacing() * 6 + 4)
        head = QHBoxLayout()
        lab = QLabel(title)
        lab.setProperty("role", "title")
        head.addWidget(lab)
        head.addWidget(self.combo, 1)
        head.addWidget(self.chk_sharp)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(head)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.info)


class CompareTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._cache: OrderedDict[tuple, tuple] = OrderedDict()
        self._tasks: dict[str, Task] = {}
        self._syncing = False
        self.lbl_title = QLabel("Cap imatge seleccionada. Tria'n una a la Biblioteca.")
        self.lbl_title.setProperty("role", "title")
        self.zoom = QComboBox()
        for label, z in ZOOMS:
            self.zoom.addItem(label, z)
        self.zoom.setAccessibleName("Zoom")
        self.zoom.currentIndexChanged.connect(self._on_zoom)
        self.btn_refresh = QPushButton("&Actualitza")
        self.btn_refresh.clicked.connect(self.refresh)
        note = QLabel("Les dues vistes tenen la mateixa mida de sortida i coordenades: el desplaçament i el zoom "
                      "estan sincronitzats. Tecles: F ajusta, 1/2/4/8 zoom, arrossega per moure't.")
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        self.a = Pane("A", "original")
        self.b = Pane("B", state.settings.engine_id)
        for pane, key in ((self.a, "a"), (self.b, "b")):
            pane.combo.currentIndexChanged.connect(lambda _i, k=key: self._render(k))
            pane.chk_sharp.toggled.connect(lambda _v, k=key: self._render(k))
        self._link(self.a.view, self.b.view)
        self._link(self.b.view, self.a.view)

        top = QHBoxLayout()
        top.addWidget(self.lbl_title, 1)
        top.addWidget(QLabel("Zoom:"))
        top.addWidget(self.zoom)
        top.addWidget(self.btn_refresh)
        grid = QGridLayout()
        grid.addWidget(self.a, 0, 0)
        grid.addWidget(self.b, 0, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(note)
        lay.addLayout(grid, 1)

        for key, idx in (("F", 0), ("1", 1), ("2", 2), ("4", 3), ("8", 4)):
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(lambda i=idx: self.zoom.setCurrentIndex(i))
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self.refresh)
        state.current_changed.connect(lambda _r: self._debounce.start())
        state.decisions_changed.connect(lambda: self._debounce.start())
        state.settings_changed.connect(self._on_settings)

    def _on_settings(self) -> None:
        self._cache.clear()
        self._debounce.start()

    def _link(self, src: ImageView, dst: ImageView) -> None:
        def sync_h(v):
            if not self._syncing:
                self._syncing = True
                dst.horizontalScrollBar().setValue(v)
                self._syncing = False

        def sync_v(v):
            if not self._syncing:
                self._syncing = True
                dst.verticalScrollBar().setValue(v)
                self._syncing = False

        src.horizontalScrollBar().valueChanged.connect(sync_h)
        src.verticalScrollBar().valueChanged.connect(sync_v)

    def _on_zoom(self) -> None:
        z = self.zoom.currentData()
        for v in (self.a.view, self.b.view):
            v.apply_zoom(z)
        self.b.view.horizontalScrollBar().setValue(self.a.view.horizontalScrollBar().value())
        self.b.view.verticalScrollBar().setValue(self.a.view.verticalScrollBar().value())

    def is_visible_tab(self) -> bool:
        return self.isVisible()

    def refresh(self) -> None:
        if not self.isVisible():
            return  # no es renderitza res mentre la pestanya no es veu
        it = self.state.item(self.state.current)
        if not it or not it.ok:
            self.lbl_title.setText("Cap imatge apta seleccionada. Tria'n una a la Biblioteca.")
            for p in (self.a, self.b):
                p.view.set_pixmap(None)
                p.info.setText("—")
            return
        tw, th = self.state.target()
        self.lbl_title.setText(f"{it.rel_path} · {it.width}×{it.height} → {tw}×{th}")
        self._render("a")
        self._render("b")

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._debounce.start()

    def _options(self, pane: Pane) -> RenderOptions | str:
        it = self.state.item(self.state.current)
        d = self.state.decision(it.rel_path)
        if self.state.needs_composition(it) and d.mode is None:
            return "La proporció no coincideix: tria Retall o Marges a la Biblioteca per comparar."
        s = self.state.settings
        sharpen = None
        if pane.chk_sharp.isChecked():
            from ..pipeline import Sharpen
            sharpen = Sharpen(s.sharpen_radius, s.sharpen_percent, s.sharpen_threshold).validated()
        return RenderOptions(target=self.state.target(), mode=d.mode, anchor=d.anchor, engine_id=pane.combo.currentData(),
                             color_policy=s.color_policy, pad_color=s.pad_rgb(), sharpen=sharpen)

    def _render(self, key: str) -> None:
        pane = self.a if key == "a" else self.b
        it = self.state.item(self.state.current)
        if not it or not it.ok or not self.isVisible():
            return
        opts = self._options(pane)
        if isinstance(opts, str):
            pane.view.set_pixmap(None)
            pane.info.setText(opts)
            return
        ck = (it.rel_path, it.sha256, opts)
        if ck in self._cache:
            self._cache.move_to_end(ck)
            self._show(pane, *self._cache[ck])
            return
        old = self._tasks.get(key)
        if old and old.isRunning():
            old.cancel()
        pane.info.setText("Renderitzant… (en segon pla)")
        path = it.abs_path

        def job(_p, cancel):
            rr = render_path(path, opts, cancel)
            return ck, pil_to_qimage(to_display_srgb(rr.image, rr.icc)), rr

        task = Task(job, self)
        task.succeeded.connect(lambda payload, k=key: self._on_rendered(k, payload))
        task.failed.connect(lambda code, msg, p=pane: code != "CANCELLED" and p.info.setText(f"Error: {msg}"))
        task.delete_when_done(lambda t, k=key: self._tasks.get(k) is t and self._tasks.pop(k))
        self._tasks[key] = task
        task.start()

    def _on_rendered(self, key: str, payload) -> None:
        ck, qimg, rr = payload
        info = self._describe(rr)
        rr.image = None  # no retenir la imatge PIL: només el QPixmap
        pm = QPixmap.fromImage(qimg)
        self._cache[ck] = (pm, info)
        while len(self._cache) > CACHE_MAX:
            self._cache.popitem(last=False)
        pane = self.a if key == "a" else self.b
        cur = self._options(pane)
        if not isinstance(cur, str) and self.state.item(self.state.current) and ck[2] == cur and ck[0] == self.state.current:
            self._show(pane, pm, info)

    @staticmethod
    def _describe(rr) -> str:
        neural = "SÍ: reconstrucció estimada, pot inventar textura" if rr.neural else "No"
        lines = [
            f"<b>{rr.engine_label}</b> · {rr.image.width}×{rr.image.height} · PNG · motor {rr.engine_seconds * 1000:.0f} ms "
            f"(total {rr.total_seconds * 1000:.0f} ms)",
            f"Reconstrucció neuronal: {neural} · {rr.plan.describe()}",
        ]
        if rr.engine_id == "original":
            lines.append("Vista d'inspecció: píxels de l'original ampliats sense interpolar. No s'exporta.")
        if "nitidesa" in rr.params:
            lines.append(f"Nitidesa: {rr.params['nitidesa']}")
        lines += [f"<span style='color:#ffcc66'>{w}</span>" for w in rr.warnings]
        return "<br>".join(lines)

    def _show(self, pane: Pane, pm: QPixmap, info: str) -> None:
        pane.view.zoom = self.zoom.currentData()
        pane.view.set_pixmap(pm)
        pane.info.setText(info)
        other = self.b if pane is self.a else self.a
        pane.view.horizontalScrollBar().setValue(other.view.horizontalScrollBar().value())
        pane.view.verticalScrollBar().setValue(other.view.verticalScrollBar().value())
