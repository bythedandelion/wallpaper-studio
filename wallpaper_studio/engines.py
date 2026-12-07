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
    label: str
    resample: Image.Resampling
    neural: bool = False
    exportable: bool = True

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


LANCZOS = PillowEngine("lanczos", "Lanczos (Pillow)", Image.Resampling.LANCZOS)
BICUBIC = PillowEngine("bicubic", "Bicúbic (Pillow)", Image.Resampling.BICUBIC)
# Vista d'inspecció: mostra els píxels originals ampliats sense interpolar. No s'exporta.
ORIGINAL_VIEW = PillowEngine(
    "original", "Original (píxels sense interpolar)", Image.Resampling.NEAREST, exportable=False
)

_REGISTRY: dict[str, Engine] = {e.id: e for e in (LANCZOS, BICUBIC, ORIGINAL_VIEW)}
DEFAULT_ENGINE = "lanczos"


def register(engine: Engine) -> None:
    _REGISTRY[engine.id] = engine


def all_engines(exportable_only: bool = False) -> list[Engine]:
    return [e for e in _REGISTRY.values() if e.exportable or not exportable_only]


def get(engine_id: str) -> Engine:
    eng = _REGISTRY.get(engine_id)
    if eng is None:
        raise errors.WSError(errors.ENGINE_UNAVAILABLE, f"Motor desconegut: {engine_id}")
    ok, reason = eng.availability()
    if not ok:
        raise errors.WSError(errors.ENGINE_UNAVAILABLE, f"El motor «{eng.label}» no està disponible.", reason)
    return eng
