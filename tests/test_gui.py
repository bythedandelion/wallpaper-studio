"""Proves mínimes de GUI (Qt offscreen). Comproven el flux real, no mocks del nucli."""
import time

import pytest
from PySide6.QtCore import QElapsedTimer, Qt, QTimer

from conftest import gradient
from wallpaper_studio import engines, fsutil
from wallpaper_studio.batch import Outcome
from wallpaper_studio.geometry import FitMode
from wallpaper_studio.gui.app import MainWindow

pytestmark = pytest.mark.gui


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def _inventory(qtbot, w, src):
    w.library.set_source(src)
    w.library.start_scan()
    qtbot.waitUntil(lambda: w.state.inventory is not None and not w.library.task.isRunning(), timeout=20_000)


def test_inventory_approve_and_batch(qtbot, win, src_dir, out_dir):
    gradient(1920, 1080).save(src_dir / "a ñ.png")
    gradient(1000, 1000).save(src_dir / "quadrada.png")
    before = {p.name: fsutil.sha256_file(p) for p in src_dir.iterdir()}
    _inventory(qtbot, win, src_dir)
    assert win.library.model.rowCount() == 2
    # selecciona totes i aprova amb la drecera Espai
    win.library.table.setFocus()
    win.library.table.selectAll()
    qtbot.keyClick(win.library.table, Qt.Key.Key_Space)
    assert len(win.state.approved_items()) == 2
    win.queue.set_out_dir(out_dir)
    assert not win.queue.btn_start.isEnabled()  # la quadrada encara no té composició
    win.state.decision("quadrada.png").mode = FitMode.PAD
    win.state.decisions_changed.emit()
    assert win.queue.btn_start.isEnabled()
    win.queue.confirm = False
    win.queue.start()
    qtbot.waitUntil(lambda: win.queue.summary is not None, timeout=30_000)
    assert win.queue.summary.count(Outcome.DONE) == 2
    assert "Completed" in win.queue.lbl_status.text()
    assert {p.name: fsutil.sha256_file(p) for p in src_dir.iterdir()} == before


def test_gui_stays_responsive_and_cancel_is_reported(qtbot, win, src_dir, out_dir):
    for i in range(8):
        gradient(3000, 1688).save(src_dir / f"{i}.png")
    _inventory(qtbot, win, src_dir)
    for it in win.state.inventory.items:
        d = win.state.decision(it.rel_path)
        d.approved, d.mode = True, FitMode.CROP
    win.state.decisions_changed.emit()
    win.queue.set_out_dir(out_dir)
    win.queue.confirm = False

    gaps = []
    clock = QElapsedTimer()
    clock.start()
    last = [clock.elapsed()]

    def tick():
        now = clock.elapsed()
        gaps.append(now - last[0])
        last[0] = now

    timer = QTimer()
    timer.setInterval(20)
    timer.timeout.connect(tick)
    timer.start()
    win.queue.start()
    qtbot.waitUntil(lambda: win.queue.progress.value() >= 2, timeout=60_000)
    qtbot.mouseClick(win.queue.btn_cancel, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: win.queue.summary is not None, timeout=60_000)
    timer.stop()
    s = win.queue.summary
    assert s.cancelled and "Cancelled" in win.queue.lbl_status.text()
    assert s.count(Outcome.PENDING) >= 1 and s.count(Outcome.DONE) >= 2
    assert len(list(out_dir.glob("*.png"))) == s.count(Outcome.DONE)
    # el fil de la interfície continua atenent esdeveniments mentre es processa
    assert len(gaps) > 10 and max(gaps) < 300, f"pausa màxima {max(gaps)} ms"


def test_compare_renders_both_panes(qtbot, win, src_dir):
    gradient(1280, 720).save(src_dir / "a.png")
    _inventory(qtbot, win, src_dir)
    win.library.table.selectRow(0)
    win.tabs.setCurrentWidget(win.compare)
    qtbot.waitUntil(lambda: not win.compare.a.view.item.pixmap().isNull()
                    and not win.compare.b.view.item.pixmap().isNull(), timeout=20_000)
    assert win.compare.a.view.item.pixmap().width() == 2560
    assert "Neural reconstruction: No" in win.compare.b.info.text()
    win.compare.zoom.setCurrentIndex(1)  # 100 %
    dpr = win.compare.a.view.devicePixelRatioF()
    assert abs(win.compare.a.view.transform().m11() - 1 / dpr) < 1e-9
    assert win.compare.a.view.item.transformationMode() == Qt.TransformationMode.FastTransformation
    # mateix viewport a les dues vistes: la sincronia mostra la mateixa zona
    assert win.compare.a.view.viewport().size() == win.compare.b.view.viewport().size()
    win.compare.a.view.horizontalScrollBar().setValue(700)
    assert win.compare.b.view.horizontalScrollBar().value() == 700


