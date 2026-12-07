"""Pestanya Configuració."""
from __future__ import annotations

import platform

import PIL
import PySide6
from PySide6.QtCore import qVersion
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from .. import __version__, config, engines, errors, limits
from ..pipeline import Sharpen
from .common import AppState


class SettingsTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        s = state.settings

        self.target = QComboBox()
        for k, t in limits.PRESETS.items():
            self.target.addItem(t.label + (" (predeterminada)" if k == limits.DEFAULT_PRESET else ""), k)
        self.target.addItem("Personalitzada", "custom")
        self.cw, self.ch = QSpinBox(), QSpinBox()
        self.cw.setRange(limits.MIN_TARGET_W, limits.MAX_TARGET_W)
        self.ch.setRange(limits.MIN_TARGET_H, limits.MAX_TARGET_H)
        size_row = QHBoxLayout()
        size_row.addWidget(self.target)
        size_row.addWidget(self.cw)
        size_row.addWidget(QLabel("×"))
        size_row.addWidget(self.ch)
        self.target.currentIndexChanged.connect(self._toggle_custom)

        self.engine = QComboBox()
        for e in engines.all_engines(exportable_only=True):
            self.engine.addItem(e.label + (" · NEURONAL" if e.neural else ""), e.id)
        self.policy = QComboBox()
        self.policy.addItem("Convertir a sRGB i etiquetar sRGB (recomanat)", "srgb")
        self.policy.addItem("Conservar el perfil original sense convertir", "preserve")
        self.btn_color = QPushButton()
        self.btn_color.clicked.connect(self._pick_color)
        self.chk_sub = QCheckBox("Inclou les subcarpetes per defecte en inventariar")

        self.chk_sharp = QCheckBox("Activa la nitidesa per defecte als lots (desactivada: recomanat)")
        self.sr, self.sp, self.st = QDoubleSpinBox(), QSpinBox(), QSpinBox()
        self.sr.setRange(*Sharpen.RADIUS_RANGE)
        self.sr.setSingleStep(0.1)
        self.sp.setRange(*Sharpen.PERCENT_RANGE)
        self.st.setRange(*Sharpen.THRESHOLD_RANGE)

        form = QFormLayout()
        form.addRow("Mida de destinació:", size_row)
        form.addRow("Motor per defecte:", self.engine)
        form.addRow("Política de color:", self.policy)
        form.addRow("Color dels marges:", self.btn_color)
        form.addRow("", self.chk_sub)
        g1 = QGroupBox("Sortida")
        g1.setLayout(form)

        f2 = QFormLayout()
        f2.addRow("", self.chk_sharp)
        f2.addRow("Radi (px):", self.sr)
        f2.addRow("Intensitat (%):", self.sp)
        f2.addRow("Llindar:", self.st)
        note = QLabel("La nitidesa pot crear halos i reforçar el soroll. La versió sense filtres és la referència; "
                      "compara-la sempre al Comparador abans d'activar-la. No hi ha reducció de soroll.")
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        f2.addRow(note)
        g2 = QGroupBox("Nitidesa opcional (màscara de desenfocament limitada)")
        g2.setLayout(f2)

        self.btn_save = QPushButton("&Desa i aplica")
        self.btn_save.clicked.connect(self.save)
        self.btn_reset = QPushButton("Restableix els valors per defecte")
        self.btn_reset.clicked.connect(lambda: self._load(config.Settings()))
        brow = QHBoxLayout()
        brow.addWidget(self.btn_save)
        brow.addWidget(self.btn_reset)
        brow.addStretch(1)

        about = QLabel(
            f"Wallpaper Studio {__version__} · Python {platform.python_version()} · Pillow {PIL.__version__} · "
            f"PySide6 {PySide6.__version__} (Qt {qVersion()})<br>"
            f"Límits d'entrada: {limits.MAX_INPUT_PIXELS / 1e6:.0f} MP i {limits.MAX_INPUT_BYTES // 2**20} MB per fitxer. "
            f"Processament 100 % local, sense telemetria ni connexions de xarxa.<br>"
            f"Configuració (només preferències, cap ruta): {config.config_path()}")
        about.setWordWrap(True)
        about.setProperty("role", "muted")

        lay = QVBoxLayout(self)
        lay.addWidget(g1)
        lay.addWidget(g2)
        lay.addLayout(brow)
        lay.addStretch(1)
        lay.addWidget(about)
        self._load(s)

    def _toggle_custom(self) -> None:
        custom = self.target.currentData() == "custom"
        self.cw.setEnabled(custom)
        self.ch.setEnabled(custom)

    def _set_color(self, hexcol: str) -> None:
        self._color = hexcol
        self.btn_color.setText(hexcol)
        self.btn_color.setStyleSheet(f"QPushButton {{ background: {hexcol}; color: {'#000' if QColor(hexcol).lightness() > 128 else '#fff'}; }}")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "Color dels marges")
        if c.isValid():
            self._set_color(c.name())

    def _load(self, s: config.Settings) -> None:
        self.target.setCurrentIndex(max(0, self.target.findData(s.target_key)))
        self.cw.setValue(s.custom_width)
        self.ch.setValue(s.custom_height)
        self.engine.setCurrentIndex(max(0, self.engine.findData(s.engine_id)))
        self.policy.setCurrentIndex(max(0, self.policy.findData(s.color_policy)))
        self._set_color(s.pad_color)
        self.chk_sub.setChecked(s.include_subfolders)
        self.chk_sharp.setChecked(s.sharpen_enabled)
        self.sr.setValue(s.sharpen_radius)
        self.sp.setValue(s.sharpen_percent)
        self.st.setValue(s.sharpen_threshold)
        self._toggle_custom()

    def collect(self) -> config.Settings:
        return config.Settings(
            target_key=self.target.currentData(), custom_width=self.cw.value(), custom_height=self.ch.value(),
            engine_id=self.engine.currentData(), color_policy=self.policy.currentData(), pad_color=self._color,
            sharpen_enabled=self.chk_sharp.isChecked(), sharpen_radius=round(self.sr.value(), 2),
            sharpen_percent=self.sp.value(), sharpen_threshold=self.st.value(), include_subfolders=self.chk_sub.isChecked(),
        )

    def save(self) -> None:
        s = self.collect()
        try:
            s.target()
            config.save(s)
        except (errors.WSError, OSError) as e:
            QMessageBox.warning(self, "Configuració", getattr(e, "message", str(e)))
            return
        self.state.settings = s
        self.state.settings_changed.emit()
