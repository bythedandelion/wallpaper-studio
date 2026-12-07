"""Proves del motor neuronal opcional. Les que necessiten el runtime s'ometen amb el motiu real."""
import shutil
import threading

import numpy as np
import pytest
from PIL import Image

from conftest import gradient
from wallpaper_studio import engines, errors, inventory, neural
from wallpaper_studio.batch import BatchConfig, Job, Outcome, run_batch
from wallpaper_studio.geometry import FitMode
from wallpaper_studio.imageio import LoadedImage
from wallpaper_studio.pipeline import RenderOptions, render_loaded

pytestmark = pytest.mark.neural

SMALL_CPU = neural.OnnxSREngine("realesr-general-x4v3", "cpu")
_ok, _why = SMALL_CPU.availability()
needs_runtime = pytest.mark.skipif(not _ok, reason=f"motor neuronal no disponible: {_why}")


def test_missing_model_is_reported_not_hidden(tmp_path, monkeypatch):
    monkeypatch.setenv("WALLPAPER_STUDIO_MODELS_DIR", str(tmp_path))
    ok, why = neural.OnnxSREngine("realesr-general-x4v3", "cpu").availability()
    assert not ok and "no instal·lat" in why


def test_hash_mismatch_makes_engine_unavailable(tmp_path, monkeypatch):
    src = neural.models_dir()
    if not (src / "realesr-general-x4v3.onnx").exists():
        pytest.skip("model no present")
    shutil.copy(src / "MANIFEST.json", tmp_path / "MANIFEST.json")
    (tmp_path / "realesr-general-x4v3.onnx").write_bytes(b"manipulat")
    monkeypatch.setenv("WALLPAPER_STUDIO_MODELS_DIR", str(tmp_path))
    ok, why = neural.OnnxSREngine("realesr-general-x4v3", "cpu").availability()
    assert not ok and "SHA-256" in why


def test_unavailable_engine_fails_batch_explicitly(src_dir, out_dir, monkeypatch, tmp_path):
    """Si el motor triat no hi és, el lot no comença i no es canvia a un motor clàssic."""
    gradient(640, 360).save(src_dir / "a.png")
    inv = inventory.scan(src_dir)
    monkeypatch.setenv("WALLPAPER_STUDIO_MODELS_DIR", str(tmp_path))
    engines.register(neural.OnnxSREngine("realesr-general-x4v3", "cpu"))
    with pytest.raises(errors.WSError) as e:
        run_batch([Job(i) for i in inv.items], BatchConfig(src_dir, out_dir, (2560, 1440), "realesr-general-x4v3-cpu"))
    assert e.value.code == errors.ENGINE_UNAVAILABLE
    assert list(out_dir.iterdir()) == []


@needs_runtime
def test_smoke_cpu_upscale_alpha_and_flag():
    arr = np.asarray(gradient(160, 90, "RGBA")).copy()
    arr[:, :40, 3] = 0
    r = render_loaded(LoadedImage(Image.fromarray(arr, "RGBA"), None),
                      RenderOptions(target=(640, 360), engine_id="realesr-general-x4v3-cpu"))
    assert r.image.size == (640, 360) and r.image.mode == "RGBA" and r.neural
    a = np.asarray(r.image)[..., 3]
    assert a[:, :140].max() == 0 and a[:, 180:].min() == 255
    assert r.params["proveidor"] == "CPUExecutionProvider"


@needs_runtime
def test_tiling_matches_single_pass(monkeypatch):
    img = gradient(300, 200)
    rng = np.random.default_rng(1)
    noisy = np.clip(np.asarray(img, np.int16) + rng.integers(-20, 20, (200, 300, 3)), 0, 255).astype(np.uint8)
    img = Image.fromarray(noisy)
    whole = np.asarray(SMALL_CPU.upscale(img), np.int16)  # 300×200 < TILE: una sola passada? no: TILE=256
    monkeypatch.setattr(neural, "TILE", 1024)
    single = np.asarray(SMALL_CPU.upscale(img), np.int16)
    assert whole.shape == single.shape == (800, 1200, 3)
    assert np.abs(whole - single).max() <= 3  # el solapament evita costures visibles


