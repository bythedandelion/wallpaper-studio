"""Pipeline de renderització en memòria: càrrega -> pla -> motor -> nitidesa opcional -> llenç."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageFilter

from . import engines, errors, limits
from .geometry import FitMode, Plan, make_plan
from .imageio import LoadedImage, load_for_processing


@dataclass(frozen=True)
class Sharpen:
    """Màscara de desenfocament moderada. Desactivada per defecte; límits estrets per evitar halos."""

    radius: float = 1.0
    percent: int = 40
    threshold: int = 3

    RADIUS_RANGE = (0.3, 2.0)
    PERCENT_RANGE = (0, 120)
    THRESHOLD_RANGE = (0, 10)

    def validated(self) -> "Sharpen":
        r0, r1 = self.RADIUS_RANGE
        p0, p1 = self.PERCENT_RANGE
        t0, t1 = self.THRESHOLD_RANGE
        if not (r0 <= self.radius <= r1 and p0 <= self.percent <= p1 and t0 <= self.threshold <= t1):
            raise errors.WSError(errors.INVALID_OPTION, "Paràmetres de nitidesa fora de límits.", repr(self))
        return self


@dataclass(frozen=True)
class RenderOptions:
    target: tuple[int, int]
    mode: FitMode | None = None
    anchor: tuple[float, float] = (0.5, 0.5)
    engine_id: str = engines.DEFAULT_ENGINE
    color_policy: str = "srgb"
    pad_color: tuple[int, int, int] = (0, 0, 0)
    sharpen: Sharpen | None = None


@dataclass
class RenderResult:
    image: Image.Image
    icc: bytes | None
    plan: Plan
    engine_id: str
    engine_label: str
    neural: bool
    engine_seconds: float
    total_seconds: float
    params: dict
    warnings: list[str] = field(default_factory=list)


def check_cancel(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise errors.WSError(errors.CANCELLED, "Operació cancel·lada.")


def _apply_sharpen(img: Image.Image, sh: Sharpen) -> Image.Image:
    flt = ImageFilter.UnsharpMask(radius=sh.radius, percent=sh.percent, threshold=sh.threshold)
    if img.mode in ("RGBA", "LA"):  # no s'aplica a l'alfa
        alpha = img.getchannel("A")
        color = img.convert("RGB" if img.mode == "RGBA" else "L").filter(flt)
        out = color.convert(img.mode)
        out.putalpha(alpha)
        return out
    return img.filter(flt)


def _compose(content: Image.Image, plan: Plan, pad: tuple[int, int, int]) -> Image.Image:
    if not plan.needs_canvas:
        return content
    mode = content.mode
    if mode in ("L", "LA"):
        gray = round(0.299 * pad[0] + 0.587 * pad[1] + 0.114 * pad[2])
        fill = gray if mode == "L" else (gray, 255)
    else:
        fill = tuple(pad) if mode == "RGB" else (*pad, 255)
    canvas = Image.new(mode, plan.dst_size, fill)
    canvas.paste(content, plan.offset)  # còpia directa: l'alfa de la imatge es conserva
    return canvas


def render_loaded(loaded: LoadedImage, opts: RenderOptions, cancel: threading.Event | None = None) -> RenderResult:
    t0 = time.perf_counter()
    engine = engines.get(opts.engine_id)
    plan = make_plan(loaded.size, opts.target, opts.mode, opts.anchor)
    warnings = list(loaded.notes)
    if plan.scale >= limits.LARGE_UPSCALE_WARNING and plan.resample_needed:
        warnings.append(
            f"Ampliació ×{plan.scale:.2f}: la mida de sortida no implica resolució nativa ni detall recuperat."
        )
    chosen = engine.select(plan) if hasattr(engine, "select") else engine  # mode mixt: es resol per imatge
    check_cancel(cancel)
    te = time.perf_counter()
    try:
        content = chosen.render(loaded.image, plan, cancel)
    except errors.WSError:
        raise
    except MemoryError as e:
        raise errors.WSError(errors.ENGINE_FAILED, "Memòria insuficient per processar la imatge.") from e
    except Exception as e:
        raise errors.WSError(errors.ENGINE_FAILED, f"El motor «{chosen.label}» ha fallat.", repr(e)) from e
    engine_s = time.perf_counter() - te
    if content.size != plan.content_size:
        raise errors.WSError(errors.ENGINE_FAILED, "El motor ha retornat una mida inesperada.", f"{content.size}")
    check_cancel(cancel)
    params = dict(chosen.params())
    if chosen is not engine:
        params["mode_mixt"] = engine.id
    if opts.sharpen is not None:
        sh = opts.sharpen.validated()
        content = _apply_sharpen(content, sh)
        params["nitidesa"] = {"radius": sh.radius, "percent": sh.percent, "threshold": sh.threshold}
    out = _compose(content, plan, opts.pad_color)
    if out is loaded.image:  # no compartir l'objecte amb la imatge carregada
        out = out.copy()
    # Política de metadades: no es propaga res de l'original (EXIF, XMP, ICC implícit).
    # L'únic perfil que s'escriu és `icc`, de manera explícita.
    out.info = {}
    if plan.needs_canvas:
        params["color_marges"] = "#%02x%02x%02x" % tuple(opts.pad_color)
    return RenderResult(
        image=out,
        icc=loaded.icc_out,
        plan=plan,
        engine_id=chosen.id,
        engine_label=chosen.label + (" (mode mixt)" if chosen is not engine else ""),
        neural=chosen.neural,
        engine_seconds=engine_s,
        total_seconds=time.perf_counter() - t0,
        params=params,
        warnings=warnings,
    )


def render_path(path: Path, opts: RenderOptions, cancel: threading.Event | None = None) -> RenderResult:
    loaded = load_for_processing(Path(path), opts.color_policy)
    return render_loaded(loaded, opts, cancel)
