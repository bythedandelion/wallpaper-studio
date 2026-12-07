"""Idiomes de la interfície: catàlegs complets i coherents, i preferència desada."""
import re
import string
from pathlib import Path

import pytest

from wallpaper_studio import config, i18n
from wallpaper_studio.batch import Outcome
from wallpaper_studio.geometry import FitMode
from wallpaper_studio.inventory import Status

PKG = Path(__file__).resolve().parents[1] / "wallpaper_studio"
EN = i18n.CATALOGS["en"]


def _fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def test_default_language_is_english():
    assert i18n.DEFAULT_LANGUAGE == "en"
    assert set(i18n.LANGUAGES) == set(i18n.CATALOGS) == {"en", "es", "ca"}


@pytest.mark.parametrize("lang", ["es", "ca"])
def test_languages_have_the_same_keys(lang):
    cat = i18n.CATALOGS[lang]
    assert sorted(set(EN) - set(cat)) == [], f"falten a {lang}"
    assert sorted(set(cat) - set(EN)) == [], f"sobren a {lang}"


@pytest.mark.parametrize("lang", ["en", "es", "ca"])
def test_placeholders_match_and_format(lang):
    for key, text in i18n.CATALOGS[lang].items():
        assert text.strip(), f"{lang}:{key} és buit"
        assert _fields(text) == _fields(EN[key]), f"{lang}:{key} té variables diferents de l'anglès"
        text.format(**{f: 1 for f in _fields(text)})  # cap clau trencada


def test_every_key_used_in_code_exists():
    used = set()
    for py in PKG.rglob("*.py"):
        if "locales" in py.parts:
            continue
        src = py.read_text("utf-8")
        used |= set(re.findall(r"""\btr\(\s*["']([a-z0-9_.]+)["']""", src))
        used |= set(re.findall(r"""\btr_in\([^,]+,\s*["']([a-z0-9_.]+)["']""", src))
    # claus construïdes en temps d'execució
    from wallpaper_studio.gui import compare, duplicates_tab, library, queue_tab
    from wallpaper_studio import engines, neural
    used |= {f"status.{s.name}" for s in Status} | {f"outcome.{o.name}" for o in Outcome}
    used |= {f"fitmode.{m.name}" for m in FitMode}
    used |= {f"library.col.{c}" for c in library.COLS} | {f"queue.col.{c}" for c in queue_tab.HEAD}
    used |= {f"dup.col.{c}" for c in duplicates_tab.COLS}
    used |= {e.name for e in (engines.LANCZOS, engines.BICUBIC, engines.ORIGINAL_VIEW)}
    used |= {label for _f, label in neural.MODELS.values()}
    used |= {k for k, _z in compare.ZOOMS if not k.endswith(" %")}
    assert len(used) > 200
    assert sorted(used - set(EN)) == []


def test_tr_falls_back_and_formats():
    i18n.set_language("ca")
    assert i18n.tr("batch.completed") == "Completat"
    assert i18n.tr("queue.processing_n", i=1, n=3, name="a.png") == "Processant 1/3: a.png"
    assert i18n.tr_in("es", "batch.completed") == "Completado"
    assert i18n.tr("clau.inexistent") == "clau.inexistent"
    i18n.set_language("fr")  # desconegut: anglès
    assert i18n.language() == "en" and i18n.tr("batch.completed") == "Completed"


def test_core_messages_follow_the_language():
    from wallpaper_studio import engines, limits
    i18n.set_language("es")
    assert engines.BICUBIC.label == "Bicúbico (Pillow)"
    assert Outcome.PENDING.label == "pendiente (no procesada)" and Outcome.PENDING.value == "pendent (no processada)"
    with pytest.raises(Exception) as e:
        limits.custom_target(10, 10)
    assert "El tamaño debe estar entre" in e.value.message


