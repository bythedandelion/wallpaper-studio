"""Contracte comú dels motors i motors clàssics (Pillow).

Un motor rep la imatge normalitzada i el `Plan`, i retorna el contingut a `plan.content_size`.
Els motors neuronals (opcionals) s'han de registrar a part i declarar `neural = True`;
la GUI i l'informe ho mostren explícitament. Mai hi ha canvi de motor silenciós:
si un motor no està disponible, es retorna ENGINE_UNAVAILABLE.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from . import errors
from .geometry import Plan
from .i18n import tr


class Engine(Protocol):
    id: str
    label: str
    neural: bool
    exportable: bool  # False per a vistes només d'inspecció

    def availability(self) -> tuple[bool, str]: ...

    def render(self, img: Image.Image, plan: Plan, cancel: threading.Event | None = None) -> Image.Image: ...

    def params(self) -> dict: ...


@dataclass
class PillowEngine:
    id: str
    name: str  # clau de traducció (engine.*) o nom literal
    resample: Image.Resampling
    neural: bool = False
    exportable: bool = True

    @property
    def label(self) -> str:
        return tr(self.name)

    def availability(self) -> tuple[bool, str]:
        return True, ""

    def params(self) -> dict:
        return {"biblioteca": "Pillow", "filtre": self.resample.name, "reducing_gap": None}

    def render(self, img: Image.Image, plan: Plan, cancel: threading.Event | None = None) -> Image.Image:
        if not plan.resample_needed:
            box = tuple(int(round(v)) for v in plan.crop_box)
            if box == (0, 0, img.width, img.height):
                return img.copy()
            return img.crop(box)
        # Un sol remostreig des de l'original; Pillow premultiplica l'alfa en RGBA/LA.
        return img.resize(plan.content_size, self.resample, box=plan.crop_box, reducing_gap=None)


LANCZOS = PillowEngine("lanczos", "engine.lanczos", Image.Resampling.LANCZOS)
BICUBIC = PillowEngine("bicubic", "engine.bicubic", Image.Resampling.BICUBIC)
# Vista d'inspecció: mostra els píxels originals ampliats sense interpolar. No s'exporta.
ORIGINAL_VIEW = PillowEngine(
    "original", "engine.original", Image.Resampling.NEAREST, exportable=False
)

class MixedEngine:
    """Mode mixt, triat explícitament per l'usuari: `upscaler` (neuronal) on cal ampliar i
    `downscaler` (Lanczos) on cal reduir o només retallar. No és un canvi silenciós: el
    resultat de cada imatge registra el motor que s'hi ha fet servir realment. Si el motor
    d'ampliació no està disponible, el mode mixt tampoc no ho està (no hi ha fallback)."""

    exportable = True

    def __init__(self, upscaler: Engine, downscaler: Engine = LANCZOS) -> None:
        self.upscaler, self.downscaler = upscaler, downscaler
        self.id = f"mixt-{upscaler.id}"
        self.neural = upscaler.neural

    @property
    def label(self) -> str:
        return tr("engine.mixed", up=self.upscaler.label, down=self.downscaler.label.split(" (")[0])

    def availability(self) -> tuple[bool, str]:
        return self.upscaler.availability()

    def params(self) -> dict:
        return {"mode": "mixt", "ampliar": self.upscaler.id, "reduir": self.downscaler.id}

    def select(self, plan: Plan) -> Engine:
        return self.upscaler if plan.resample_needed and plan.is_upscale else self.downscaler

    def render(self, img: Image.Image, plan: Plan, cancel: threading.Event | None = None) -> Image.Image:
        return self.select(plan).render(img, plan, cancel)


_REGISTRY: dict[str, Engine] = {e.id: e for e in (LANCZOS, BICUBIC, ORIGINAL_VIEW)}
DEFAULT_ENGINE = "lanczos"


def register(engine: Engine) -> None:
    _REGISTRY[engine.id] = engine


_optional_loaded = False


def load_optional() -> None:
    """Registra els motors opcionals (neuronals) si els seus models són presents. No importa
    onnxruntime: això només passa quan es consulta la disponibilitat o s'usa el motor."""
    global _optional_loaded
    if _optional_loaded:
        return
    _optional_loaded = True
    from . import neural  # noqa: PLC0415

    neural.register_available_models()


def all_engines(exportable_only: bool = False) -> list[Engine]:
    load_optional()
    return [e for e in _REGISTRY.values() if e.exportable or not exportable_only]


def get(engine_id: str) -> Engine:
    load_optional()
    eng = _REGISTRY.get(engine_id)
    if eng is None:
        raise errors.WSError(errors.ENGINE_UNAVAILABLE, tr("engine.unknown", id=engine_id))
    ok, reason = eng.availability()
    if not ok:
        raise errors.WSError(errors.ENGINE_UNAVAILABLE, tr("engine.unavailable", engine=eng.label), reason)
    return eng
