"""Benchmark reproduïble dels motors sobre el conjunt sintètic.

Procediment:
1. Referència QHD (2560×1440) generada amb llavor fixa (bench/testset.py).
2. Degradació controlada: reducció per mitjana de caixa (Image.reduce) a ×1/2 i ×1/4,
   i una variant ×1/2 + JPEG q=80 (artefactes de compressió).
3. Cada motor torna a la mida QHD amb el mateix pla (proporció coincident, sense retall).
4. Es mesuren PSNR, SSIM (luma), sobreoscil·lació local, temps (mediana) i memòria pic
   (procés separat). Es desen retalls 1:1 de les mateixes zones per a la revisió visual.

Ús:  .venv\\Scripts\\python.exe bench\\run_benchmark.py [--engines lanczos,bicubic,...] [--out bench/out]
"""
from __future__ import annotations

import argparse
import ctypes
import io
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))

import PIL  # noqa: E402
from PIL import Image  # noqa: E402

import testset  # noqa: E402
from wallpaper_studio import engines, metrics  # noqa: E402
from wallpaper_studio.imageio import LoadedImage  # noqa: E402
from wallpaper_studio.pipeline import RenderOptions, Sharpen, render_loaded  # noqa: E402

QHD = (2560, 1440)
CROPS = {  # mateixes zones per a totes les imatges (x, y, w, h) en coordenades QHD
    "centre": (1152, 592, 256, 256),
    "cantonada": (64, 64, 256, 256),
    "inferior": (1600, 1100, 256, 256),
}


def degrade(ref: Image.Image, kind: str) -> Image.Image:
    if kind == "x2":
        return ref.reduce(2)
    if kind == "x4":
        return ref.reduce(4)
    if kind == "x2_jpeg80":
        b = io.BytesIO()
        small = ref.reduce(2)
        if small.mode == "RGBA":
            return small  # JPEG no té alfa: aquesta variant no s'aplica
        small.save(b, "JPEG", quality=80)
        return Image.open(io.BytesIO(b.getvalue())).convert("RGB")
    raise ValueError(kind)


def variants(engine_ids: list[str]) -> list[tuple[str, str, Sharpen | None]]:
    out = []
    for e in engine_ids:
        out.append((e, e, None))
        if e == "lanczos":
            out.append(("lanczos+nitidesa", "lanczos", Sharpen()))
    return out


def peak_memory_mb(engine_id: str, src_size: tuple[int, int], dst: tuple[int, int]) -> float | None:
    if os.name != "nt":
        return None
    code = f"""
import sys, ctypes
from ctypes import wintypes
sys.path.insert(0, {str(ROOT)!r}); sys.path.insert(0, {str(ROOT / 'bench')!r})
import testset
from wallpaper_studio.imageio import LoadedImage
from wallpaper_studio.pipeline import RenderOptions, render_loaded
class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t),
                ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
k32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
def info():
    p = PMC(); p.cb = ctypes.sizeof(p)
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(p), p.cb):
        raise OSError(ctypes.get_last_error())
    return p
def ws():
    return info().PeakWorkingSetSize
import os
from PIL import Image
w, h = {src_size}
src = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))  # font barata: no marca el pic
base = info().WorkingSetSize
r = render_loaded(LoadedImage(src, None), RenderOptions(target={dst}, engine_id={engine_id!r}))
print((ws() - base) / 2**20)
"""
    try:
        res = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600)
        return round(float(res.stdout.strip().splitlines()[-1]), 1)
    except Exception:
        return None


def crop_sheet(name: str, ref: Image.Image, outs: dict[str, Image.Image], out_dir: Path) -> None:
    """Full de comparació: per a cada zona, referència i cada variant a escala 1:1 (sense reescalar)."""
    labels = ["referencia", *outs]
    cw, ch = 256, 256
    sheet = Image.new("RGB", (cw * len(labels), ch * len(CROPS)), (40, 40, 40))
    for r, (_z, (x, y, w, h)) in enumerate(CROPS.items()):
        for c, lab in enumerate(labels):
            src = ref if lab == "referencia" else outs[lab]
            tile = src.crop((x, y, x + w, y + h)).convert("RGBA")
            bg = Image.new("RGBA", tile.size, (128, 128, 128, 255))
            sheet.paste(Image.alpha_composite(bg, tile).convert("RGB"), (c * cw, r * ch))
    sheet.save(out_dir / f"retalls_{name}.png")
    (out_dir / f"retalls_{name}.txt").write_text("columnes: " + ", ".join(labels) + "\nfiles: " + ", ".join(CROPS), "utf-8")


def gpu_info() -> str:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        return r.stdout.strip() or "no disponible"
    except Exception:
        return "no disponible"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", default="original,bicubic,lanczos")
    ap.add_argument("--out", default=str(ROOT / "bench" / "out"))
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--kinds", default="x2,x4,x2_jpeg80")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    eng_ids = [e for e in args.engines.split(",") if e]
    for e in eng_ids:
        engines.get(e)  # falla de seguida si no hi és; mai se substitueix en silenci
    refs = testset.build()
    rows = []
    for kind in args.kinds.split(","):
        for name, ref in refs.items():
            src = degrade(ref, kind)
            if kind == "x2_jpeg80" and ref.mode == "RGBA":
                continue
            outs = {}
            for label, eid, sharp in variants(eng_ids):
                loaded = LoadedImage(src, None)
                opts = RenderOptions(target=QHD, engine_id=eid, sharpen=sharp)
                times = []
                for _ in range(args.repeats):
                    t0 = time.perf_counter()
                    rr = render_loaded(loaded, opts)
                    times.append(time.perf_counter() - t0)
                out = rr.image
                outs[label] = out
                rows.append({
                    "imatge": name, "degradacio": kind, "variant": label, "neuronal": rr.neural,
                    "psnr": round(metrics.psnr(ref, out), 2),
                    "ssim": round(metrics.ssim(ref, out), 4),
                    "sobreoscil": round(metrics.overshoot(ref, out), 4),
                    "ms_mediana": round(statistics.median(times) * 1000, 1),
                })
                print(f"{kind:10s} {name:22s} {label:18s} PSNR {rows[-1]['psnr']:6.2f} SSIM {rows[-1]['ssim']:.4f} "
                      f"sobre {rows[-1]['sobreoscil']:.4f} {rows[-1]['ms_mediana']:7.1f} ms", flush=True)
            if kind == "x2":
                crop_sheet(f"{kind}_{name}", ref, outs, out_dir)
    mem = {}
    for label, eid, _s in variants(eng_ids):
        if _s is None:
            mem[eid] = {"1280x720->QHD": peak_memory_mb(eid, (1280, 720), QHD),
                        "1920x1080->UHD": peak_memory_mb(eid, (1920, 1080), (3840, 2160))}
    env = {
        "data": time.strftime("%Y-%m-%d %H:%M"),
        "os": platform.platform(), "cpu": platform.processor(), "python": platform.python_version(),
        "pillow": PIL.__version__, "gpu": gpu_info(), "repeticions": args.repeats,
    }
    (out_dir / "resultats.json").write_text(json.dumps({"entorn": env, "files": rows, "memoria_mb": mem},
                                                       ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({"entorn": env, "memoria_mb": mem}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
