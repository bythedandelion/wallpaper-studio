import json
import threading

import numpy as np
import pytest
from PIL import Image

from conftest import gradient, make_rgb_profile, marked, save_with_orientation
from wallpaper_studio import errors, fsutil, inventory
from wallpaper_studio.batch import BatchConfig, Job, Outcome, run_batch
from wallpaper_studio.geometry import FitMode

QHD = (2560, 1440)


def _hashes(d):
    return {p.name: fsutil.sha256_file(p) for p in sorted(d.iterdir()) if p.is_file()}


def _make_sources(d):
    gradient(1920, 1080).save(d / "fhd.png")
    save_with_orientation(marked(1600, 1200), d / "girada ñ.jpg", 6)
    gradient(800, 600, "RGBA").save(d / "alfa.png")
    Image.new("RGB", (1280, 720), (200, 100, 50)).save(d / "ample.png", icc_profile=make_rgb_profile())
    gradient(2560, 1440).save(d / "ja qhd.png")
    gradient(1000, 1000).save(d / "quadrada.webp", lossless=True)


def _jobs(inv, modes=None):
    modes = modes or {}
    return [Job(i, modes.get(i.rel_path, FitMode.CROP)) for i in inv.items if i.ok]


def test_full_batch_preserves_originals_and_outputs_are_valid(src_dir, out_dir):
    _make_sources(src_dir)
    before = _hashes(src_dir)
    inv = inventory.scan(src_dir)
    cfg = BatchConfig(src_dir, out_dir, QHD)
    s = run_batch(_jobs(inv, {"quadrada.webp": FitMode.PAD}), cfg)
    assert _hashes(src_dir) == before  # originals intactes
    assert s.status_label == "Completat" and s.count(Outcome.DONE) == 6
    for r in s.results:
        with Image.open(out_dir / r.out_name) as im:
            im.load()
            assert im.size == QHD and im.format == "PNG"
    # la imatge ja QHD no es remostreja: píxels idèntics
    r_qhd = next(r for r in s.results if r.rel_path == "ja qhd.png")
    with Image.open(out_dir / r_qhd.out_name) as a, Image.open(src_dir / "ja qhd.png") as b:
        assert np.array_equal(np.asarray(a), np.asarray(b))
    # informe amb rutes relatives i sense la ruta absoluta de cap carpeta
    data = json.loads(s.report_paths[0].read_text(encoding="utf-8"))
    txt = s.report_paths[0].read_text(encoding="utf-8") + s.report_paths[1].read_text(encoding="utf-8-sig")
    assert str(src_dir) not in txt and str(out_dir) not in txt
    assert data["totals"]["completada"] == 6 and data["motor"]["neuronal"] is False
    assert not [p for p in out_dir.iterdir() if p.name.startswith(".ws-tmp")]


def test_cancel_marks_rest_pending(src_dir, out_dir):
    for i in range(4):
        gradient(1280, 720).save(src_dir / f"{i}.png")
    inv = inventory.scan(src_dir)
    ev = threading.Event()

    def prog(i, n, name, res):
        if res is not None and i == 1:
            ev.set()

    s = run_batch(_jobs(inv), BatchConfig(src_dir, out_dir, QHD), cancel=ev, progress=prog)
    assert s.cancelled and s.status_label == "Cancel·lat"
    assert s.count(Outcome.DONE) == 1 and s.count(Outcome.PENDING) == 3
    pngs = [p for p in out_dir.glob("*.png")]
    assert len(pngs) == 1


def test_errors_are_independent(src_dir, out_dir):
    gradient(1280, 720).save(src_dir / "bona.png")
    gradient(1000, 1000).save(src_dir / "sense decidir.png")
    gradient(1280, 720).save(src_dir / "canviada.png")
    inv = inventory.scan(src_dir)
    gradient(1280, 720, "L").save(src_dir / "canviada.png")  # modificada després de l'inventari
    jobs = [Job(i, None) for i in inv.items]
    s = run_batch(jobs, BatchConfig(src_dir, out_dir, QHD))
    by = {r.rel_path: r for r in s.results}
    assert by["bona.png"].outcome is Outcome.DONE
    assert by["sense decidir.png"].error_code == errors.NEEDS_COMPOSITION
    assert by["canviada.png"].error_code == errors.SOURCE_CHANGED
    assert s.status_label == "Completat amb errors"


