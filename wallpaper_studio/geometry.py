"""Geometria pura: com passar de la mida d'origen a la de destinació sense deformar.

Un únic remostreig: el retall s'expressa com a `box` (coordenades d'origen, amb decimals)
de `Image.resize`, de manera que retall i escalat es fan en una sola operació.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from . import errors
from .i18n import tr

# Diferència màxima, en píxels de destinació, per considerar que la proporció coincideix.
ASPECT_TOLERANCE_PX = 0.5


class FitMode(str, Enum):
    CROP = "retall"   # omple el destí i retalla l'excedent
    PAD = "marges"    # encabeix la imatge sencera i afegeix marges de color pla

    @property
    def label(self) -> str:
        """Nom per mostrar a l'usuari (el valor és estable i surt als informes)."""
        return tr(f"fitmode.{self.name}")


@dataclass(frozen=True)
class Plan:
    src_size: tuple[int, int]
    dst_size: tuple[int, int]
    mode: FitMode | None          # None = la proporció ja coincideix
    crop_box: tuple[float, float, float, float]  # regió d'origen que es fa servir
    content_size: tuple[int, int]  # mida del contingut remostrejat
    offset: tuple[int, int]        # posició del contingut dins del llenç
    scale: float                   # factor lineal origen -> destí
    resample_needed: bool          # False: només retall enter o còpia

    @property
    def is_upscale(self) -> bool:
        return self.scale > 1.0 + 1e-9

    @property
    def needs_canvas(self) -> bool:
        return self.content_size != self.dst_size

    def describe(self) -> str:
        if self.mode is None:
            base = tr("geometry.match")
        elif self.mode is FitMode.CROP:
            x0, y0, x1, y1 = self.crop_box
            base = tr("geometry.crop", w=f"{x1 - x0:.0f}", h=f"{y1 - y0:.0f}")
        else:
            base = tr("geometry.pad", w=self.content_size[0], h=self.content_size[1])
        if not self.resample_needed:
            return tr("geometry.no_rescale", base=base)
        return tr("geometry.upscale" if self.is_upscale else "geometry.downscale", base=base, scale=f"{self.scale:.3f}")


def aspect_matches(src: tuple[int, int], dst: tuple[int, int]) -> bool:
    sw, sh = src
    dw, dh = dst
    s = dh / sh
    return abs(sw * s - dw) <= ASPECT_TOLERANCE_PX


def _validate(src: tuple[int, int], dst: tuple[int, int]) -> None:
    if min(src) < 1 or min(dst) < 1:
        raise errors.WSError(errors.INVALID_TARGET, tr("geometry.invalid"), f"{src} -> {dst}")


def _clamp01(v: float) -> float:
    return min(1.0, max(0.0, float(v)))


def make_plan(
    src: tuple[int, int],
    dst: tuple[int, int],
    mode: FitMode | None,
    anchor: tuple[float, float] = (0.5, 0.5),
) -> Plan:
    """Calcula el pla. Si la proporció no coincideix i `mode` és None, demana decisió explícita."""
    _validate(src, dst)
    sw, sh = src
    dw, dh = dst
    ax, ay = _clamp01(anchor[0]), _clamp01(anchor[1])

    if aspect_matches(src, dst):
        same = (sw, sh) == (dw, dh)
        return Plan(src, dst, None, (0.0, 0.0, float(sw), float(sh)), dst, (0, 0), dh / sh, not same)

    if mode is None:
        raise errors.WSError(
            errors.NEEDS_COMPOSITION,
            tr("geometry.needs_mode"),
            f"{sw}x{sh} -> {dw}x{dh}",
        )

    if mode is FitMode.CROP:
        s = max(dw / sw, dh / sh)
        cw, ch = min(sw, dw / s), min(sh, dh / s)  # limita l'error de coma flotant
        x0, y0 = max(0.0, (sw - cw) * ax), max(0.0, (sh - ch) * ay)
        if abs(s - 1.0) < 1e-12:  # mateixa escala: retall enter, cap remostreig
            x0, y0 = round(x0), round(y0)
            return Plan(src, dst, mode, (x0, y0, x0 + dw, y0 + dh), dst, (0, 0), 1.0, False)
        return Plan(src, dst, mode, (x0, y0, x0 + cw, y0 + ch), dst, (0, 0), s, True)

    if mode is FitMode.PAD:
        s = min(dw / sw, dh / sh)
        cw, ch = max(1, round(sw * s)), max(1, round(sh * s))
        ox, oy = round((dw - cw) * ax), round((dh - ch) * ay)
        return Plan(src, dst, mode, (0.0, 0.0, float(sw), float(sh)), (cw, ch), (ox, oy), s, (cw, ch) != (sw, sh))

    raise errors.WSError(errors.INVALID_OPTION, tr("geometry.unknown_mode", mode=mode))
