import os
import shutil
import subprocess
import sys
import threading

import pytest
from PIL import Image

from conftest import gradient
from wallpaper_studio import inventory
from wallpaper_studio.inventory import Status


def _populate(d):
    gradient(320, 180).save(d / "paisatge 1.png")
    gradient(300, 200).save(d / "foto ñ.jpg", quality=90)
    gradient(200, 200).save(d / "quadrat.webp", lossless=True)
    shutil.copy(d / "paisatge 1.png", d / "còpia exacta.png")
    gradient(100, 100).save(d / "contingut png.jpg", "PNG")
    p = d / "truncada.png"
    gradient(300, 300).save(p)
    p.write_bytes(p.read_bytes()[:400])
    Image.new("P", (8, 8)).save(d / "g.gif")
    frames = [Image.new("RGB", (16, 16), c) for c in ((255, 0, 0), (0, 0, 255))]
    frames[0].save(d / "anim.webp", save_all=True, append_images=frames[1:], duration=50)
    (d / "notes.txt").write_text("hola", encoding="utf-8")
    (d / "x.bmp").write_bytes(b"BM")


def test_statuses_and_duplicates(src_dir):
    _populate(src_dir)
    inv = inventory.scan(src_dir)
    by = {i.rel_path: i for i in inv.items}
    assert inv.ignored_files == 1  # notes.txt
    assert by["paisatge 1.png"].ok and (by["paisatge 1.png"].width, by["paisatge 1.png"].height) == (320, 180)
    assert by["paisatge 1.png"].aspect_label == "16:9"
    assert by["foto ñ.jpg"].ok and by["quadrat.webp"].ok
    assert by["truncada.png"].status is Status.CORRUPT
    assert by["g.gif"].status is Status.UNSUPPORTED
    assert by["x.bmp"].status is Status.UNSUPPORTED
    assert by["anim.webp"].status is Status.ANIMATED
    assert by["contingut png.jpg"].ok and by["contingut png.jpg"].warnings
    # «còpia exacta» va abans per ordre alfabètic, així que l'altre n'és el duplicat
    assert by["paisatge 1.png"].duplicate_of == "còpia exacta.png"
    assert len(inv.duplicates()) == 1
    # Res s'esborra
    assert (src_dir / "còpia exacta.png").exists() and (src_dir / "paisatge 1.png").exists()


def test_recursion_and_exclusion(src_dir):
    gradient(64, 36).save(src_dir / "a.png")
    sub = src_dir / "sub carpeta"
    sub.mkdir()
    gradient(64, 36).save(sub / "b.png")
    outs = src_dir / "sortida"
    outs.mkdir()
    gradient(64, 36).save(outs / "a_2560x1440_lanczos.png")
    (src_dir / ".ws-tmp-abc.png").write_bytes(b"x")
    assert [i.rel_path for i in inventory.scan(src_dir).items] == ["a.png"]
    rels = [i.rel_path for i in inventory.scan(src_dir, recursive=True, exclude=[outs]).items]
    assert rels == ["a.png", os.path.join("sub carpeta", "b.png")]


@pytest.mark.skipif(sys.platform != "win32", reason="junctions de Windows")
def test_junction_outside_root_is_not_followed(tmp_path, src_dir):
    outside = tmp_path / "fora"
    outside.mkdir()
    gradient(64, 36).save(outside / "secret.png")
    gradient(64, 36).save(src_dir / "a.png")
    link = src_dir / "enllaç"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True, capture_output=True)
    try:
        inv = inventory.scan(src_dir, recursive=True)
        assert [i.rel_path for i in inv.items] == ["a.png"]
        assert inv.skipped_links == 1
    finally:
        os.rmdir(link)  # esborra només la junction, no el destí
    assert (outside / "secret.png").exists()


def test_symlink_file_is_skipped(tmp_path, src_dir):
    target = tmp_path / "t.png"
    gradient(10, 10).save(target)
    try:
        os.symlink(target, src_dir / "l.png")
    except OSError:
        pytest.skip("Crear enllaços simbòlics requereix mode desenvolupador o permisos d'administrador")
    inv = inventory.scan(src_dir)
    assert inv.items == [] and inv.skipped_links == 1


def test_cancel_inventory(src_dir):
    for i in range(5):
        gradient(32, 32).save(src_dir / f"{i}.png")
    ev = threading.Event()

    def prog(i, n, name):
        if i == 2:
            ev.set()

    inv = inventory.scan(src_dir, progress=prog, cancel=ev)
    assert inv.cancelled and len(inv.items) == 2


def test_unicode_and_spaces(src_dir):
    gradient(64, 36).save(src_dir / "Vista de l'Empordà — 日本 ç.png")
    inv = inventory.scan(src_dir)
    assert inv.items[0].ok
