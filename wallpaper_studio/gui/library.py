"""Pestanya Biblioteca: carpeta, inventari, revisió, aprovació i composició."""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QProgressBar, QPushButton, QRadioButton, QSlider, QSplitter, QTableView, QVBoxLayout, QWidget,
)

from .. import inventory
from ..geometry import FitMode, make_plan
from ..imageio import load_preview
from .common import AppState, Task, human_bytes, pil_to_qimage

COLS = ["Aprovada", "Fitxer", "Format", "Dimensions", "Proporció", "Mida", "Estat", "Composició", "Duplicat de", "Avisos"]


class InventoryModel(QAbstractTableModel):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._order: list = []
        state.inventory_changed.connect(self._reset)
        state.decisions_changed.connect(self._refresh)
        state.settings_changed.connect(self._on_settings)

    def _sorted(self) -> list:
        """Primer les que ja coincideixen amb la proporció de destinació (no cal decidir res),
        després les que necessiten Retall/Marges i al final les no aptes. Dins de cada grup,
        l'ordre de l'inventari. L'ordre només depèn de la proporció, no de les decisions, perquè
        les files no es moguin mentre se seleccionen."""
        items = self.state.inventory.items if self.state.inventory else []

        def group(it) -> int:
            if not it.ok:
                return 2
            return 1 if self.state.needs_composition(it) else 0

        return sorted(items, key=group)  # sorted és estable

    def _items(self):
        return self._order

    def item_at(self, row: int):
        return self._order[row] if 0 <= row < len(self._order) else None

    def _reset(self) -> None:
        self.beginResetModel()
        self._order = self._sorted()
        self.endResetModel()

    def _on_settings(self) -> None:
        if self._sorted() != self._order:  # ha canviat la mida de destinació
            self._reset()
        else:
            self._refresh()

    def _refresh(self) -> None:
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, len(COLS) - 1))

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items())

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLS)

    def headerData(self, s, o, role=Qt.ItemDataRole.DisplayRole):
        if o == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLS[s]
        return None

    def composition_text(self, it) -> str:
        if not it.ok:
            return "—"
        d = self.state.decision(it.rel_path)
        if not self.state.needs_composition(it):
            return "Coincideix"
        return {FitMode.CROP: "Retall", FitMode.PAD: "Marges"}.get(d.mode, "Cal decidir")

    def flags(self, idx):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if idx.column() == 0 and self._items()[idx.row()].ok:
            f |= Qt.ItemFlag.ItemIsUserCheckable
        return f

    def data(self, idx, role=Qt.ItemDataRole.DisplayRole):
        it = self._items()[idx.row()]
        c = idx.column()
        if role == Qt.ItemDataRole.CheckStateRole and c == 0 and it.ok:
            return Qt.CheckState.Checked if self.state.decision(it.rel_path).approved else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.ForegroundRole and c == 6 and not it.ok:
            return QColor(255, 138, 128)
        if role == Qt.ItemDataRole.ForegroundRole and c == 7 and self.composition_text(it) == "Cal decidir":
            return QColor(255, 204, 102)
        if role == Qt.ItemDataRole.ToolTipRole:
            return "\n".join(filter(None, [it.message, *it.warnings, f"Perfil: {it.icc}" if it.icc else ""]))
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return [
            "", it.rel_path, it.format or "", f"{it.width} × {it.height}" if it.width else "",
            it.aspect_label, human_bytes(it.size_bytes), it.status.value + (f": {it.message}" if it.message and not it.ok else ""),
            self.composition_text(it), it.duplicate_of or "", " · ".join(it.warnings),
        ][c]

    def setData(self, idx, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and idx.column() == 0:
            it = self._items()[idx.row()]
            if it.ok:
                self.state.decision(it.rel_path).approved = Qt.CheckState(value) == Qt.CheckState.Checked
                self.state.decisions_changed.emit()
                return True
        return False


class CompositionPreview(QWidget):
    """Mostra l'original amb la zona retallada enfosquida, o la imatge dins del llenç amb marges."""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.pixmap: QPixmap | None = None
        self.item = None
        self.message = "Selecciona una imatge per previsualitzar-la."
        self.setMinimumSize(320, 220)

    def set_image(self, item, pixmap: QPixmap | None, message: str = "") -> None:
        self.item, self.pixmap, self.message = item, pixmap, message
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(18, 18, 20))
        if self.pixmap is None or self.item is None:
            p.setPen(QColor(170, 170, 170))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        it, d = self.item, self.state.decision(self.item.rel_path)
        tw, th = self.state.target()
        mode = d.mode if self.state.needs_composition(it) else None
        if self.state.needs_composition(it) and mode is None:
            self._draw_fit(p, self.pixmap.width(), self.pixmap.height())
            p.setPen(QColor(255, 204, 102))
            p.drawText(self.rect().adjusted(8, 8, -8, -8), Qt.AlignmentFlag.AlignTop,
                       "La proporció no coincideix: tria Retall (C) o Marges (M).")
            return
        plan = make_plan((it.width, it.height), (tw, th), mode, d.anchor)
        if plan.mode is FitMode.PAD:
            r = self._fit_rect(tw, th)
            p.fillRect(r, QColor(self.state.settings.pad_color))
            s = r.width() / tw
            ox, oy = plan.offset
            cw, ch = plan.content_size
            p.drawPixmap(QRectF(r.x() + ox * s, r.y() + oy * s, cw * s, ch * s), self.pixmap, QRectF(self.pixmap.rect()))
            p.setPen(QPen(QColor(94, 156, 255), 1))
            p.drawRect(r)
            caption = "Marges explícits (cap contingut generat)"
        else:
            r = self._draw_fit(p, it.width, it.height)
            s = r.width() / it.width
            x0, y0, x1, y1 = plan.crop_box
            crop = QRectF(r.x() + x0 * s, r.y() + y0 * s, (x1 - x0) * s, (y1 - y0) * s)
            shade = QColor(0, 0, 0, 160)
            for band in (QRectF(r.left(), r.top(), r.width(), crop.top() - r.top()),
                         QRectF(r.left(), crop.bottom(), r.width(), r.bottom() - crop.bottom()),
                         QRectF(r.left(), crop.top(), crop.left() - r.left(), crop.height()),
                         QRectF(crop.right(), crop.top(), r.right() - crop.right(), crop.height())):
                if band.width() > 0 and band.height() > 0:
                    p.fillRect(band, shade)
            p.setPen(QPen(QColor(94, 156, 255), 2))
            p.drawRect(crop)
            caption = "Retall: la zona enfosquida es descarta" if plan.mode else "Proporció coincident: imatge sencera"
        p.setPen(QColor(220, 220, 220))
        p.drawText(self.rect().adjusted(8, 0, -8, -6), Qt.AlignmentFlag.AlignBottom, f"{caption} · {plan.describe()}")

    def _fit_rect(self, w: int, h: int) -> QRectF:
        avail = self.rect().adjusted(8, 8, -8, -28)
        s = min(avail.width() / w, avail.height() / h)
        return QRectF(avail.x() + (avail.width() - w * s) / 2, avail.y() + (avail.height() - h * s) / 2, w * s, h * s)

    def _draw_fit(self, p: QPainter, w: int, h: int) -> QRectF:
        r = self._fit_rect(w, h)
        p.drawPixmap(r, self.pixmap, QRectF(self.pixmap.rect()))
        return r