def test_rerender_after_finished_task(qtbot, win, src_dir):
    """Regressió: la tasca acabada s'alliberava (deleteLater) però en quedava la referència;
    el render següent cridava isRunning() sobre un objecte esborrat."""
    gradient(1280, 720).save(src_dir / "a.png")
    _inventory(qtbot, win, src_dir)
    win.library.table.selectRow(0)
    win.tabs.setCurrentWidget(win.compare)
    qtbot.waitUntil(lambda: not win.compare.b.view.item.pixmap().isNull(), timeout=20_000)
    qtbot.waitUntil(lambda: not win.compare._tasks, timeout=20_000)  # referències alliberades
    combo = win.compare.b.combo
    other = "bicubic" if combo.currentData() != "bicubic" else "lanczos"
    combo.setCurrentIndex(combo.findData(other))
    label = engines.get(other).label
    qtbot.waitUntil(lambda: f"<b>{label}</b>" in win.compare.b.info.text(), timeout=20_000)
    qtbot.waitUntil(lambda: not win.compare._tasks, timeout=20_000)


def test_output_same_as_source_blocks_start(qtbot, win, src_dir):
    gradient(1920, 1080).save(src_dir / "a.png")
    _inventory(qtbot, win, src_dir)
    win.state.decision("a.png").approved = True
    win.state.decisions_changed.emit()
    win.queue.set_out_dir(src_dir)
    assert not win.queue.btn_start.isEnabled()
    assert "same as the source" in win.queue.lbl_out_warn.text()


def _neural_ok():
    from wallpaper_studio import neural
    return neural.OnnxSREngine("realesr-general-x4v3", "dml").availability()


@pytest.mark.skipif(not _neural_ok()[0], reason=f"motor neuronal no disponible: {_neural_ok()[1]}")
def test_compare_labels_neural_reconstruction(qtbot, win, src_dir):
    gradient(640, 360).save(src_dir / "a.png")
    _inventory(qtbot, win, src_dir)
    win.library.table.selectRow(0)
    win.tabs.setCurrentWidget(win.compare)
    combo = win.compare.b.combo
    combo.setCurrentIndex(combo.findData("realesr-general-x4v3-dml"))
    try:
        qtbot.waitUntil(lambda: "YES" in win.compare.b.info.text(), timeout=60_000)
    except Exception:
        pytest.fail(f"text de la vista: {win.compare.b.info.text()!r}")
    assert "estimated reconstruction" in win.compare.b.info.text()
    assert "NEURAL" in combo.currentText()


def test_finished_batch_unapproves_done_and_keeps_failed(qtbot, win, src_dir, out_dir):
    gradient(1920, 1080).save(src_dir / "bona.png")
    gradient(1920, 1080).save(src_dir / "canviada.png")
    _inventory(qtbot, win, src_dir)
    for it in win.state.inventory.items:
        win.state.decision(it.rel_path).approved = True
    win.state.decisions_changed.emit()
    gradient(1920, 1080, "RGBA").save(src_dir / "canviada.png")  # canvia després de l'inventari: fallarà
    win.queue.set_out_dir(out_dir)
    win.queue.confirm = False
    win.queue.start()
    qtbot.waitUntil(lambda: win.queue.summary is not None and not win.queue.task.isRunning(), timeout=30_000)
    assert not win.state.decision("bona.png").approved
    assert win.state.decision("canviada.png").approved
    assert [i.rel_path for i in win.state.approved_items()] == ["canviada.png"]
    # la taula de resultats es manté (no s'ha substituït per la cua nova)
    states = {win.queue.table.item(r, 0).text(): win.queue.table.item(r, 2).text()
              for r in range(win.queue.table.rowCount())}
    assert states == {"bona.png": Outcome.DONE.label, "canviada.png": Outcome.FAILED.label}
    assert "still approved" in win.queue.lbl_status.text()
    # la biblioteca reflecteix el canvi a la casella
    m = win.library.model
    checks = {m.index(r, 1).data(): m.index(r, 0).data(Qt.ItemDataRole.CheckStateRole) for r in range(m.rowCount())}
    assert checks["bona.png"] in (Qt.CheckState.Unchecked, Qt.CheckState.Unchecked.value)
    assert checks["canviada.png"] in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)


