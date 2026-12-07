"""Motor neuronal OPCIONAL (Real-ESRGAN convertit a ONNX, executat amb ONNX Runtime).

- Component opcional: si falten els models o onnxruntime, el motor surt com a «no disponible»
  amb el motiu real i l'aplicació clàssica continua funcionant.
- Sense canvis de backend silenciosos: cada dispositiu (CPU / GPU DirectML) és un motor diferent,
  i a DirectML es desactiva el fallback automàtic a CPU d'ONNX Runtime.
- El resultat és una RECONSTRUCCIÓ ESTIMADA: el model pot inventar textura o modificar vores.
- Pipeline: retall enter que cobreix la zona → ×4 per tessel·les amb solapament → un sol pas
  Lanczos fins a la mida final (segon remostreig inevitable, declarat als paràmetres).
  L'alfa no passa pel model: es remostreja amb Lanczos.
- Només s'aplica quan cal ampliar; en una reducció retorna un error explícit.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from . import engines, errors
from .geometry import Plan

SCALE = 4
TILE = 256          # píxels d'entrada per tessel·la
TILE_PAD = 16       # context extra a cada costat (es descarta a la sortida)
MAX_UPSCALED_PIXELS = 160_000_000  # ~480 MB en uint8 RGB: límit de memòria explícit

MODELS = {
    "realesr-general-x4v3": ("realesr-general-x4v3.onnx", "Real-ESRGAN general x4v3 (petit)"),
    "realesrgan-x4plus": ("realesrgan-x4plus.onnx", "Real-ESRGAN x4plus (gran)"),
}
DEVICES = {
    "cpu": ("CPUExecutionProvider", "CPU"),
    "dml": ("DmlExecutionProvider", "GPU DirectML"),
}

_lock = threading.Lock()
_sessions: dict[tuple[str, str], object] = {}
# DirectML no admet crides Run() concurrents a la mateixa sessió (corromp el heap, 0xc0000374):
# cada sessió té el seu pany i les inferències s'hi serialitzen tessel·la a tessel·la.
_run_locks: dict[tuple[str, str], threading.Lock] = {}
_hash_ok: dict[Path, bool] = {}


def models_dir() -> Path:
    env = os.environ.get("WALLPAPER_STUDIO_MODELS_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[1] / "models"


def _ort():
    """Importa onnxruntime traduint els errors habituals a un motiu comprensible."""
    try:
        import onnxruntime as ort  # noqa: PLC0415 (import tardà: component opcional)

        return ort, ""
    except ImportError as e:
        msg = str(e)
        if "demasiado largo" in msg or "too long" in msg or "206" in msg:
            return None, ("ONNX Runtime no es pot carregar perquè la ruta del projecte és massa llarga per a Windows. "
                          "Mou el projecte a una ruta curta (p. ex. C:\\WallpaperStudio).")
        return None, f"ONNX Runtime no està instal·lat o no es pot carregar ({msg})."
    except OSError as e:
        return None, f"ONNX Runtime no es pot carregar ({e})."


def _check_hash(path: Path) -> bool:
    if path in _hash_ok:
        return _hash_ok[path]
    ok = False
    try:
        manifest = json.loads((path.parent / "MANIFEST.json").read_text("utf-8"))
        expected = manifest["onnx"][path.name]["sha256"]
        ok = hashlib.sha256(path.read_bytes()).hexdigest() == expected
    except Exception:
        ok = False
    _hash_ok[path] = ok
    return ok


@dataclass
class OnnxSREngine:
    model: str
    device: str
    neural: bool = True
    exportable: bool = True
    id: str = field(init=False)
    label: str = field(init=False)

    def __post_init__(self) -> None:
        self.id = f"{self.model}-{self.device}"
        self.label = f"{MODELS[self.model][1]} · {DEVICES[self.device][1]}"

    @property
    def path(self) -> Path:
        return models_dir() / MODELS[self.model][0]

    def availability(self) -> tuple[bool, str]:
        if not self.path.exists():
            return False, "model no instal·lat"
        if not _check_hash(self.path):
            return False, "el SHA-256 del model no coincideix amb models/MANIFEST.json"
        ort, why = _ort()
        if ort is None:
            return False, why
        if DEVICES[self.device][0] not in ort.get_available_providers():
            return False, f"el proveïdor {DEVICES[self.device][0]} no és disponible en aquest equip"
        return True, ""

    def params(self) -> dict:
        ort, _ = _ort()
        return {
            "model": self.model, "fitxer": self.path.name, "escala_model": SCALE,
            "proveidor": DEVICES[self.device][0], "onnxruntime": getattr(ort, "__version__", "?"),
            "tessel·la": TILE, "solapament": TILE_PAD,
            "postprocés": "Lanczos (Pillow) fins a la mida final; alfa amb Lanczos",
            "fallback_cpu": "desactivat" if self.device == "dml" else "n/a",
        }

    def _session(self):
        key = (self.model, self.device)
        with _lock:
            if key in _sessions:
                return _sessions[key]
            ok, why = self.availability()
            if not ok:
                raise errors.WSError(errors.ENGINE_UNAVAILABLE, f"El motor «{self.label}» no està disponible.", why)
            ort, _ = _ort()
            so = ort.SessionOptions()
            so.log_severity_level = 3
            if self.device == "dml":
                so.enable_mem_pattern = False
                so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                so.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
            try:
                s = ort.InferenceSession(str(self.path), so, providers=[DEVICES[self.device][0]])
            except Exception as e:
                raise errors.WSError(errors.ENGINE_FAILED, f"No s'ha pogut iniciar «{self.label}».", repr(e)) from e
            _sessions[key] = s
            _run_locks[key] = threading.Lock()
            return s

    def upscale(self, rgb: Image.Image, cancel: threading.Event | None = None) -> Image.Image:
        """×4 per tessel·les. Entrada RGB 8 bits; sortida RGB 8 bits."""
        w, h = rgb.size
        if w * h * SCALE * SCALE > MAX_UPSCALED_PIXELS:
            raise errors.WSError(errors.ENGINE_FAILED, "La zona és massa gran per al motor neuronal (límit de memòria).",
                                 f"{w}x{h}")
        sess = self._session()
        run_lock = _run_locks[(self.model, self.device)]
        src = np.asarray(rgb, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        out = np.empty((h * SCALE, w * SCALE, 3), dtype=np.uint8)
        nty, ntx = math.ceil(h / TILE), math.ceil(w / TILE)
        for ty in range(nty):
            for tx in range(ntx):
                if cancel is not None and cancel.is_set():
                    raise errors.WSError(errors.CANCELLED, "Operació cancel·lada.")
                x0, y0 = tx * TILE, ty * TILE
                x1, y1 = min(x0 + TILE, w), min(y0 + TILE, h)
                px0, py0 = max(x0 - TILE_PAD, 0), max(y0 - TILE_PAD, 0)
                px1, py1 = min(x1 + TILE_PAD, w), min(y1 + TILE_PAD, h)
                try:
                    with run_lock:
                        y = sess.run(None, {"input": np.ascontiguousarray(src[:, :, py0:py1, px0:px1])})[0][0]
                except Exception as e:
                    raise errors.WSError(errors.ENGINE_FAILED, f"«{self.label}» ha fallat durant la inferència.", repr(e)) from e
                cy0, cx0 = (y0 - py0) * SCALE, (x0 - px0) * SCALE
                core = y[:, cy0:cy0 + (y1 - y0) * SCALE, cx0:cx0 + (x1 - x0) * SCALE]
                out[y0 * SCALE:y1 * SCALE, x0 * SCALE:x1 * SCALE] = (
                    np.clip(core, 0.0, 1.0).transpose(1, 2, 0) * 255.0 + 0.5).astype(np.uint8)
        return Image.fromarray(out, "RGB")

    def render(self, img: Image.Image, plan: Plan, cancel: threading.Event | None = None) -> Image.Image:
        if not (plan.resample_needed and plan.is_upscale):
            raise errors.WSError(errors.INVALID_OPTION,
                                 "El motor neuronal només s'aplica quan cal ampliar; tria un motor clàssic per a aquesta imatge.")
        cx0, cy0, cx1, cy1 = plan.crop_box
        ix0, iy0 = max(0, math.floor(cx0)), max(0, math.floor(cy0))
        ix1, iy1 = min(img.width, math.ceil(cx1)), min(img.height, math.ceil(cy1))
        region = img.crop((ix0, iy0, ix1, iy1))
        alpha = region.getchannel("A") if region.mode in ("RGBA", "LA") else None
        up = self.upscale(region.convert("RGB"), cancel)
        rel = (cx0 - ix0, cy0 - iy0, cx1 - ix0, cy1 - iy0)
        box_up = tuple(v * SCALE for v in rel)
        content = up.resize(plan.content_size, Image.Resampling.LANCZOS, box=box_up, reducing_gap=None)
        if alpha is not None:
            a = alpha.resize(plan.content_size, Image.Resampling.LANCZOS, box=rel, reducing_gap=None)
            content = content.convert("RGBA")
            content.putalpha(a)
        return content


def register_available_models() -> list[str]:
    """Registra els motors dels models presents a disc (encara que el runtime no hi sigui:
    llavors sortiran com a no disponibles, amb el motiu)."""
    ids = []
    for model, (fname, _label) in MODELS.items():
        if (models_dir() / fname).exists():
            for dev in DEVICES:
                eng = OnnxSREngine(model, dev)
                engines.register(eng)
                mixed = engines.MixedEngine(eng)
                engines.register(mixed)
                ids += [eng.id, mixed.id]
    return ids