class LibraryTab(QWidget):
    open_compare = Signal()

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.task: Task | None = None
        self.preview_task: Task | None = None
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()  # poques previsualitzacions, no centenars
        self.source_root: Path | None = None
        self._build()
        state.inventory_changed.connect(self._update_summary)
        state.decisions_changed.connect(self._on_decisions)
        state.settings_changed.connect(self._on_decisions)

    # ---------- construcció
    def _build(self) -> None:
        top = QHBoxLayout()
        self.btn_folder = QPushButton("&Tria la carpeta d'origen…")
        self.btn_folder.clicked.connect(self.choose_folder)
        self.lbl_folder = QLabel("Cap carpeta seleccionada")
        self.lbl_folder.setProperty("role", "muted")
        self.chk_sub = QCheckBox("Inclou les &subcarpetes")
        self.chk_sub.setChecked(self.state.settings.include_subfolders)
        self.btn_scan = QPushButton("&Inventaria")
        self.btn_scan.setEnabled(False)
        self.btn_scan.clicked.connect(self.start_scan)
        self.btn_cancel = QPushButton("Cancel·la")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        for w in (self.btn_folder, self.lbl_folder):
            top.addWidget(w)
        top.addStretch(1)
        for w in (self.chk_sub, self.btn_scan, self.btn_cancel):
            top.addWidget(w)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_summary = QLabel("Tria una carpeta i prem «Inventaria». No es processa res fins que aprovis el lot.")
        self.lbl_summary.setWordWrap(True)

        self.model = InventoryModel(self.state)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.selectionModel().currentRowChanged.connect(self._on_current)
        self.table.doubleClicked.connect(lambda _i: self.open_compare.emit())
        self.table.setAccessibleName("Inventari d'imatges")

        right = QVBoxLayout()
        self.preview = CompositionPreview(self.state)
        right.addWidget(self.preview, 1)
        comp_row = QHBoxLayout()
        self.rb_crop = QRadioButton("&Retall (C)")
        self.rb_pad = QRadioButton("&Marges (M)")
        self.group = QButtonGroup(self)
        self.group.setExclusive(False)
        for rb in (self.rb_crop, self.rb_pad):
            self.group.addButton(rb)
            comp_row.addWidget(rb)
        self.rb_crop.toggled.connect(lambda on: on and self.set_mode(FitMode.CROP))
        self.rb_pad.toggled.connect(lambda on: on and self.set_mode(FitMode.PAD))
        comp_row.addStretch(1)
        right.addLayout(comp_row)
        self.sl_x, self.sl_y = QSlider(Qt.Orientation.Horizontal), QSlider(Qt.Orientation.Horizontal)
        for label, sl in (("Posició horitzontal", self.sl_x), ("Posició vertical", self.sl_y)):
            row = QHBoxLayout()
            lab = QLabel(label)
            row.addWidget(lab)
            sl.setRange(0, 100)
            sl.setValue(50)
            sl.setAccessibleName(label)
            sl.valueChanged.connect(self._on_anchor)
            row.addWidget(sl, 1)
            right.addLayout(row)
        btns = QHBoxLayout()
        self.btn_apply_sel = QPushButton("Aplica aquesta composició a les seleccionades")
        self.btn_apply_sel.clicked.connect(self.apply_to_selected)
        self.btn_approve = QPushButton("&Aprova les seleccionades (Espai)")
        self.btn_approve.clicked.connect(lambda: self.set_approved_selected(None))
        self.btn_compare = QPushButton("Obre al c&omparador")
        self.btn_compare.clicked.connect(self.open_compare.emit)
        for b in (self.btn_apply_sel, self.btn_approve, self.btn_compare):
            btns.addWidget(b)
        right.addLayout(btns)
        self.lbl_info = QLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setProperty("role", "muted")
        right.addWidget(self.lbl_info)
        rw = QWidget()
        rw.setLayout(right)

        split = QSplitter()
        split.addWidget(self.table)
        split.addWidget(rw)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([780, 560])

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_summary)
        lay.addWidget(split, 1)

        for key, fn in (("Space", lambda: self.set_approved_selected(None)), ("C", lambda: self.set_mode_selected(FitMode.CROP)),
                        ("M", lambda: self.set_mode_selected(FitMode.PAD))):
            sc = QShortcut(QKeySequence(key), self.table)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(fn)
        self._sync_controls()

    # ---------- carpeta i inventari
    def choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Tria la carpeta d'imatges a revisar")
        if d:
            self.set_source(Path(d))

    def set_source(self, path: Path) -> None:
        self.source_root = Path(path)
        self.lbl_folder.setText(str(self.source_root))
        self.btn_scan.setEnabled(True)

    def start_scan(self) -> None:
        if not self.source_root or (self.task and self.task.isRunning()):
            return
        root, recursive = self.source_root, self.chk_sub.isChecked()
        exclude = [self.state.out_dir] if self.state.out_dir else []

        def job(progress, cancel):
            return inventory.scan(root, recursive, exclude, lambda i, n, name: progress(i, n, name), cancel)

        self.task = Task(job, self)
        self.task.progress.connect(self._on_scan_progress)
        self.task.succeeded.connect(self._on_scan_done)
        self.task.failed.connect(self._on_task_failed)
        self.task.finished.connect(lambda: self._set_busy(False))
        self._set_busy(True)
        self.progress.setRange(0, 0)  # recompte de fitxers encara desconegut
        self.task.start()

    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.btn_cancel.setEnabled(busy)
        self.btn_scan.setEnabled(not busy and self.source_root is not None)
        self.btn_folder.setEnabled(not busy)

    def _on_scan_progress(self, i: int, n: int, name: str, _p) -> None:
        self.progress.setRange(0, max(n, 1))
        self.progress.setValue(i)
        self.progress.setFormat(f"{i}/{n} · {name}")

    def _on_scan_done(self, inv) -> None:
        self._cache.clear()
        self.state.set_inventory(inv)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(1, min(self.table.columnWidth(1), 360))
        if inv.items:
            self.table.selectRow(0)

    def _on_task_failed(self, code: str, msg: str) -> None:
        QMessageBox.warning(self, "Error", msg)

    def _update_summary(self) -> None:
        inv = self.state.inventory
        if not inv:
            return
        items = inv.items
        ok = sum(i.ok for i in items)
        dups = sum(1 for i in items if i.duplicate_of)
        appr = len(self.state.approved_items())
        need = sum(1 for i in self.state.approved_items() if not self.state.is_ready(i))
        parts = [f"{len(items)} imatges", f"{ok} aptes", f"{len(items) - ok} no aptes", f"{appr} aprovades"]
        if need:
            parts.append(f"{need} aprovades pendents de decidir composició")
        if dups:
            parts.append(f"{dups} duplicats exactes (no s'esborra res)")
        if inv.skipped_links:
            parts.append(f"{inv.skipped_links} enllaços/junctions omesos")
        if inv.ignored_files:
            parts.append(f"{inv.ignored_files} fitxers no d'imatge ignorats")
        if inv.cancelled:
            parts.insert(0, "INVENTARI CANCEL·LAT (parcial)")
        self.lbl_summary.setText(" · ".join(parts))

    # ---------- selecció i composició
    def selected_items(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [it for it in (self.model.item_at(r) for r in rows) if it is not None]

    def _on_current(self, cur: QModelIndex, _prev) -> None:
        it = self.model.item_at(cur.row()) if cur.isValid() else None
        self.state.set_current(it.rel_path if it else None)
        self._sync_controls()
        self._load_preview(it)

    def _sync_controls(self) -> None:
        it = self.state.item(self.state.current)
        enabled = bool(it and it.ok)
        for w in (self.rb_crop, self.rb_pad, self.sl_x, self.sl_y, self.btn_apply_sel, self.btn_approve, self.btn_compare):
            w.setEnabled(enabled)
        if not it:
            self.lbl_info.setText("")
            return
        d = self.state.decision(it.rel_path)
        for w, v in ((self.rb_crop, d.mode is FitMode.CROP), (self.rb_pad, d.mode is FitMode.PAD)):
            w.blockSignals(True)
            w.setChecked(v)
            w.blockSignals(False)
        for sl, v in ((self.sl_x, d.anchor[0]), (self.sl_y, d.anchor[1])):
            sl.blockSignals(True)
            sl.setValue(round(v * 100))
            sl.blockSignals(False)
        need = self.state.needs_composition(it) if it.ok else False
        self.rb_crop.setEnabled(enabled and need)
        self.rb_pad.setEnabled(enabled and need)
        tw, th = self.state.target()
        info = [f"Destinació {tw}×{th}."]
        if it.ok and not need:
            info.append("La proporció coincideix: no cal retall ni marges.")
        if it.ok and it.width >= tw and it.height >= th and (it.width, it.height) == (tw, th):
            info.append("Ja té la mida final: no es reescalarà.")
        elif it.ok and (it.width < tw or it.height < th):
            info.append("Cal ampliar: la mida de sortida no implica resolució nativa.")
        if not it.ok:
            info.append(f"No apta: {it.status.value}. {it.message}")
        if it.duplicate_of:
            info.append(f"Duplicat exacte de «{it.duplicate_of}».")
        self.lbl_info.setText(" ".join(info))

    def _on_decisions(self) -> None:
        self._update_summary()
        self._sync_controls()
        self.preview.update()

    def set_mode(self, mode: FitMode) -> None:
        it = self.state.item(self.state.current)
        if not it or not it.ok:
            return
        self.state.decision(it.rel_path).mode = mode
        self.state.decisions_changed.emit()

    def set_mode_selected(self, mode: FitMode) -> None:
        for it in self.selected_items():
            if it.ok and self.state.needs_composition(it):
                self.state.decision(it.rel_path).mode = mode
        self.state.decisions_changed.emit()

    def _on_anchor(self) -> None:
        it = self.state.item(self.state.current)
        if it and it.ok:
            self.state.decision(it.rel_path).anchor = (self.sl_x.value() / 100, self.sl_y.value() / 100)
            self.state.decisions_changed.emit()

    def apply_to_selected(self) -> None:
        it = self.state.item(self.state.current)
        if not it:
            return
        src = self.state.decision(it.rel_path)
        for other in self.selected_items():
            if other.ok and self.state.needs_composition(other):
                d = self.state.decision(other.rel_path)
                d.mode, d.anchor = src.mode, src.anchor
        self.state.decisions_changed.emit()

    def set_approved_selected(self, value: bool | None) -> None:
        sel = [i for i in self.selected_items() if i.ok]
        if not sel:
            return
        if value is None:  # commuta segons el primer
            value = not self.state.decision(sel[0].rel_path).approved
        for it in sel:
            self.state.decision(it.rel_path).approved = value
        self.state.decisions_changed.emit()

    # ---------- previsualització (una sola, en segon pla, amb memòria cau petita)
    def _load_preview(self, it) -> None:
        if it is None:
            self.preview.set_image(None, None)
            return
        if not it.ok:
            self.preview.set_image(None, None, f"No apta: {it.status.value}\n{it.message}")
            return
        if it.rel_path in self._cache:
            self._cache.move_to_end(it.rel_path)
            self.preview.set_image(it, self._cache[it.rel_path])
            return
        self.preview.set_image(None, None, "Carregant la previsualització…")
        if self.preview_task and self.preview_task.isRunning():
            self.preview_task.cancel()
        path, rel = it.abs_path, it.rel_path
        task = Task(lambda _p, _c: (rel, pil_to_qimage(load_preview(path, 1024))), self)
        task.succeeded.connect(self._on_preview)
        task.failed.connect(lambda _c, m: self.preview.set_image(None, None, m))
        task.delete_when_done(lambda t: self.preview_task is t and setattr(self, "preview_task", None))
        self.preview_task = task
        task.start()

    def _on_preview(self, payload) -> None:
        rel, qimg = payload
        pm = QPixmap.fromImage(qimg)
        self._cache[rel] = pm
        while len(self._cache) > 12:
            self._cache.popitem(last=False)
        if rel == self.state.current:
            self.preview.set_image(self.state.item(rel), pm)