def test_rejects_unfit_items_and_bad_engine(src_dir, out_dir):
    p = src_dir / "t.png"
    gradient(300, 300).save(p)
    p.write_bytes(p.read_bytes()[:300])
    gradient(64, 36).save(src_dir / "ok.png")
    inv = inventory.scan(src_dir)
    with pytest.raises(errors.WSError):
        run_batch([Job(i) for i in inv.items], BatchConfig(src_dir, out_dir, QHD))
    ok = [Job(i) for i in inv.items if i.ok]
    with pytest.raises(errors.WSError) as e:
        run_batch(ok, BatchConfig(src_dir, out_dir, QHD, engine_id="inexistent"))
    assert e.value.code == errors.ENGINE_UNAVAILABLE
    with pytest.raises(errors.WSError) as e:
        run_batch(ok, BatchConfig(src_dir, src_dir, QHD))
    assert e.value.code == errors.OUTPUT_EQUALS_SOURCE


def test_outputs_inside_source_do_not_reenter(src_dir):
    gradient(1280, 720).save(src_dir / "a.png")
    outs = src_dir / "sortida"
    outs.mkdir()
    inv = inventory.scan(src_dir, recursive=True, exclude=[outs])
    s = run_batch(_jobs(inv), BatchConfig(src_dir, outs, QHD))
    assert s.count(Outcome.DONE) == 1 and s.warnings
    inv2 = inventory.scan(src_dir, recursive=True, exclude=[outs])
    assert [i.rel_path for i in inv2.items] == ["a.png"]


def test_bicubic_smoke(src_dir, out_dir):
    gradient(1280, 720).save(src_dir / "a.png")
    inv = inventory.scan(src_dir)
    s = run_batch(_jobs(inv), BatchConfig(src_dir, out_dir, (1920, 1080), engine_id="bicubic"))
    assert s.results[0].out_name == "a_1920x1080_bicubic.png"


def test_mixed_engine_uses_upscaler_only_where_needed(src_dir, out_dir):
    """Mode mixt amb un motor «neuronal» fals (no depèn d'ONNX Runtime): amplia on cal,
    Lanczos on cal reduir o no cal remostrejar, i cada resultat registra el motor real."""
    from wallpaper_studio import engines

    fake = engines.PillowEngine("fals-nn", "Fals neuronal", Image.Resampling.BICUBIC, neural=True)
    mixed = engines.MixedEngine(fake)
    engines.register(fake)
    engines.register(mixed)
    gradient(1280, 720).save(src_dir / "petita.png")  # cal ampliar
    gradient(3840, 2160).save(src_dir / "gran.png")   # cal reduir
    gradient(2560, 1440).save(src_dir / "exacta.png")  # no cal remostrejar
    inv = inventory.scan(src_dir)
    s = run_batch(_jobs(inv), BatchConfig(src_dir, out_dir, QHD, mixed.id))
    by = {r.rel_path: r for r in s.results}
    assert all(r.outcome is Outcome.DONE for r in s.results)
    assert (by["petita.png"].engine_id, by["petita.png"].neural) == ("fals-nn", True)
    assert (by["gran.png"].engine_id, by["gran.png"].neural) == ("lanczos", False)
    assert by["exacta.png"].engine_id == "lanczos"
    assert by["petita.png"].out_name.endswith("_fals-nn.png") and by["gran.png"].out_name.endswith("_lanczos.png")
    assert by["gran.png"].params["mode_mixt"] == mixed.id
    rep = json.loads(s.report_paths[0].read_text("utf-8"))
    assert rep["motor"]["id"] == mixed.id
    assert {f["rel_path"]: f["engine_id"] for f in rep["elements"]}["gran.png"] == "lanczos"


def test_mixed_engine_unavailable_if_upscaler_unavailable(src_dir, out_dir):
    from wallpaper_studio import engines

    class Missing(engines.PillowEngine):
        def availability(self):
            return False, "prova"

    mixed = engines.MixedEngine(Missing("absent-nn", "Absent", Image.Resampling.BICUBIC, neural=True))
    engines.register(mixed)
    gradient(1280, 720).save(src_dir / "a.png")
    with pytest.raises(errors.WSError) as e:
        run_batch(_jobs(inventory.scan(src_dir)), BatchConfig(src_dir, out_dir, QHD, mixed.id))
    assert e.value.code == errors.ENGINE_UNAVAILABLE  # cap fallback silenciós a Lanczos
    assert list(out_dir.iterdir()) == []
