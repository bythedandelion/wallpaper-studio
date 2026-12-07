"""Cerca i eliminació de duplicats. Només imatges sintètiques; la paperera real és opcional."""
import os
import shutil

import pytest
from PIL import Image, ImageEnhance

from conftest import photo, save_with_orientation
from wallpaper_studio import duplicates, errors, recycle


def _fake_trash(dest):
    dest.mkdir(exist_ok=True)

    def trash(p):
        shutil.move(str(p), dest / p.name)
    return trash


def _group_of(res, rel):
    return next(g for g in res.groups if rel in [m.photo.rel_path for m in g.members])


def test_same_photo_in_other_sizes_and_formats(src_dir):
    base = photo(1, 2400, 1600)
    base.save(src_dir / "original.png")
    base.resize((1200, 800), Image.Resampling.LANCZOS).save(src_dir / "mitja.jpg", quality=85)
    base.resize((600, 400), Image.Resampling.LANCZOS).save(src_dir / "petita.webp", quality=70)
    base.save(src_dir / "copia exacta.png")
    res = duplicates.scan_duplicates(src_dir)
    assert len(res.groups) == 1
    g = res.groups[0]
    assert g.keeper.rel_path in ("original.png", "copia exacta.png")  # la de més píxels
    others = {m.photo.rel_path: m for m in g.members[1:]}
    assert all(m.suggested_delete for m in others.values())
    assert max(m.distance for m in others.values()) <= duplicates.STRICT
    exact = [m for m in g.members[1:] if m.exact]
    assert len(exact) == 1


def test_edited_version_is_grouped_but_never_premarked(src_dir):
    base = photo(2)
    base.save(src_dir / "a.png")
    ImageEnhance.Brightness(base).enhance(1.15).save(src_dir / "b editada.png")
    ImageEnhance.Color(base).enhance(1.2).save(src_dir / "c saturada.png")
    res = duplicates.scan_duplicates(src_dir)
    g = _group_of(res, "a.png")
    assert {m.photo.rel_path for m in g.members} == {"a.png", "b editada.png", "c saturada.png"}
    assert not any(m.suggested_delete for m in g.members)
    assert g.kind.startswith("similar photos")


def test_different_photos_are_not_grouped(src_dir):
    for s in range(8):
        photo(100 + s).save(src_dir / f"{s}.png")
    assert duplicates.scan_duplicates(src_dir).groups == []


def test_exif_rotation_and_corrupt_files(src_dir):
    base = photo(3, 1200, 800)
    base.save(src_dir / "dreta.png")
    # mateixa foto desada girada amb l'etiqueta EXIF que la redreça (6 = 90° horari)
    save_with_orientation(base.rotate(90, expand=True), src_dir / "girada.jpg", 6)
    (src_dir / "malmesa.jpg").write_bytes(b"\xff\xd8\xff no es un jpeg")
    (src_dir / "notes.txt").write_text("x")
    res = duplicates.scan_duplicates(src_dir)
    g = _group_of(res, "dreta.png")
    rot = next(m for m in g.members if m.photo.rel_path == "girada.jpg")
    assert (rot.photo.width, rot.photo.height) == (1200, 800)
    assert rot.distance <= duplicates.STRICT
    assert [p.rel_path for p in res.failed] == ["malmesa.jpg"]
    assert res.unsupported == 1


def test_delete_marked_keeps_one_and_revalidates(src_dir, tmp_path):
    base = photo(4)
    base.save(src_dir / "a.png")
    base.resize((600, 400)).save(src_dir / "b.jpg", quality=90)
    base.resize((300, 200)).save(src_dir / "c.jpg", quality=90)
    res = duplicates.scan_duplicates(src_dir)
    trash = _fake_trash(tmp_path / "paperera")
    # tot el grup marcat: no s'elimina res
    rep = duplicates.delete_marked(res, {"a.png", "b.jpg", "c.jpg"}, trash)
    assert rep.deleted == [] and len(rep.failed) == 3
    assert sorted(os.listdir(src_dir)) == ["a.png", "b.jpg", "c.jpg"]
    # una còpia modificada després de l'anàlisi no s'elimina
    base.resize((300, 200)).save(src_dir / "c.jpg", quality=50)
    rep = duplicates.delete_marked(res, {"b.jpg", "c.jpg"}, trash)
    assert rep.deleted == ["b.jpg"]
    assert "has changed" in rep.failed[0].message
    assert sorted(os.listdir(src_dir)) == ["a.png", "c.jpg"]
    assert sorted(os.listdir(tmp_path / "paperera")) == ["b.jpg"]


def test_delete_refuses_if_kept_copy_is_gone(src_dir, tmp_path):
    base = photo(5)
    base.save(src_dir / "a.png")
    base.resize((600, 400)).save(src_dir / "b.jpg")
    res = duplicates.scan_duplicates(src_dir)
    (src_dir / "a.png").unlink()
    rep = duplicates.delete_marked(res, {"b.jpg"}, _fake_trash(tmp_path / "p"))
    assert rep.deleted == [] and "being kept" in rep.failed[0].message
    assert (src_dir / "b.jpg").exists()


def test_recycle_refuses_network_paths():
    with pytest.raises(errors.WSError) as e:
        recycle.check_recyclable(r"\\servidor\fotos\a.jpg")
    assert "local drives" in e.value.message


@pytest.mark.skipif(os.environ.get("WALLPAPER_STUDIO_TEST_RECYCLE") != "1",
                    reason="opcional: envia un fitxer de prova a la Paperera real (WALLPAPER_STUDIO_TEST_RECYCLE=1)")
def test_real_recycle_bin(tmp_path):
    f = tmp_path / "wallpaper-studio-prova-paperera.png"
    photo(6, 64, 48).save(f)
    recycle.send_to_recycle_bin(f)
    assert not f.exists()


def test_copy_of_original_is_marked_even_if_best_is_an_edit(src_dir):
    """Regressió: si la «millor» del grup és una versió editada (mateixa mida, més bytes), una
    còpia petita de l'original s'ha de marcar igualment, com a còpia de l'original."""
    base = photo(9, 1600, 1000)
    base.save(src_dir / "a original.png")
    base.resize((800, 500)).save(src_dir / "b petita.jpg", quality=85)
    ImageEnhance.Brightness(base).enhance(1.2).save(src_dir / "c editada.png")
    g = duplicates.scan_duplicates(src_dir).groups[0]
    by = {m.photo.rel_path: m for m in g.members}
    assert by["b petita.jpg"].suggested_delete and by["b petita.jpg"].same_as == "a original.png"
    assert not by["a original.png"].suggested_delete and not by["c editada.png"].suggested_delete
