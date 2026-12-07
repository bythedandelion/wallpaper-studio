import numpy as np
import pytest
from PIL import Image

from conftest import gradient, make_rgb_profile, marked, save_with_orientation
from wallpaper_studio import errors, imageio, limits
from wallpaper_studio.imageio import SRGB_ICC_BYTES, load_for_processing, probe
from wallpaper_studio.pipeline import RenderOptions, render_loaded, render_path

RED = np.array([255, 0, 0])


def _is_red(px) -> bool:
    return np.abs(np.array(px[:3]) - RED).max() < 40


@pytest.mark.parametrize("orientation,corner", [(1, "tl"), (3, "br"), (6, "tr"), (8, "bl")])
def test_exif_orientation_applied(tmp_path, orientation, corner):
    p = tmp_path / f"o{orientation}.jpg"
    save_with_orientation(marked(400, 200), p, orientation)
    info = probe(p)
    assert (info.width, info.height) == ((200, 400) if orientation in (6, 8) else (400, 200))
    im = load_for_processing(p).image
    assert im.size == (info.width, info.height)
    w, h = im.size
    pts = {"tl": (5, 5), "tr": (w - 6, 5), "bl": (5, h - 6), "br": (w - 6, h - 6)}
    assert _is_red(im.getpixel(pts[corner]))
    assert sum(_is_red(im.getpixel(q)) for q in pts.values()) == 1