def test_library_lists_matching_aspect_first(qtbot, win, src_dir):
    gradient(1600, 1200).save(src_dir / "a quatre-terços.png")  # cal decidir
    gradient(1920, 1080).save(src_dir / "b setze-novens.png")  # coincideix
    (src_dir / "c malmesa.png").write_bytes(b"no es una imatge")  # no apta
    gradient(1000, 1000).save(src_dir / "d quadrada.png")  # cal decidir
    gradient(3840, 2160).save(src_dir / "e uhd.png")  # coincideix
    _inventory(qtbot, win, src_dir)
    m = win.library.model
    order = [m.index(r, 1).data() for r in range(m.rowCount())]
    assert order == ["b setze-novens.png", "e uhd.png", "a quatre-terços.png", "d quadrada.png", "c malmesa.png"]
    # seleccionar per posició ha de correspondre a les imatges que es veuen a cada fila
    win.library.table.setFocus()
    win.library.table.selectRow(2)
    assert [i.rel_path for i in win.library.selected_items()] == ["a quatre-terços.png"]
    assert win.state.current == "a quatre-terços.png"
    win.library.table.clearSelection()
    for r in (2, 3):
        win.library.table.selectionModel().select(
            m.index(r, 0), win.library.table.selectionModel().SelectionFlag.Select
            | win.library.table.selectionModel().SelectionFlag.Rows)
    qtbot.keyClick(win.library.table, Qt.Key.Key_Space)
    assert sorted(i.rel_path for i in win.state.approved_items()) == ["a quatre-terços.png", "d quadrada.png"]


def test_duplicates_tab_scan_guard_and_delete(qtbot, win, src_dir, tmp_path):
    import shutil

    from conftest import photo
    from PIL import ImageEnhance

    base = photo(7, 1600, 1000)
    base.save(src_dir / "a gran.png")
    base.resize((800, 500)).save(src_dir / "b petita.jpg", quality=85)
    ImageEnhance.Brightness(base).enhance(1.2).save(src_dir / "c editada.png")
    photo(8).save(src_dir / "d altra.png")
    tab = win.duplicates
    trash_dir = tmp_path / "paperera"
    trash_dir.mkdir()
    tab.trash = lambda p: shutil.move(str(p), trash_dir / p.name)
    tab.confirm = False
    win.tabs.setCurrentWidget(tab)
    tab.set_folder(src_dir)
    tab.start_scan()
    qtbot.waitUntil(lambda: tab.result is not None and not tab.task.isRunning(), timeout=30_000)
    assert tab.tree.topLevelItemCount() == 1
    assert tab.marked() == {"b petita.jpg"}  # l'editada no es marca sola
    # no deixa marcar totes les d'un grup
    items = {it.data(0, Qt.ItemDataRole.UserRole): it for it in tab._all_members()}
    items["c editada.png"].setCheckState(0, Qt.CheckState.Checked)
    items["a gran.png"].setCheckState(0, Qt.CheckState.Checked)
    assert items["a gran.png"].checkState(0) == Qt.CheckState.Unchecked
    assert "At least one" in tab.lbl_marked.text()
    # previsualització de la seleccionada
    tab.tree.setCurrentItem(items["b petita.jpg"])
    qtbot.waitUntil(lambda: tab.pv_sel._pm is not None and tab.pv_keep._pm is not None, timeout=20_000)
    tab.delete_marked()
    qtbot.waitUntil(lambda: not tab.task.isRunning() and "recycle bin" in tab.lbl_summary.text().lower(), timeout=20_000)
    assert sorted(p.name for p in trash_dir.iterdir()) == ["b petita.jpg", "c editada.png"]
    assert sorted(p.name for p in src_dir.iterdir()) == ["a gran.png", "d altra.png"]
    assert tab.tree.topLevelItemCount() == 0  # el grup ja no té duplicats
