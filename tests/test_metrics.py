import numpy as np
from PIL import Image

from conftest import gradient
from wallpaper_studio import metrics


def test_identity():
    im = gradient(128, 96)
    assert metrics.psnr(im, im) == float("inf")
    assert abs(metrics.ssim(im, im) - 1.0) < 1e-12
    assert metrics.overshoot(im, im) == 0.0


def test_noise_degrades_monotonically():
    im = gradient(128, 96)
    rng = np.random.default_rng(0)
    base = np.asarray(im, dtype=np.int16)
    vals = []
    for sigma in (2, 8, 24):
        noisy = Image.fromarray(np.clip(base + rng.normal(0, sigma, base.shape), 0, 255).astype(np.uint8))
        vals.append((metrics.psnr(im, noisy), metrics.ssim(im, noisy)))
    assert vals[0][0] > vals[1][0] > vals[2][0]
    assert vals[0][1] > vals[1][1] > vals[2][1]


def test_psnr_known_value():
    a = Image.new("RGB", (16, 16), (100, 100, 100))
    b = Image.new("RGB", (16, 16), (110, 110, 110))  # MSE = 100
    assert abs(metrics.psnr(a, b) - 10 * np.log10(255**2 / 100)) < 1e-9


def test_hidden_color_of_transparent_pixels_is_ignored():
    a = Image.new("RGBA", (16, 16), (255, 0, 0, 0))
    b = Image.new("RGBA", (16, 16), (0, 255, 0, 0))
    assert metrics.psnr(a, b) == float("inf")


def test_color_drift():
    a = gradient(64, 32)
    assert metrics.color_drift(a, a) == 0.0
    shifted = Image.fromarray(np.clip(np.asarray(a, np.int16) + [0, 0, 10], 0, 255).astype(np.uint8))
    assert 9 <= metrics.color_drift(a, shifted) <= 10


def test_overshoot_detects_halo():
    ref = Image.new("L", (40, 40), 100)
    halo = np.full((40, 40), 100, np.uint8)
    halo[20, 20] = 140
    assert metrics.overshoot(ref, Image.fromarray(halo)) > 0