def _srgb_oracle(rgb):
    """Càlcul independent (numpy) de la conversió del perfil de test (gamma 2,2) a sRGB."""
    lin = (np.array(rgb) / 255.0) ** (256 * 2.2 // 1 / 256)
    m_src = np.array([[0.6097, 0.2053, 0.1492], [0.3111, 0.6257, 0.0632], [0.0195, 0.0609, 0.7446]])
    m_srgb = np.array([[0.4360747, 0.3850649, 0.1430804], [0.2225045, 0.7168786, 0.0606169],
                       [0.0139322, 0.0971045, 0.7141733]])  # sRGB adaptat a D50 (Bradford)
    out = np.linalg.solve(m_srgb, m_src @ lin).clip(0, 1)
    enc = np.where(out <= 0.0031308, 12.92 * out, 1.055 * out ** (1 / 2.4) - 0.055)
    return np.rint(enc * 255)


def test_icc_converted_to_srgb_and_tagged(tmp_path):
    prof = make_rgb_profile()
    p = tmp_path / "wide.png"
    Image.new("RGB", (8, 8), (200, 100, 50)).save(p, icc_profile=prof)
    L = load_for_processing(p, "srgb")
    assert L.icc_out == SRGB_ICC_BYTES
    px = np.array(L.image.getpixel((0, 0)))
    assert np.abs(px - _srgb_oracle((200, 100, 50))).max() <= 3
    assert np.abs(px - np.array([200, 100, 50])).max() > 10  # realment s'ha convertit


def test_icc_preserve_keeps_pixels_and_profile(tmp_path):
    prof = make_rgb_profile()
    p = tmp_path / "wide.png"
    src = gradient(64, 32)
    src.save(p, icc_profile=prof)
    L = load_for_processing(p, "preserve")
    assert L.icc_out == prof
    assert np.array_equal(np.asarray(L.image), np.asarray(src))


def test_srgb_input_pixels_untouched(tmp_path):
    p = tmp_path / "s.png"
    src = gradient(64, 32)
    src.save(p, icc_profile=SRGB_ICC_BYTES)
    L = load_for_processing(p, "srgb")
    assert np.array_equal(np.asarray(L.image), np.asarray(src)) and L.icc_out == SRGB_ICC_BYTES


def test_untagged_output_is_not_labelled(tmp_path):
    p = tmp_path / "u.png"
    gradient(64, 36).save(p)
    r = render_path(p, RenderOptions(target=(640, 360)))
    assert r.icc is None and "icc_profile" not in r.image.info


def test_alpha_preserved_without_color_fringe():
    # Píxels transparents amb RGB verd al costat de vermell opac: sense premultiplicació
    # el verd sagnaria a la vora en ampliar.
    arr = np.zeros((32, 32, 4), np.uint8)
    arr[..., 1] = 255
    arr[:, :16] = (255, 0, 0, 255)
    from wallpaper_studio.imageio import LoadedImage

    r = render_loaded(LoadedImage(Image.fromarray(arr, "RGBA"), None), RenderOptions(target=(128, 128)))
    out = np.asarray(r.image)
    assert r.image.mode == "RGBA"
    visible = out[..., 3] > 8
    assert out[visible][:, 1].max() < 16
    # vora a x=64; Lanczos (suport 3 px d'origen = 12 px a ×4) pot oscil·lar dins d'aquesta franja
    assert out[:, :52, 3].min() == 255 and out[:, 76:, 3].max() == 0


def test_palette_transparency_and_la_become_rgba(tmp_path):
    p = tmp_path / "p.png"
    im = Image.new("P", (10, 10), 0)
    im.putpalette([0, 0, 0, 255, 255, 255] + [0] * 762)
    im.save(p, transparency=0)
    assert load_for_processing(p).image.mode == "RGBA"
    p2 = tmp_path / "la.png"
    Image.new("LA", (10, 10), (128, 100)).save(p2)
    assert load_for_processing(p2).image.mode == "RGBA"


def test_16bit_gray_is_scaled_not_clipped(tmp_path):
    arr = np.array([[0, 32768, 65535, 1000]], dtype=np.uint16)
    p = tmp_path / "g16.png"
    Image.fromarray(arr).save(p)
    L = load_for_processing(p)
    assert L.image.mode == "RGB"
    assert [L.image.getpixel((i, 0))[0] for i in range(4)] == [0, 128, 255, 4]
    assert any("16 bits" in n for n in L.notes)


def test_cmyk_without_profile_has_note(tmp_path):
    p = tmp_path / "c.jpg"
    Image.new("CMYK", (16, 16), (0, 255, 255, 0)).save(p)
    L = load_for_processing(p)
    assert L.image.mode == "RGB" and L.icc_out is None
    assert any("CMYK" in n for n in L.notes)


def test_truncated_png_is_corrupt(tmp_path):
    p = tmp_path / "t.png"
    gradient(200, 200).save(p)
    data = p.read_bytes()
    p.write_bytes(data[: len(data) // 2])
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.CORRUPT


def test_truncated_jpeg_is_corrupt(tmp_path):
    p = tmp_path / "t.jpg"
    gradient(400, 400).save(p, quality=95)
    p.write_bytes(p.read_bytes()[:3000])
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.CORRUPT


def test_random_bytes_unsupported(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(b"no soc una imatge" * 10)
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.UNSUPPORTED_FORMAT


@pytest.mark.parametrize("fmt,ext", [("WEBP", "webp"), ("PNG", "png")])
def test_animated_is_rejected(tmp_path, fmt, ext):
    p = tmp_path / f"a.{ext}"
    frames = [Image.new("RGB", (16, 16), c) for c in ((255, 0, 0), (0, 255, 0))]
    frames[0].save(p, fmt, save_all=True, append_images=frames[1:], duration=100)
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.ANIMATED


def test_gif_unsupported(tmp_path):
    p = tmp_path / "g.gif"
    Image.new("P", (8, 8)).save(p)
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.UNSUPPORTED_FORMAT


def test_pixel_limit(tmp_path, monkeypatch):
    p = tmp_path / "big.png"
    gradient(200, 200).save(p)
    monkeypatch.setattr(limits, "MAX_INPUT_PIXELS", 10_000)
    with pytest.raises(errors.WSError) as e:
        probe(p)
    assert e.value.code == errors.TOO_LARGE


def test_byte_limit(tmp_path, monkeypatch):
    p = tmp_path / "big.png"
    gradient(50, 50).save(p)
    monkeypatch.setattr(limits, "MAX_INPUT_BYTES", 100)
    with pytest.raises(errors.WSError) as e:
        load_for_processing(p)
    assert e.value.code == errors.TOO_LARGE


def test_metadata_not_propagated(tmp_path):
    p = tmp_path / "m.jpg"
    exif = Image.Exif()
    exif[0x010F] = "FabricantProva"
    gradient(64, 36).save(p, exif=exif.tobytes(), quality=95)
    r = render_path(p, RenderOptions(target=(640, 360)))
    assert r.image.info == {}


def test_bad_policy():
    with pytest.raises(errors.WSError):
        imageio.normalize_color(Image.new("RGB", (2, 2)), "cmyk")
