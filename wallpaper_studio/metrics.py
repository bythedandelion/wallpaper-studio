"""Mètriques auxiliars amb referència coneguda (PSNR, SSIM). No substitueixen la revisió visual.

SSIM segons Wang et al. (2004): finestra gaussiana 11×11, σ=1,5, K1=0,01, K2=0,03, sobre la
luma Y' (BT.601) en 8 bits. Implementació pròpia amb numpy per no afegir dependències.
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def flatten(img: Image.Image, bg: tuple[int, int, int] = (128, 128, 128)) -> Image.Image:
    """RGBA/LA es componen sobre un fons gris: el color «amagat» dels píxels transparents
    no és visible i no ha de comptar a les mètriques."""
    if img.mode in ("RGBA", "LA", "PA", "P"):
        rgba = img.convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA", rgba.size, (*bg, 255)), rgba).convert("RGB")
    return img.convert("RGB")


def _luma(img: Image.Image) -> np.ndarray:
    a = np.asarray(flatten(img), dtype=np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def psnr(ref: Image.Image, test: Image.Image) -> float:
    a = np.asarray(flatten(ref), dtype=np.float64)
    b = np.asarray(flatten(test), dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("Les imatges han de tenir la mateixa mida")
    mse = np.mean((a - b) ** 2)
    return float("inf") if mse == 0 else float(10 * np.log10(255.0**2 / mse))


def _gauss_filter(x: np.ndarray, size: int = 11, sigma: float = 1.5) -> np.ndarray:
    r = size // 2
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    h, w = x.shape
    tmp = sum(k[i] * x[:, i:w - size + 1 + i] for i in range(size))  # filtre separable, mode "valid"
    return sum(k[i] * tmp[i:h - size + 1 + i, :] for i in range(size))


def ssim(ref: Image.Image, test: Image.Image) -> float:
    x, y = _luma(ref), _luma(test)
    if x.shape != y.shape:
        raise ValueError("Les imatges han de tenir la mateixa mida")
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mx, my = _gauss_filter(x), _gauss_filter(y)
    sxx = _gauss_filter(x * x) - mx * mx
    syy = _gauss_filter(y * y) - my * my
    sxy = _gauss_filter(x * y) - mx * my
    m = ((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))
    return float(m.mean())


def color_drift(ref: Image.Image, test: Image.Image) -> float:
    """Desplaçament global de color: màxim, entre R, G i B, de la diferència de mitjanes (en
    nivells de 0 a 255). Un remostreig fidel gairebé no mou la mitjana; un canvi de to o saturació sí."""
    a = np.asarray(flatten(ref), dtype=np.float64).reshape(-1, 3).mean(0)
    b = np.asarray(flatten(test), dtype=np.float64).reshape(-1, 3).mean(0)
    return float(np.abs(a - b).max())


def overshoot(ref: Image.Image, test: Image.Image, radius: int = 2) -> float:
    """Fracció de píxels on la luma surt del rang [mín, màx] local de la referència (±radius) en
    més de 4 nivells: indicador simple de halos/ringing. 0 = cap sobreoscil·lació."""
    x, y = _luma(ref), _luma(test)
    pad = np.pad(x, radius, mode="edge")
    h, w = x.shape
    win = [pad[i:i + h, j:j + w] for i in range(2 * radius + 1) for j in range(2 * radius + 1)]
    lo, hi = np.minimum.reduce(win), np.maximum.reduce(win)
    return float(np.mean((y > hi + 4) | (y < lo - 4)))
