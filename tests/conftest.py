"""Fixtures generades: cap imatge real de l'usuari."""
from __future__ import annotations

import io
import os
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageCms

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("WALLPAPER_STUDIO_CONFIG_DIR", str(tmp_path_factory.mktemp("cfg")))


@pytest.fixture(autouse=True)
def _english_ui():
    """Els tests comproven textos en anglès, l'idioma per defecte. L'idioma és global."""
    from wallpaper_studio import i18n

    i18n.set_language(i18n.DEFAULT_LANGUAGE)
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


@pytest.fixture(autouse=True)
def _isolated_engine_registry():
    """El registre de motors és global i els opcionals es carreguen un sol cop. Una prova que
    redirigeix la carpeta de models no ha de deixar el registre buit per a les següents."""
    from wallpaper_studio import engines

    saved, loaded = dict(engines._REGISTRY), engines._optional_loaded
    yield
    engines._REGISTRY.clear()
    engines._REGISTRY.update(saved)
    engines._optional_loaded = loaded


def gradient(w: int, h: int, mode: str = "RGB") -> Image.Image:
    x = np.linspace(0, 255, w, dtype=np.float32)[None, :].repeat(h, 0)
    y = np.linspace(0, 255, h, dtype=np.float32)[:, None].repeat(w, 1)
    rgb = np.stack([x, y, 255 - x], axis=-1).astype(np.uint8)
    im = Image.fromarray(rgb, "RGB")
    return im.convert(mode) if mode != "RGB" else im


def marked(w: int, h: int) -> Image.Image:
    """Imatge amb un quadre vermell a la cantonada superior esquerra (per comprovar orientació)."""
    im = Image.new("RGB", (w, h), (0, 0, 255))
    im.paste((255, 0, 0), (0, 0, w // 4, h // 4))
    return im


def save_with_orientation(im: Image.Image, path: Path, orientation: int) -> None:
    exif = Image.Exif()
    exif[0x0112] = orientation
    im.save(path, "JPEG", quality=95, exif=exif.tobytes())


def _s15(v: float) -> bytes:
    return struct.pack(">i", int(round(v * 65536)))


def _xyz(x: float, y: float, z: float) -> bytes:
    return b"XYZ " + b"\0" * 4 + _s15(x) + _s15(y) + _s15(z)


def _pad4(b: bytes) -> bytes:
    return b + b"\0" * (-len(b) % 4)


def make_rgb_profile(desc: str = "Test wide RGB (Adobe-like)") -> bytes:
    """Perfil ICC v2 matriu/TRC construït a mà: primaris tipus Adobe RGB (adaptats a D50), gamma 2,2.
    Serveix per provar conversions a sRGB sense dependre de fitxers externs."""
    a = desc.encode("ascii") + b"\0"
    desc_tag = b"desc" + b"\0" * 4 + struct.pack(">I", len(a)) + a + b"\0" * 8 + b"\0" * 3 + b"\0" * 67
    trc = b"curv" + b"\0" * 4 + struct.pack(">IH", 1, int(2.2 * 256))
    tags = [
        (b"desc", desc_tag),
        (b"wtpt", _xyz(0.9642, 1.0, 0.8249)),
        (b"rXYZ", _xyz(0.6097, 0.3111, 0.0195)),
        (b"gXYZ", _xyz(0.2053, 0.6257, 0.0609)),
        (b"bXYZ", _xyz(0.1492, 0.0632, 0.7446)),
        (b"rTRC", trc), (b"gTRC", trc), (b"bTRC", trc),
        (b"cprt", b"text" + b"\0" * 4 + b"Public domain test\0"),
    ]
    table_len = 4 + 12 * len(tags)
    offset = 128 + table_len
    table = struct.pack(">I", len(tags))
    body = b""
    for sig, data in tags:
        data = _pad4(data)
        table += sig + struct.pack(">II", offset + len(body), len(data))
        body += data
    size = 128 + table_len + len(body)
    header = (struct.pack(">I", size) + b"lcms" + struct.pack(">I", 0x02100000) + b"mntrRGB XYZ "
              + b"\0" * 12 + b"acsp" + b"\0" * 4 + b"\0" * 4 + b"\0" * 8 + b"\0" * 8 + b"\0" * 4
              + _s15(0.9642) + _s15(1.0) + _s15(0.8249) + b"\0" * 4 + b"\0" * 16 + b"\0" * 28)
    assert len(header) == 128
    return header + table + body


@pytest.fixture
def src_dir(tmp_path: Path) -> Path:
    d = tmp_path / "orígens amb espais"
    d.mkdir()
    return d


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    d = tmp_path / "sortida àccents"
    d.mkdir()
    return d


def write_png(path: Path, im: Image.Image, **kw) -> Path:
    im.save(path, "PNG", **kw)
    return path


def png_bytes(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def photo(seed: int, w: int = 1200, h: int = 800) -> Image.Image:
    """Imatge sintètica amb textura de foto (soroll multiescala + degradat). Llavors diferents
    donen imatges independents; no es fa servir cap foto real."""
    rng = np.random.default_rng(seed)
    sw, sh = w // 4, h // 4
    acc = np.zeros((sh, sw, 3))
    for o in range(1, 7):
        cells = max(2, 2 ** o)
        n = rng.normal(0, 1, (max(2, cells * sh // sw), cells, 3))
        n = ((n - n.min()) / (np.ptp(n) + 1e-9) * 255).astype(np.uint8)
        acc += np.asarray(Image.fromarray(n).resize((sw, sh), Image.Resampling.BICUBIC), float) / (2 ** o)
    acc = (acc - acc.min()) / np.ptp(acc) * 200
    acc += np.linspace(0, 55, sh)[:, None, None] * rng.uniform(-1, 1, 3)
    return Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
