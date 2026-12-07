"""Genera les captures de la documentació (docs/img/) amb imatges sintètiques.

Cap imatge real: totes surten de bench/testset.py (paisatge procedural, patrons). Executa:

    .\\.venv\\Scripts\\python.exe tools\\screenshots.py

Fa servir la plataforma Qt «offscreen» i les fonts de Windows; no obre cap finestra.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["WALLPAPER_STUDIO_CONFIG_DIR"] = tempfile.mkdtemp(prefix="ws-shots-cfg-")  # no toca la teva config

from PIL import Image, ImageEnhance  # noqa: E402
from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import testset  # noqa: E402
from wallpaper_studio import i18n  # noqa: E402
from wallpaper_studio.geometry import FitMode  # noqa: E402
from wallpaper_studio.gui.app import MainWindow  # noqa: E402
from wallpaper_studio.gui.common import STYLESHEET, dark_palette  # noqa: E402

OUT = ROOT / "docs" / "img"
i18n.set_language("ca")  # la guia (docs/GUIA.md) és en català: captures en català


def wait(app: QApplication, cond, timeout_ms: int = 60_000) -> None:
    t = QElapsedTimer()
    t.start()
    while not cond():
        if t.elapsed() > timeout_ms:
            raise TimeoutError("la GUI no ha respost a temps")
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)


def settle(app: QApplication, ms: int = 400) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def make_sources(src: Path, dups: Path) -> None:
    land = testset.landscape()
    land.save(src / "paisatge QHD.png")
    land.resize((1280, 720), Image.Resampling.LANCZOS).save(src / "paisatge petit.jpg", quality=90)
    land.crop((320, 0, 2240, 1440)).save(src / "paisatge 4-3.jpg", quality=90)
    testset.saturated().save(src / "colors.png")
    testset.grid_and_text().resize((1920, 1080), Image.Resampling.LANCZOS).save(src / "captura amb text.png")
    testset.zone_plate().crop((0, 0, 1440, 1440)).save(src / "patró quadrat.png")
    # carpeta de duplicats: la mateixa foto en mides i formats diferents, i una versió editada
    (dups / "vacances").mkdir()
    land.save(dups / "vacances" / "IMG_0001.png")
    land.resize((1920, 1080), Image.Resampling.LANCZOS).save(dups / "vacances" / "IMG_0001 (còpia).jpg", quality=85)
    land.resize((800, 450), Image.Resampling.LANCZOS).save(dups / "enviat per missatge.jpg", quality=70)
    ImageEnhance.Brightness(land).enhance(1.2).save(dups / "vacances" / "IMG_0001 editada.png")
    testset.saturated().save(dups / "colors.png")
    testset.saturated().save(dups / "colors - còpia.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # dins de bench/out (no versionat): així les captures no mostren cap ruta personal
    work = ROOT / "bench" / "out" / "demo"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    src, out, dups = work / "originals", work / "sortida", work / "fotos"
    for d in (src, out, dups):
        d.mkdir()
    make_sources(src, dups)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(STYLESHEET)
    w = MainWindow()
    w.resize(1500, 880)
    w.show()

    # 1. Biblioteca
    w.library.set_source(src)
    w.library.start_scan()
    wait(app, lambda: w.state.inventory is not None and not w.library.task.isRunning())
    for it in w.state.inventory.items:
        d = w.state.decision(it.rel_path)
        d.approved = it.ok
        if w.state.needs_composition(it):
            d.mode = FitMode.PAD if "quadrat" in it.rel_path else FitMode.CROP
    w.state.decisions_changed.emit()
    row = next(r for r in range(w.library.model.rowCount())
               if w.library.model.item_at(r).rel_path == "paisatge 4-3.jpg")
    w.library.table.selectRow(row)
    wait(app, lambda: w.library.preview.pixmap is not None)
    settle(app)
    w.grab().save(str(OUT / "1-biblioteca.png"))

    # 2. Comparador: Lanczos contra bicúbic a 200 % sobre la imatge petita (cal ampliar)
    row = next(r for r in range(w.library.model.rowCount())
               if w.library.model.item_at(r).rel_path == "paisatge petit.jpg")
    w.library.table.selectRow(row)
    w.tabs.setCurrentWidget(w.compare)
    a, b = w.compare.a.combo, w.compare.b.combo
    a.setCurrentIndex(a.findData("lanczos"))
    nn = "realesr-general-x4v3-dml"
    b.setCurrentIndex(b.findData(nn) if b.findData(nn) >= 0 and i18n.tr("engine.unavailable_tag").strip() not in b.itemText(b.findData(nn))
                      else b.findData("bicubic"))
    wait(app, lambda: not w.compare.a.view.item.pixmap().isNull() and not w.compare.b.view.item.pixmap().isNull()
         and "Lanczos" in w.compare.a.info.text() and i18n.tr("compare.rendering") not in w.compare.b.info.text())
    w.compare.zoom.setCurrentIndex(w.compare.zoom.findData(2.0))
    settle(app)
    w.compare.a.view.horizontalScrollBar().setValue(1900)
    w.compare.a.view.verticalScrollBar().setValue(1250)
    settle(app)
    w.grab().save(str(OUT / "2-comparador.png"))

    # 3. Cua i resultats
    w.tabs.setCurrentWidget(w.queue)
    w.queue.set_out_dir(out)
    w.queue.confirm = False
    w.queue.start()
    wait(app, lambda: w.queue.summary is not None and not w.queue.task.isRunning())
    settle(app)
    w.grab().save(str(OUT / "3-cua.png"))

    # 4. Duplicats
    w.tabs.setCurrentWidget(w.duplicates)
    w.duplicates.set_folder(dups)
    w.duplicates.start_scan()
    wait(app, lambda: w.duplicates.result is not None and not w.duplicates.task.isRunning())
    grp = next(w.duplicates.tree.topLevelItem(i) for i in range(w.duplicates.tree.topLevelItemCount())
               if "IMG_0001" in w.duplicates.tree.topLevelItem(i).child(0).text(1))
    w.duplicates.tree.setCurrentItem(next(grp.child(i) for i in range(grp.childCount())
                                          if "(còpia)" in grp.child(i).text(1)))
    wait(app, lambda: w.duplicates.pv_sel._pm is not None and w.duplicates.pv_keep._pm is not None)
    settle(app)
    w.grab().save(str(OUT / "4-duplicats.png"))

    w.close()
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(os.environ["WALLPAPER_STUDIO_CONFIG_DIR"], ignore_errors=True)
    print("Captures desades a", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
