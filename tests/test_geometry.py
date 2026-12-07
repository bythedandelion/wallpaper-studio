import itertools

import numpy as np
import pytest
from PIL import Image

from conftest import gradient
from wallpaper_studio import errors, limits
from wallpaper_studio.geometry import FitMode, aspect_matches, make_plan
from wallpaper_studio.imageio import LoadedImage
from wallpaper_studio.pipeline import RenderOptions, render_loaded

QHD = (2560, 1440)


def test_exact_aspect_needs_no_decision():
    p = make_plan((3840, 2160), QHD, None)
    assert p.mode is None and p.content_size == QHD and p.resample_needed and not p.is_upscale


def test_same_size_is_not_resampled_and_pixels_are_identical():
    im = gradient(*QHD)
    r = render_loaded(LoadedImage(im, None), RenderOptions(target=QHD))
    assert not r.plan.resample_needed
    assert np.array_equal(np.asarray(r.image), np.asarray(im))


def test_mismatch_without_mode_requires_explicit_choice():
    with pytest.raises(errors.WSError) as e:
        make_plan((1600, 1200), QHD, None)
    assert e.value.code == errors.NEEDS_COMPOSITION


def test_crop_centered_and_aspect_preserved():
    p = make_plan((1600, 1200), QHD, FitMode.CROP)
    x0, y0, x1, y1 = p.crop_box
    assert (x0, x1) == (0, 1600)
    assert abs((x1 - x0) / (y1 - y0) - 16 / 9) < 1e-9
    assert abs(y0 - (1200 - (y1 - y0)) / 2) < 1e-9
    assert p.content_size == QHD


@pytest.mark.parametrize("anchor,expected_y0", [((0.5, 0.0), 0.0), ((0.5, 1.0), 1200 - 900)])
def test_crop_anchor_moves_window(anchor, expected_y0):
    p = make_plan((1600, 1200), QHD, FitMode.CROP, anchor)
    assert abs(p.crop_box[1] - expected_y0) < 1e-9


def test_crop_at_scale_one_is_integer_crop_without_resampling():
    im = gradient(2560, 1600)
    r = render_loaded(LoadedImage(im, None), RenderOptions(target=QHD, mode=FitMode.CROP))
    assert not r.plan.resample_needed
    assert np.array_equal(np.asarray(r.image), np.asarray(im.crop((0, 80, 2560, 1520))))


def test_pad_centers_content_with_solid_color():
    im = Image.new("RGB", (1000, 1000), (255, 255, 255))
    r = render_loaded(LoadedImage(im, None), RenderOptions(target=QHD, mode=FitMode.PAD, pad_color=(10, 20, 30)))
    assert r.image.size == QHD
    assert r.plan.content_size == (1440, 1440) and r.plan.offset == (560, 0)
    assert r.image.getpixel((0, 0)) == (10, 20, 30)
    assert r.image.getpixel((2559, 1439)) == (10, 20, 30)
    assert r.image.getpixel((1280, 720)) == (255, 255, 255)


@pytest.mark.parametrize(
    "src", list(itertools.product([317, 640, 1366, 1920, 2048, 3000, 4032, 7000], [211, 480, 768, 1080, 1536, 3024, 4000]))
)
@pytest.mark.parametrize("dst", [(2560, 1440), (1920, 1080), (3840, 2160), (1080, 1920)])
def test_no_deformation_property(src, dst):
    """Per a qualsevol mida, retall i marges no deformen més de mig píxel."""
    sw, sh = src
    for mode in (FitMode.CROP, FitMode.PAD):
        p = make_plan(src, dst, mode)
        x0, y0, x1, y1 = p.crop_box
        assert 0 <= x0 and 0 <= y0 and x1 <= sw + 1e-6 and y1 <= sh + 1e-6
        cw, ch = p.content_size
        assert cw <= dst[0] and ch <= dst[1]
        # cada dimensió a ≤0,5 px de la mateixa escala uniforme (en píxels de sortida)
        assert abs(cw - (x1 - x0) * p.scale) <= 0.5 + 1e-6
        assert abs(ch - (y1 - y0) * p.scale) <= 0.5 + 1e-6


def test_aspect_tolerance():
    assert aspect_matches((1920, 1080), QHD)
    assert not aspect_matches((1366, 768), QHD)  # 2561,25 px: no coincideix


@pytest.mark.parametrize("w,h", [(100, 100), (8000, 4320), (2560, 5000)])
def test_custom_target_limits(w, h):
    with pytest.raises(errors.WSError):
        limits.custom_target(w, h)


def test_custom_target_ok():
    assert limits.custom_target(3440, 1440).size == (3440, 1440)
