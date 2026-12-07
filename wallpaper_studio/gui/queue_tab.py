"""Pestanya Cua i resultats: confirmació explícita, progrés real, cancel·lació i resum."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QProgressBar,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .. import engines, errors
from ..batch import BatchConfig, Job, Outcome, run_batch
from ..export import check_output_dir
from .common import AppState, Task

HEAD = ["Fitxer", "Composició", "Estat", "Sortida", "Temps", "Missatge"]
COLORS = {Outcome.DONE: QColor(140, 220, 140), Outcome.FAILED: QColor(255, 138, 128), Outcome.PENDING: QColor(200, 200, 200)}


class QueueTab(QWidget):
    def __init__(self, state: AppState, source_root_fn) -> None:
        super().__init__()
        self.state = state
        self.source_root_fn = source_root_fn  # retorna la carpeta d'origen inventariada
        self.task: Task | None = None
        self.summary = None
        self.confirm = True  # els tests el desactiven; l'usuari sempre veu la confirmació

        self.btn_out = QPushButton("Tria la carpeta de &sortida…")
        self.btn_out.clicked.connect(self.choose_out)
        self.lbl_out = QLabel("Cap carpeta de sortida")
        self.lbl_out.setProperty("role", "muted")
        self.lbl_out_warn = QLabel("")
        self.lbl_out_warn.setProperty("role", "warn")
        self.lbl_out_warn.setWordWrap(True)
        self.engine = QComboBox()
        self.engine.setAccessibleName("Motor del lot")
        self._fill_engines()
        self.lbl_cfg = QLabel("")
        self.lbl_cfg.setWordWrap(True)
        self.btn_start = QPushButton("&Inicia el lot…")
        self.btn_start.setDefault(True)
        self.btn_start.clicked.connect(self.start)
        self.btn_cancel = QPushButton("&Cancel·la")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel)
        self.btn_open = QPushButton("Obre la carpeta de sortida")
        self.btn_open.setEnabled(False)
        self.btn_open.clicked.connect(lambda: self.state.out_dir and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.state.out_dir))))
        self.progress = QProgressBar()
        self.progress.setFormat("%v/%m")
        self.lbl_status = QLabel("Aprova imatges a la Biblioteca per afegir-les a la cua.")
        self.lbl_status.setWordWrap(True)

        self.table = QTableWidget(0, len(HEAD))
        self.table.setHorizontalHeaderLabels(HEAD)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAccessibleName("Cua del lot")

        r1 = QHBoxLayout()
        r1.addWidget(self.btn_out)
        r1.addWidget(self.lbl_out, 1)
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Motor:"))
        r2.addWidget(self.engine)
        r2.addWidget(self.lbl_cfg, 1)
        r3 = QHBoxLayout()
        for w in (self.btn_start, self.btn_cancel, self.btn_open):
            r3.addWidget(w)
        r3.addStretch(1)
        lay = QVBoxLayout(self)
        for x in (r1, self.lbl_out_warn, r2, r3, self.progress, self.lbl_status, self.table):
            (lay.addLayout if isinstance(x, QHBoxLayout) else lay.addWidget)(x)
        lay.setStretchFactor(self.table, 1)

        state.decisions_changed.connect(self.refresh)
        state.inventory_changed.connect(self.refresh)
        state.settings_changed.connect(self._on_settings)
        self.refresh()

    def _fill_engines(self) -> None:
        self.engine.clear()
        for e in engines.all_engines(exportable_only=True):
            ok, why = e.availability()
            self.engine.addItem(e.label + (" · NEURONAL" if e.neural else "") + ("" if ok else f" (no disponible: {why})"), e.id)
        self.engine.setCurrentIndex(max(0, self.engine.findData(self.state.settings.engine_id)))

    def _on_settings(self) -> None:
        self.engine.setCurrentIndex(max(0, self.engine.findData(self.state.settings.engine_id)))
        self.refresh()

    # ---------- destinació
    def choose_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Tria la carpeta on desar els fons de pantalla")
        if d:
            self.set_out_dir(Path(d))

    def set_out_dir(self, path: Path) -> None:
        self.state.out_dir = Path(path)
        self.lbl_out.setText(str(path))
        self._check_out()
        self.refresh()

    def _check_out(self) -> bool:
        self.lbl_out_warn.setText("")
        if not self.state.out_dir:
            return False
        try:
            warns = check_output_dir(self.state.out_dir, self.source_root_fn())
            self.lbl_out_warn.setText(" ".join(warns))
            return True
        except errors.WSError as e:
            self.lbl_out_warn.setText(e.message)
            return False

    # ---------- cua
    def refresh(self) -> None:
        if (self.task and self.task.isRunning()) or getattr(self, "_keep_results", False):
            return
        s = self.state.settings
        tw, th = self.state.target()
        sharp = "nitidesa desactivada" if not s.sharpen_enabled else f"nitidesa r={s.sharpen_radius} {s.sharpen_percent}%"
        pol = "convertir a sRGB" if s.color_policy == "srgb" else "conservar el perfil original"
        self.lbl_cfg.setText(f"Mida {tw}×{th} · {sharp} · color: {pol} · marges {s.pad_color} · PNG")
        items = self.state.approved_items()
        self.table.setRowCount(len(items))
        not_ready = 0
        for r, it in enumerate(items):
            ready = self.state.is_ready(it)
            not_ready += not ready
            d = self.state.decision(it.rel_path)
            comp = "Coincideix" if not self.state.needs_composition(it) else {None: "CAL DECIDIR"}.get(d.mode, d.mode.value if d.mode else "")
            for c, v in enumerate([it.rel_path, comp, "A la cua" if ready else "Bloquejada: cal decidir composició", "", "", ""]):
                self.table.setItem(r, c, QTableWidgetItem(v))
        self.progress.setRange(0, max(1, len(items)))
        self.progress.setValue(0)
        ok_out = self._check_out()
        self.btn_start.setEnabled(bool(items) and not_ready == 0 and ok_out)
        if not items:
            self.lbl_status.setText("Aprova imatges a la Biblioteca per afegir-les a la cua.")
        elif not_ready:
            self.lbl_status.setText(f"{not_ready} imatges aprovades necessiten que triïs Retall o Marges.")
        elif not ok_out:
            self.lbl_status.setText("Tria una carpeta de sortida diferent de la d'origen.")
        else:
            self.lbl_status.setText(f"{len(items)} imatges a punt. Prem «Inicia el lot…» per confirmar-ho.")

    def start(self) -> None:
        items = [i for i in self.state.approved_items() if self.state.is_ready(i)]
        root = self.source_root_fn()
        if not items or not root or not self._check_out():
            return
        s = self.state.settings
        try:
            cfg = BatchConfig(root, self.state.out_dir, self.state.target(), self.engine.currentData(),
                              s.color_policy, s.pad_rgb(), s.sharpen())
            eng = engines.get(cfg.engine_id)
        except errors.WSError as e:
            QMessageBox.warning(self, "No es pot iniciar", e.message + (f"\n{e.detail}" if e.detail else ""))
            return
        if self.confirm:
            msg = (f"Es processaran {len(items)} imatges aprovades.\n\nMotor: {eng.label}"
                   f"{' (NEURONAL: reconstrucció estimada)' if eng.neural else ''}\n"
                   f"Mida: {cfg.target[0]}×{cfg.target[1]} PNG\nDestinació: {cfg.out_dir}\n\n"
                   "Els originals no es modifiquen. Vols continuar?")
            if QMessageBox.question(self, "Confirma el lot", msg) != QMessageBox.StandardButton.Yes:
                return
        jobs = [Job(i, self.state.decision(i.rel_path).mode, self.state.decision(i.rel_path).anchor) for i in items]
        self._row = {j.item.rel_path: r for r, j in enumerate(jobs)}
        self.table.setRowCount(len(jobs))
        for r, j in enumerate(jobs):
            for c, v in enumerate([j.item.rel_path, j.mode.value if j.mode else "Coincideix", "Pendent", "", "", ""]):
                self.table.setItem(r, c, QTableWidgetItem(v))
        self.progress.setRange(0, len(jobs))
        self.progress.setValue(0)
        self.task = Task(lambda progress, cancel: run_batch(jobs, cfg, cancel, progress), self)
        self.task.progress.connect(self._on_progress)
        self.task.succeeded.connect(self._on_done)
        self.task.failed.connect(self._on_failed)
        self.task.finished.connect(lambda: self._set_running(False))
        self._set_running(True)
        self.lbl_status.setText("Processant…")
        self.task.start()

    def cancel(self) -> None:
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.btn_cancel.setEnabled(False)
            self.lbl_status.setText("Cancel·lant: s'acaba l'element en curs i la resta queda pendent…")

    def _set_running(self, running: bool) -> None:
        self.btn_cancel.setEnabled(running)
        self.btn_start.setEnabled(not running)
        self.btn_out.setEnabled(not running)
        self.engine.setEnabled(not running)
        self.btn_open.setEnabled(not running and self.state.out_dir is not None)

    def _on_progress(self, i: int, n: int, rel: str, res) -> None:
        self.progress.setValue(i)
        r = self._row.get(rel)
        if r is None:
            return
        if res is None:
            self.table.setItem(r, 2, QTableWidgetItem("Processant…"))
            if not (self.task and self.task.cancel_event.is_set()):
                self.lbl_status.setText(f"Processant {i + 1}/{n}: {rel}")
            return
        self._fill_row(r, res)

    def _fill_row(self, r: int, res) -> None:
        vals = {2: res.outcome.value, 3: res.out_name, 4: f"{res.seconds:.2f} s" if res.seconds else "",
                5: res.error_message or " · ".join(res.warnings)}
        if res.composition:
            vals[1] = res.composition
        for c, v in vals.items():
            item = QTableWidgetItem(v)
            if c == 2:
                item.setForeground(COLORS[res.outcome])
            self.table.setItem(r, c, item)

    def _on_done(self, summary) -> None:
        self.summary = summary
        for res in summary.results:
            if res.rel_path in self._row:
                self._fill_row(self._row[res.rel_path], res)
        self.table.resizeColumnsToContents()
        # Les completades es desaproven; les que han fallat o han quedat pendents continuen
        # aprovades, de manera que tornar a prémer «Inicia el lot…» només les reprocessa.
        for res in summary.results:
            if res.outcome is Outcome.DONE:
                self.state.decision(res.rel_path).approved = False
        self._keep_results = True  # el refresc següent no esborra la taula de resultats
        try:
            self.state.decisions_changed.emit()
        finally:
            self._keep_results = False
        rep = summary.report_paths[0].name if summary.report_paths else "—"
        left = summary.count(Outcome.FAILED) + summary.count(Outcome.PENDING)
        retry = (f" Les {left} no completades continuen aprovades: canvia el motor si cal i torna a iniciar el lot."
                 if left else "")
        self.lbl_status.setText(
            f"<b>{summary.status_label}</b>: {summary.count(Outcome.DONE)} completades, "
            f"{summary.count(Outcome.FAILED)} amb error, {summary.count(Outcome.PENDING)} pendents. Informe: {rep}.{retry}")

    def _on_failed(self, code: str, msg: str) -> None:
        self.lbl_status.setText(f"<span style='color:#ff8a80'>El lot no s'ha pogut executar: {msg}</span>")
