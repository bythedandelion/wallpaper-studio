"""Pestanya «Duplicats»: cerca fotos repetides (també amb mides diferents) i envia les còpies
marcades a la Paperera de reciclatge. Mai esborra definitivament i sempre en conserva una per grup."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import duplicates, errors
from ..imageio import load_preview
from .common import Task, human_bytes, pil_to_qimage

COLS = ["Eliminar", "Fitxer", "Dimensions", "Mida", "Modificada", "Semblança"]
ROLE_REL = Qt.ItemDataRole.UserRole


class PreviewBox(QWidget):
    def __init__(self, title: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(f"<b>{title}</b>")
        self.image = QLabel("—")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(200, 150)
        self.image.setStyleSheet("background:#121214")
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setProperty("role", "muted")
        lay.addWidget(self.title)
        lay.addWidget(self.image, 1)
        lay.addWidget(self.info)
        self._pm: QPixmap | None = None

    def set(self, pm: QPixmap | None, info: str) -> None:
        self._pm = pm
        self.info.setText(info)
        self._rescale()

    def _rescale(self) -> None:
        if self._pm is None or self._pm.isNull():
            self.image.setPixmap(QPixmap())
            self.image.setText("—")
            return
        self.image.setPixmap(self._pm.scaled(self.image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._rescale()


class DuplicatesTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.root: Path | None = None
        self.result: duplicates.DupResult | None = None
        self.task: Task | None = None
        self.preview_task: Task | None = None
        self.trash = None  # None = Paperera de reciclatge real; les proves n'hi injecten una altra
        self.confirm = True
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._photos: dict[str, duplicates.PhotoInfo] = {}
        self._updating = False
        self._build()

    # ---------- construcció
    def _build(self) -> None:
        top = QHBoxLayout()
        self.btn_folder = QPushButton("Tria la &carpeta…")
        self.btn_folder.clicked.connect(self.choose_folder)
        self.lbl_folder = QLabel("Cap carpeta seleccionada")
        self.lbl_folder.setProperty("role", "muted")
        self.chk_sub = QCheckBox("Inclou les subcarpetes")
        self.chk_sub.setChecked(True)
        self.btn_scan = QPushButton("Cerca &duplicats")
        self.btn_scan.clicked.connect(self.start_scan)
        self.btn_scan.setEnabled(False)
        self.btn_cancel = QPushButton("Cancel·la")
        self.btn_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        self.btn_cancel.setEnabled(False)
        for w in (self.btn_folder, self.lbl_folder):
            top.addWidget(w)
        top.addStretch(1)
        for w in (self.chk_sub, self.btn_scan, self.btn_cancel):
            top.addWidget(w)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_summary = QLabel(
            "Troba la mateixa foto encara que tingui una altra mida, format o compressió. "
            "Les eliminades van a la <b>Paperera de reciclatge</b> i se'n conserva sempre una per grup.")
        self.lbl_summary.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(COLS))
        self.tree.setHeaderLabels(COLS)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.currentItemChanged.connect(self._on_current)

        prev = QWidget()
        pl = QVBoxLayout(prev)
        pl.setContentsMargins(0, 0, 0, 0)
        self.pv_keep = PreviewBox("Es conserva")
        self.pv_sel = PreviewBox("Seleccionada")
        pl.addWidget(self.pv_keep, 1)
        pl.addWidget(self.pv_sel, 1)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.tree)
        split.addWidget(prev)
        split.setSizes([900, 450])

        bottom = QHBoxLayout()
        self.btn_suggested = QPushButton("Marca les &suggerides")
        self.btn_suggested.clicked.connect(lambda: self._mark_all(suggested_only=True))
        self.btn_clear = QPushButton("Desmarca-ho tot")
        self.btn_clear.clicked.connect(self._clear_marks)
        self.lbl_marked = QLabel("")
        self.btn_delete = QPushButton("Envia les marcades a la &paperera…")
        self.btn_delete.clicked.connect(self.delete_marked)
        for w in (self.btn_suggested, self.btn_clear):
            bottom.addWidget(w)
        bottom.addStretch(1)
        bottom.addWidget(self.lbl_marked)
        bottom.addWidget(self.btn_delete)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_summary)
        lay.addWidget(split, 1)
        lay.addLayout(bottom)
        self._update_marked()

    # ---------- cerca
    def choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Tria la carpeta on buscar fotos duplicades")
        if d:
            self.set_folder(Path(d))

    def set_folder(self, path: Path) -> None:
        self.root = Path(path)
        self.lbl_folder.setText(str(path))
        self.btn_scan.setEnabled(True)

    def start_scan(self) -> None:
        if not self.root or (self.task and self.task.isRunning()):
            return
        root, rec = self.root, self.chk_sub.isChecked()
        self.task = Task(lambda progress, cancel: duplicates.scan_duplicates(root, rec, cancel, progress), self)
        self.task.progress.connect(self._on_progress)
        self.task.succeeded.connect(self._on_scanned)
        self.task.failed.connect(self._on_failed)
        self.task.finished.connect(lambda: self._set_busy(False))
        self._set_busy(True)
        self.lbl_summary.setText("Analitzant… (hash de cada fitxer i empremta visual)")
        self.task.start()

    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.btn_cancel.setEnabled(busy)
        for w in (self.btn_folder, self.btn_scan, self.chk_sub, self.btn_suggested, self.btn_clear, self.btn_delete):
            w.setEnabled(not busy and (w is not self.btn_scan or self.root is not None))
        if not busy:
            self._update_marked()

    def _on_progress(self, i: int, n: int, rel: str, _p) -> None:
        self.progress.setRange(0, max(1, n))
        self.progress.setValue(i)
        self.lbl_summary.setText(f"Analitzant {i}/{n}: {rel}")

    def _on_failed(self, code: str, msg: str) -> None:
        self.lbl_summary.setText("Cerca cancel·lada." if code == errors.CANCELLED else f"Error: {msg}")

    def _on_scanned(self, res: duplicates.DupResult) -> None:
        self.result = res
        self._cache.clear()
        self._fill_tree()
        n_copies = sum(len(g.members) - 1 for g in res.groups)
        extra = []
        if res.failed:
            extra.append(f"{len(res.failed)} no s'han pogut llegir (vegeu el detall en passar el ratolí)")
        if res.unsupported:
            extra.append(f"{res.unsupported} fitxers d'altres formats no s'han analitzat (només PNG, JPEG i WebP)")
        if res.skipped_links:
            extra.append(f"{res.skipped_links} enllaços o junctions ignorats")
        self.lbl_summary.setText(
            f"{res.analysed} fotos analitzades · <b>{len(res.groups)} grups</b> amb {n_copies} còpies. "
            "Marcades automàticament: només les còpies exactes o la mateixa foto en una altra mida o compressió. "
            "Les «semblants» (ràfegues, edicions) revisa-les tu." + (" · " + " · ".join(extra) if extra else ""))
        self.lbl_summary.setToolTip("\n".join(f"{p.rel_path}: {p.error}" for p in res.failed[:50]))

    # ---------- arbre
    def _fill_tree(self) -> None:
        self._updating = True
        self.tree.clear()
        self._photos = {}
        for gi, g in enumerate(self.result.groups if self.result else [], 1):
            top = QTreeWidgetItem([f"Grup {gi}", f"{len(g.members)} fotos · {g.kind}", "", "", "", ""])
            top.setFirstColumnSpanned(False)
            f = top.font(1)
            f.setBold(True)
            top.setFont(1, f)
            top.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            for m in g.members:
                p = m.photo
                self._photos[p.rel_path] = p
                if m is g.members[0]:
                    sim = "millor còpia (suggerida per conservar)"
                elif m.exact:
                    sim = f"còpia exacta de «{Path(m.same_as).name}»"
                elif m.suggested_delete:
                    sim = f"mateixa foto que «{Path(m.same_as).name}» (altra mida o compressió)"
                elif m.distance <= duplicates.STRICT:
                    sim = "semblant: mateixa imatge amb un altre color o brillantor (edició?)"
                else:
                    sim = f"semblant: retall o contingut diferent (distància {m.distance})"
                it = QTreeWidgetItem(["", p.rel_path, f"{p.width} × {p.height}", human_bytes(p.size_bytes),
                                      datetime.fromtimestamp(p.mtime).strftime("%Y-%m-%d %H:%M"), sim])
                it.setData(0, ROLE_REL, p.rel_path)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(0, Qt.CheckState.Checked if m.suggested_delete else Qt.CheckState.Unchecked)
                it.setToolTip(1, str(p.path))
                top.addChild(it)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        for c in (0, 2, 3, 4, 5):
            self.tree.resizeColumnToContents(c)
        self._updating = False
        self._update_marked()

    def _members(self, top: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        return [top.child(i) for i in range(top.childCount())]

    def _all_members(self) -> list[QTreeWidgetItem]:
        return [c for i in range(self.tree.topLevelItemCount()) for c in self._members(self.tree.topLevelItem(i))]

    def marked(self) -> set[str]:
        return {it.data(0, ROLE_REL) for it in self._all_members() if it.checkState(0) == Qt.CheckState.Checked}

    def _on_item_changed(self, item: QTreeWidgetItem, col: int) -> None:
        if self._updating or col != 0 or item.parent() is None:
            return
        top = item.parent()
        if all(c.checkState(0) == Qt.CheckState.Checked for c in self._members(top)):
            self._updating = True
            item.setCheckState(0, Qt.CheckState.Unchecked)
            self._updating = False
            self.lbl_marked.setText("<span style='color:#ffcc66'>Cal conservar com a mínim una foto de cada grup.</span>")
            return
        self._update_marked()
        if self.tree.currentItem() is not None and self.tree.currentItem().parent() is top:
            self._on_current(self.tree.currentItem(), None)

    def _mark_all(self, suggested_only: bool) -> None:
        if not self.result:
            return
        self._updating = True
        sugg = {m.photo.rel_path for g in self.result.groups for m in g.members if m.suggested_delete}
        for it in self._all_members():
            it.setCheckState(0, Qt.CheckState.Checked if it.data(0, ROLE_REL) in sugg else Qt.CheckState.Unchecked)
        self._updating = False
        self._update_marked()

    def _clear_marks(self) -> None:
        self._updating = True
        for it in self._all_members():
            it.setCheckState(0, Qt.CheckState.Unchecked)
        self._updating = False
        self._update_marked()

    def _update_marked(self) -> None:
        m = self.marked() if self.result else set()
        total = sum(self._photos[r].size_bytes for r in m if r in self._photos)
        self.lbl_marked.setText(f"{len(m)} marcades · {human_bytes(total)}" if m else "Cap foto marcada")
        busy = bool(self.task and self.task.isRunning())
        self.btn_delete.setEnabled(bool(m) and not busy)

    # ---------- previsualització
    def _on_current(self, cur: QTreeWidgetItem | None, _prev) -> None:
        if cur is None:
            return
        top = cur.parent() or cur
        members = self._members(top)
        if not members:
            return
        keep = next((c for c in members if c.checkState(0) != Qt.CheckState.Checked), members[0])
        sel = cur if cur.parent() is not None else members[1] if len(members) > 1 else members[0]
        for box, it in ((self.pv_keep, keep), (self.pv_sel, sel)):
            p = self._photos.get(it.data(0, ROLE_REL))
            if p is None:
                continue
            state = "es marcarà per eliminar" if it.checkState(0) == Qt.CheckState.Checked else "es conserva"
            info = f"{p.rel_path}<br>{p.width} × {p.height} · {human_bytes(p.size_bytes)} · {state}"
            self._show(box, p, info)
        self.pv_sel.title.setText("<b>Seleccionada</b>")

    def _show(self, box: PreviewBox, p: duplicates.PhotoInfo, info: str) -> None:
        key = str(p.path)
        if key in self._cache:
            self._cache.move_to_end(key)
            box.set(self._cache[key], info)
            return
        box.set(None, info + "<br>Carregant…")
        task = Task(lambda _p, _c, path=p.path: (key, pil_to_qimage(load_preview(path, 900))), self)
        task.succeeded.connect(lambda payload, b=box, i=info: self._on_preview(b, i, payload))
        task.failed.connect(lambda _c, msg, b=box, i=info: b.set(None, f"{i}<br>No es pot previsualitzar: {msg}"))
        task.delete_when_done(lambda t: self.preview_task is t and setattr(self, "preview_task", None))
        self.preview_task = task
        task.start()

    def _on_preview(self, box: PreviewBox, info: str, payload) -> None:
        key, qimg = payload
        pm = QPixmap.fromImage(qimg)
        self._cache[key] = pm
        while len(self._cache) > 16:
            self._cache.popitem(last=False)
        box.set(pm, info)

    # ---------- eliminació
    def delete_marked(self) -> None:
        if not self.result or (self.task and self.task.isRunning()):
            return
        marked = self.marked()
        if not marked:
            return
        total = sum(self._photos[r].size_bytes for r in marked)
        if self.confirm:
            msg = (f"S'enviaran {len(marked)} fotos ({human_bytes(total)}) a la Paperera de reciclatge.\n\n"
                   "Es poden recuperar des de la paperera mentre no la buidis. De cada grup se'n conserva "
                   "com a mínim una, i abans d'eliminar-ne cap es comprova que no hagi canviat.\n\nVols continuar?")
            if QMessageBox.question(self, "Envia a la paperera", msg) != QMessageBox.StandardButton.Yes:
                return
        res, trash = self.result, self.trash
        self.task = Task(lambda _p, cancel: duplicates.delete_marked(res, marked, trash, cancel), self)
        self.task.succeeded.connect(self._on_deleted)
        self.task.failed.connect(self._on_failed)
        self.task.finished.connect(lambda: self._set_busy(False))
        self._set_busy(True)
        self.progress.setRange(0, 0)
        self.lbl_summary.setText("Enviant a la paperera…")
        self.task.start()

    def _on_deleted(self, rep: duplicates.DeleteReport) -> None:
        gone = set(rep.deleted)
        for g in self.result.groups:
            g.members = [m for m in g.members if m.photo.rel_path not in gone]
        self.result.groups = [g for g in self.result.groups if len(g.members) > 1]
        for r in gone:
            self._photos.pop(r, None)
        self._fill_tree()
        self._clear_marks()
        text = f"<b>{len(gone)} fotos enviades a la Paperera de reciclatge.</b>"
        if rep.failed:
            text += f" <span style='color:#ff8a80'>{len(rep.failed)} no s'han eliminat.</span>"
            QMessageBox.warning(self, "Algunes fotos no s'han eliminat",
                                "\n".join(f"{o.rel_path}: {o.message}" for o in rep.failed[:30]))
        self.lbl_summary.setText(text + f" Queden {len(self.result.groups)} grups.")
