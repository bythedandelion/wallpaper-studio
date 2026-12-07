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

from .. import __version__, config, engines, errors, i18n, limits
from ..i18n import tr
from ..pipeline import Sharpen
from .common import AppState


class SettingsTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.confirm = True  # els tests el desactiven
        s = state.settings

        self.target = QComboBox()
        for k, t in limits.PRESETS.items():
            self.target.addItem(t.label + (tr("settings.default_suffix") if k == limits.DEFAULT_PRESET else ""), k)
        self.target.addItem(tr("settings.custom"), "custom")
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
            self.engine.addItem(e.label + (tr("engine.neural_tag") if e.neural else ""), e.id)
        self.policy = QComboBox()
        self.policy.addItem(tr("settings.policy.srgb"), "srgb")
        self.policy.addItem(tr("settings.policy.preserve"), "preserve")
        self.btn_color = QPushButton()
        self.btn_color.clicked.connect(self._pick_color)
        self.chk_sub = QCheckBox(tr("settings.chk.subfolders"))

        self.chk_sharp = QCheckBox(tr("settings.chk.sharpen"))
        self.sr, self.sp, self.st = QDoubleSpinBox(), QSpinBox(), QSpinBox()
        self.sr.setRange(*Sharpen.RADIUS_RANGE)
        self.sr.setSingleStep(0.1)
        self.sp.setRange(*Sharpen.PERCENT_RANGE)
        self.st.setRange(*Sharpen.THRESHOLD_RANGE)

        form = QFormLayout()
        form.addRow(tr("settings.form.size"), size_row)
        form.addRow(tr("settings.form.engine"), self.engine)
        form.addRow(tr("settings.form.policy"), self.policy)
        form.addRow(tr("settings.form.pad"), self.btn_color)
        form.addRow("", self.chk_sub)
        g1 = QGroupBox(tr("settings.group.output"))
        g1.setLayout(form)

        f2 = QFormLayout()
        f2.addRow("", self.chk_sharp)
        f2.addRow(tr("settings.form.radius"), self.sr)
        f2.addRow(tr("settings.form.amount"), self.sp)
        f2.addRow(tr("settings.form.threshold"), self.st)
        note = QLabel(tr("settings.sharpen_note"))
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        f2.addRow(note)
        g2 = QGroupBox(tr("settings.group.sharpen"))
        g2.setLayout(f2)

        self.btn_save = QPushButton(tr("settings.btn.save"))
        self.btn_save.clicked.connect(self.save)
        self.btn_reset = QPushButton(tr("settings.btn.reset"))
        self.btn_reset.clicked.connect(lambda: self._load(config.Settings()))
        brow = QHBoxLayout()
        brow.addWidget(self.btn_save)
        brow.addWidget(self.btn_reset)
        brow.addStretch(1)

        about = QLabel(
            f"Wallpaper Studio {__version__} · Python {platform.python_version()} · Pillow {PIL.__version__} · "
            f"PySide6 {PySide6.__version__} (Qt {qVersion()})<br>"
            + tr("settings.about.limits", mp=f"{limits.MAX_INPUT_PIXELS / 1e6:.0f}", mb=limits.MAX_INPUT_BYTES // 2**20)
            + "<br>" + tr("settings.about.config", path=config.config_path()))
        about.setWordWrap(True)
        about.setProperty("role", "muted")

        self.language = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setAccessibleName(tr("settings.form.language").rstrip(":"))
        lang_hint = QLabel(tr("settings.language_hint"))
        lang_hint.setProperty("role", "muted")
        lang_row = QHBoxLayout()
        lang_row.addWidget(self.language)
        lang_row.addWidget(lang_hint, 1)
        f0 = QFormLayout()
        f0.addRow(tr("settings.form.language"), lang_row)
        g0 = QGroupBox(tr("settings.group.interface"))
        g0.setLayout(f0)

        lay = QVBoxLayout(self)
        lay.addWidget(g0)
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
        c = QColorDialog.getColor(QColor(self._color), self, tr("settings.pad_dialog"))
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
        self.language.setCurrentIndex(max(0, self.language.findData(s.language)))
        self._toggle_custom()

    def language_notice(self, lang: str) -> None:
        """L'idioma no canvia en calent: s'avisa, ja en l'idioma triat, que s'aplicarà en reiniciar."""
        if self.confirm:
            QMessageBox.information(self, i18n.tr_in(lang, "settings.language_changed.title"),
                                    i18n.tr_in(lang, "settings.language_changed.text"))

    def collect(self) -> config.Settings:
        return config.Settings(
            target_key=self.target.currentData(), custom_width=self.cw.value(), custom_height=self.ch.value(),
            engine_id=self.engine.currentData(), color_policy=self.policy.currentData(), pad_color=self._color,
            sharpen_enabled=self.chk_sharp.isChecked(), sharpen_radius=round(self.sr.value(), 2),
            sharpen_percent=self.sp.value(), sharpen_threshold=self.st.value(), include_subfolders=self.chk_sub.isChecked(),
            language=self.language.currentData(),
        )

    def save(self) -> None:
        s = self.collect()
        try:
            s.target()
            config.save(s)
        except (errors.WSError, OSError) as e:
            QMessageBox.warning(self, tr("settings.title"), getattr(e, "message", str(e)))
            return
        old_language = self.state.settings.language
        self.state.settings = s
        self.state.settings_changed.emit()
        if s.language != old_language and s.language != i18n.language():
            self.language_notice(s.language)
