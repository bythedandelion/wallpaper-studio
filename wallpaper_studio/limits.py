"""Límits i presets. Valors justificats a docs/decisions.md."""
from __future__ import annotations

from dataclasses import dataclass

from . import errors
from .i18n import tr

# Entrada: 120 MP cobreix càmeres de 100 MP i panoràmiques raonables.
# Un RGBA de 120 MP ocupa ~480 MB; amb les còpies del pipeline, pic ~1,5-2 GB.
MAX_INPUT_PIXELS = 120_000_000
MAX_INPUT_BYTES = 300 * 1024 * 1024

# Sortida personalitzada: d'un mínim útil fins a 8K UHD.
MIN_TARGET_W, MIN_TARGET_H = 320, 240
MAX_TARGET_W, MAX_TARGET_H = 7680, 4320

# Avís a partir d'aquest factor d'ampliació lineal.
LARGE_UPSCALE_WARNING = 2.0


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    width: int
    height: int

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)


PRESETS: dict[str, Target] = {
    "qhd": Target("qhd", "QHD 2560 × 1440", 2560, 1440),
    "fhd": Target("fhd", "Full HD 1920 × 1080", 1920, 1080),
    "uhd": Target("uhd", "4K UHD 3840 × 2160", 3840, 2160),
}
DEFAULT_PRESET = "qhd"


def custom_target(width: int, height: int) -> Target:
    """Valida una mida personalitzada dins dels límits raonables."""
    if not (MIN_TARGET_W <= width <= MAX_TARGET_W and MIN_TARGET_H <= height <= MAX_TARGET_H):
        raise errors.WSError(
            errors.INVALID_TARGET,
            tr("limits.invalid_target", minw=MIN_TARGET_W, minh=MIN_TARGET_H, maxw=MAX_TARGET_W, maxh=MAX_TARGET_H),
            f"{width}x{height}",
        )
    return Target("custom", tr("limits.custom", w=width, h=height), width, height)