def test_language_preference_is_saved_and_restored():
    s, warn = config.load()  # sense fitxer: anglès
    assert warn is None and s.language == "en"
    config.save(config.Settings(language="ca"))
    assert config.load()[0].language == "ca"
    config.save(config.Settings(language="es", target_key="uhd"))
    s, _ = config.load()
    assert s.language == "es" and s.target_key == "uhd"


def test_unknown_language_falls_back_to_english():
    p = config.config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"settings": {"language": "klingon", "target_key": "fhd"}}', encoding="utf-8")
    s, _ = config.load()
    assert s.language == "en" and s.target_key == "fhd"


def test_old_config_without_language_opens_in_english():
    p = config.config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"version": 1, "settings": {"target_key": "uhd"}}', encoding="utf-8")
    s, warn = config.load()
    assert warn is None and s.language == "en" and s.target_key == "uhd"


# ---------------------------------------------------------------- GUI


def _visible_texts(w) -> list[str]:
    """Textos que l'usuari veu a la finestra: pestanyes, botons, etiquetes, grups, combos i capçaleres."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QHeaderView, QLabel, QTabWidget

    out = []
    for t in w.findChildren(QTabWidget):
        out += [t.tabText(i) for i in range(t.count())]
    out += [b.text() for b in w.findChildren(QAbstractButton)]
    out += [lab.text() for lab in w.findChildren(QLabel)]
    out += [g.title() for g in w.findChildren(QGroupBox)]
    for c in w.findChildren(QComboBox):
        out += [c.itemText(i) for i in range(c.count())]
    for h in w.findChildren(QHeaderView):
        m = h.model()
        if m is not None and h.orientation() == Qt.Orientation.Horizontal:
            out += [str(m.headerData(i, Qt.Orientation.Horizontal)) for i in range(h.count())]
    return [x for x in out if x]


@pytest.mark.gui
@pytest.mark.parametrize("lang", ["en", "es", "ca"])
def test_main_window_in_each_language(qtbot, lang):
    from wallpaper_studio.gui.app import MainWindow

    i18n.set_language(lang)
    w = MainWindow(config.Settings(language=lang))
    qtbot.addWidget(w)
    cat = i18n.CATALOGS[lang]
    assert [w.tabs.tabText(i) for i in range(w.tabs.count())] == [
        cat[f"app.tab.{k}"] for k in ("library", "compare", "queue", "settings", "duplicates")]
    assert w.statusBar().currentMessage() == cat["app.status.ready"]
    # cap text visible és exclusiu d'un altre idioma (és a dir, no ha quedat res sense traduir)
    texts = set(_visible_texts(w))
    for other in i18n.CATALOGS:
        if other == lang:
            continue
        foreign = set(i18n.CATALOGS[other].values()) - set(cat.values())
        assert not texts & foreign, f"textos en {other} dins la interfície en {lang}: {texts & foreign}"
    assert w.settings.language.currentData() == lang


@pytest.mark.gui
def test_settings_tab_saves_language(qtbot):
    from wallpaper_studio.gui.app import MainWindow

    w = MainWindow(config.load()[0])
    qtbot.addWidget(w)
    tab = w.settings
    assert tab.language.currentData() == "en"
    assert [tab.language.itemText(i) for i in range(tab.language.count())] == ["English", "Español", "Català"]
    shown = []
    tab.language_notice = shown.append  # sense diàleg modal
    tab.language.setCurrentIndex(tab.language.findData("ca"))
    tab.save()
    assert shown == ["ca"]
    assert config.load()[0].language == "ca"
    assert i18n.language() == "en"  # no canvia en calent: s'aplica en reiniciar
    assert w.tabs.tabText(0) == "1 · &Library"


@pytest.mark.gui
def test_qt_translations_installed_for_spanish_and_catalan(qapp):
    from wallpaper_studio.gui.app import install_qt_translations

    assert install_qt_translations(qapp, "en") is None
    for lang in ("es", "ca"):
        t = install_qt_translations(qapp, lang)
        assert t is not None
        qapp.removeTranslator(t)
