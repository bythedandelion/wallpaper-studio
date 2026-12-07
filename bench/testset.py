"""Conjunt de proves sintètic i reproduïble (llavor fixa). Cap imatge real ni de tercers.

Cada referència és 2560×1440 (QHD). Les degradacions controlades són a run_benchmark.py.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 2560, 1440


def zone_plate() -> Image.Image:
    """Línies fines de freqüència creixent: aliasing, moiré i ringing."""
    y, x = np.mgrid[-H // 2:H // 2, -W // 2:W // 2].astype(np.float64)
    v = 0.5 + 0.5 * np.cos(np.pi * (x * x + y * y) / (W * 1.6))
    return Image.fromarray((v * 255).astype(np.uint8)).convert("RGB")


def siemens_star(n: int = 72) -> Image.Image:
    """Vores diagonals a tots els angles."""
    y, x = np.mgrid[-H // 2:H // 2, -W // 2:W // 2].astype(np.float64)
    a = np.arctan2(y, x)
    v = (np.sin(a * n / 2) > 0).astype(np.uint8) * 255
    return Image.fromarray(v).convert("RGB")


def gradients() -> Image.Image:
    """Degradats suaus i ombres molt fosques (bandes en OLED)."""
    x = np.linspace(0, 1, W)[None, :]
    top = np.stack([x * 255, x * 180 + 40, 255 - x * 200], -1).repeat(H // 2, 0)
    dark = (x * 32).repeat(H // 2, 0)  # nivells 0-32
    bottom = np.stack([dark, dark * 0.9, dark * 1.1], -1)
    return Image.fromarray(np.clip(np.concatenate([top, bottom], 0), 0, 255).astype(np.uint8))


def grid_and_text() -> Image.Image:
    """Quadrícula d'1 px, tipografia i línies diagonals fines."""
    im = Image.new("RGB", (W, H), (245, 245, 240))
    d = ImageDraw.Draw(im)
    for x in range(0, W, 16):
        d.line([(x, 0), (x, H)], fill=(180, 180, 190), width=1)
    for y in range(0, H, 16):
        d.line([(0, y), (W, y)], fill=(180, 180, 190), width=1)
    for i in range(0, W, 40):
        d.line([(i, 0), (i + 600, H)], fill=(30, 30, 30), width=1)
    try:
        font_sizes = [12, 16, 24, 40, 72]
        y = 60
        for s in font_sizes:
            f = ImageFont.load_default(size=s)
            # ASCII: la font per defecte de Pillow no té accents
            d.text((80, y), f"Wallpaper Studio - Tipografia {s} px - AaBbCcGgQq 0123456789", fill=(10, 10, 10), font=f)
            y += int(s * 1.8)
    except Exception:
        d.text((80, 60), "Wallpaper Studio 0123456789", fill=(10, 10, 10))
    return im


def saturated() -> Image.Image:
    """Colors saturats amb vores nítides (ringing cromàtic)."""
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    cols = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255), (255, 128, 0), (128, 0, 255)]
    for i, c in enumerate(cols):
        x0 = i * W // len(cols)
        d.rectangle([x0, 0, x0 + W // len(cols), H // 2], fill=c)
        d.ellipse([x0 + 40, H // 2 + 80, x0 + W // len(cols) - 40, H - 80], fill=c)
    return im


def _fbm(seed: int, octaves: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.zeros((H, W))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = 4 * 2**o
        g = rng.random((cells * H // W + 2, cells + 2))
        layer = np.asarray(Image.fromarray((g * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BICUBIC), float) / 255
        out += amp * layer
        total += amp
        amp *= 0.55
    return out / total


def landscape() -> Image.Image:
    """Paisatge procedural: cel en degradat, muntanyes i textura de vegetació (soroll fractal)."""
    sky = np.linspace(0, 1, H)[:, None, None] * np.array([60, 80, 40]) + np.array([90, 150, 220])
    img = np.broadcast_to(sky, (H, W, 3)).copy()
    ridge = (0.45 + 0.15 * _fbm(1, 5)[H // 2, :]) * H
    rows = np.arange(H)[:, None]
    mountain = rows > ridge[None, :]
    tex = _fbm(2)
    rock = np.stack([tex * 120 + 60, tex * 110 + 55, tex * 100 + 50], -1)
    img[mountain] = rock[mountain]
    fol = _fbm(3, 8)
    meadow = rows > (0.72 * H + 30 * np.sin(np.arange(W) / 90))[None, :]
    green = np.stack([fol * 60 + 20, fol * 150 + 60, fol * 50 + 15], -1)
    img[meadow] = green[meadow]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def transparent_logo() -> Image.Image:
    """RGBA amb vores suavitzades sobre transparència."""
    big = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    for i in range(6):
        r = 900 - i * 140
        d.ellipse([W - r, H - r, W + r, H + r], outline=(255, 80 + i * 30, 40, 255), width=60)
    d.polygon([(W, H - 500), (W + 433, H + 250), (W - 433, H + 250)], fill=(40, 160, 255, 200))
    return big.resize((W, H), Image.Resampling.BOX)  # antialiasing per supermostreig


SET = {
    "linies_zone_plate": zone_plate,
    "vores_estrella": siemens_star,
    "degradats_ombres": gradients,
    "quadricula_text": grid_and_text,
    "colors_saturats": saturated,
    "paisatge_procedural": landscape,
    "transparencia_rgba": transparent_logo,
}


def build() -> dict[str, Image.Image]:
    return {k: f() for k, f in SET.items()}


if __name__ == "__main__":
    import sys
    from pathlib import Path

    out = Path(sys.argv[1] if len(sys.argv) > 1 else "bench/out/referencies")
    out.mkdir(parents=True, exist_ok=True)
    for k, im in build().items():
        im.save(out / f"{k}.png")
    print(f"Referències desades a {out}")
    _ = math
