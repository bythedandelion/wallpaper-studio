import os
import subprocess
import sys

import pytest
from PIL import Image

from conftest import gradient
from wallpaper_studio import errors, export, fsutil
from wallpaper_studio.imageio import LoadedImage, SRGB_ICC_BYTES
from wallpaper_studio.pipeline import RenderOptions, render_loaded

QHD = (2560, 1440)


def _result(icc=None, mode="RGB"):
    im = gradient(1280, 720).convert(mode)
    return render_loaded(LoadedImage(im, icc), RenderOptions(target=QHD))


def _no_temps(d):
    return not [p for p in d.iterdir() if p.name.startswith(export.TMP_PREFIX)]


def test_export_validates_and_names(out_dir):
    info = export.export_png(_result(SRGB_ICC_BYTES), out_dir, "foto àèí_2560x1440_lanczos")
    assert info.path.name == "foto àèí_2560x1440_lanczos.png"
    with Image.open(info.path) as im:
        assert im.size == QHD and im.mode == "RGB" and im.info["icc_profile"] == SRGB_ICC_BYTES
    assert _no_temps(out_dir)


def test_collision_never_overwrites(out_dir):
    a = export.export_png(_result(), out_dir, "x")
    h = fsutil.sha256_file(a.path)
    b = export.export_png(_result(mode="RGBA"), out_dir, "x")
    assert b.path.name == "x_2.png" and fsutil.sha256_file(a.path) == h
    c = export.export_png(_result(), out_dir, "x")
    assert c.path.name == "x_3.png"


def test_failed_validation_leaves_nothing(out_dir, monkeypatch):
    def boom(*a, **k):
        raise errors.WSError(errors.VALIDATION_FAILED, "simulat")

    monkeypatch.setattr(export, "validate_png", boom)
    with pytest.raises(errors.WSError):
        export.export_png(_result(), out_dir, "x")
    assert list(out_dir.iterdir()) == []


def test_validate_detects_wrong_size(out_dir):
    p = out_dir / "v.png"
    Image.new("RGB", (10, 10)).save(p)
    with pytest.raises(errors.WSError) as e:
        export.validate_png(p, (20, 10), "RGB", None)
    assert e.value.code == errors.VALIDATION_FAILED


def test_validate_detects_truncated_file(out_dir):
    p = out_dir / "v.png"
    gradient(300, 300).save(p)
    p.write_bytes(p.read_bytes()[:500])
    with pytest.raises(errors.WSError):
        export.validate_png(p, (300, 300), "RGB", None)


def test_no_space(out_dir, monkeypatch):
    class U:
        free = 1000

    monkeypatch.setattr(export.shutil, "disk_usage", lambda p: U)
    with pytest.raises(errors.WSError) as e:
        export.export_png(_result(), out_dir, "x")
    assert e.value.code == errors.NO_SPACE and _no_temps(out_dir)


@pytest.mark.skipif(sys.platform != "win32", reason="ACL de Windows")
def test_real_readonly_destination(tmp_path):
    d = tmp_path / "només lectura"
    d.mkdir()
    sid = "*S-1-1-0"  # Tothom
    subprocess.run(["icacls", str(d), "/deny", f"{sid}:(OI)(CI)(W,AD)"], check=True, capture_output=True)
    try:
        with pytest.raises(errors.WSError) as e:
            export.export_png(_result(), d, "x")
        assert e.value.code == errors.WRITE_ERROR
    finally:
        subprocess.run(["icacls", str(d), "/remove:d", sid], check=True, capture_output=True)
    assert list(d.iterdir()) == []


def test_output_equal_to_source_is_blocked(src_dir):
    with pytest.raises(errors.WSError) as e:
        export.check_output_dir(src_dir, src_dir)
    assert e.value.code == errors.OUTPUT_EQUALS_SOURCE


def test_output_inside_source_warns(src_dir):
    sub = src_dir / "sortides"
    sub.mkdir()
    assert export.check_output_dir(sub, src_dir)


def test_missing_output_dir(tmp_path):
    with pytest.raises(errors.WSError):
        export.check_output_dir(tmp_path / "no", None)


def test_safe_stem():
    assert export.safe_stem('a<b>:c"d/e\\f|g?h*') == "a_b__c_d_e_f_g_h_"
    assert export.safe_stem("  ...  ") == "imatge"
    assert export.output_name("日本 ñ", (1, 2), "lanczos") == "日本 ñ_1x2_lanczos"