@needs_runtime
def test_cancel_between_tiles():
    ev = threading.Event()
    ev.set()
    with pytest.raises(errors.WSError) as e:
        SMALL_CPU.upscale(gradient(600, 600), ev)
    assert e.value.code == errors.CANCELLED


@needs_runtime
def test_downscale_is_rejected_explicitly():
    with pytest.raises(errors.WSError) as e:
        render_loaded(LoadedImage(gradient(3840, 2160), None),
                      RenderOptions(target=(2560, 1440), engine_id="realesr-general-x4v3-cpu"))
    assert e.value.code == errors.INVALID_OPTION


@needs_runtime
def test_crop_plan_with_neural(src_dir, out_dir):
    gradient(400, 300).save(src_dir / "q.png")
    before = (src_dir / "q.png").read_bytes()
    inv = inventory.scan(src_dir)
    s = run_batch([Job(inv.items[0], FitMode.CROP)], BatchConfig(src_dir, out_dir, (1280, 720), "realesr-general-x4v3-cpu"))
    assert s.results[0].outcome is Outcome.DONE and s.results[0].neural
    with Image.open(out_dir / s.results[0].out_name) as im:
        assert im.size == (1280, 720)
    assert (src_dir / "q.png").read_bytes() == before
    import json
    assert json.loads(s.report_paths[0].read_text("utf-8"))["motor"]["neuronal"] is True


@pytest.mark.skipif(not neural.OnnxSREngine("realesr-general-x4v3", "dml").availability()[0],
                    reason="DirectML no disponible")
def test_smoke_directml_matches_cpu():
    img = gradient(128, 96)
    cpu = np.asarray(SMALL_CPU.upscale(img), np.int16)
    gpu = np.asarray(neural.OnnxSREngine("realesr-general-x4v3", "dml").upscale(img), np.int16)
    assert np.abs(cpu - gpu).max() <= 2


@pytest.mark.skipif(not neural.OnnxSREngine("realesr-general-x4v3", "dml").availability()[0],
                    reason="DirectML no disponible")
def test_directml_concurrent_upscales_are_serialized():
    """Regressió: dues vistes del comparador demanant el mateix motor DML alhora feien caure
    el procés (0xc0000374). Ara les inferències es serialitzen i els resultats són idèntics."""
    eng = neural.OnnxSREngine("realesr-general-x4v3", "dml")
    img = gradient(600, 300)  # diverses tessel·les per fil
    results, errs = [None] * 4, []

    def work(i):
        try:
            results[i] = np.asarray(eng.upscale(img))
        except Exception as e:  # pragma: no cover - es reporta a l'assert
            errs.append(e)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errs
    assert all(np.array_equal(results[0], r) for r in results[1:])


@pytest.mark.skipif(not neural.OnnxSREngine("realesr-general-x4v3", "dml").availability()[0],
                    reason="DirectML no disponible")
def test_mixed_mode_real_directml(src_dir, out_dir):
    engines.load_optional()
    gradient(640, 360).save(src_dir / "petita.png")
    gradient(3840, 2160).save(src_dir / "gran.png")
    inv = inventory.scan(src_dir)
    s = run_batch([Job(i) for i in inv.items],
                  BatchConfig(src_dir, out_dir, (2560, 1440), "mixt-realesr-general-x4v3-dml"))
    by = {r.rel_path: r for r in s.results}
    assert all(r.outcome is Outcome.DONE for r in s.results)
    assert by["petita.png"].engine_id == "realesr-general-x4v3-dml" and by["petita.png"].neural
    assert by["gran.png"].engine_id == "lanczos" and not by["gran.png"].neural
