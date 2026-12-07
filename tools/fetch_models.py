"""Baixa els pesos oficials de Real-ESRGAN i els verifica contra models/MANIFEST.json.

Només fa connexions a les URL del manifest (releases oficials a GitHub). Escriu primer un
fitxer .part i només el publica si la mida i el SHA-256 coincideixen. No executa res del que baixa.

Ús: .venv\\Scripts\\python.exe -I tools\\fetch_models.py
Després cal convertir-los a ONNX amb tools\\export_onnx.py (vegeu README).
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def main() -> int:
    manifest = json.loads((MODELS / "MANIFEST.json").read_text("utf-8"))
    total = sum(f["bytes"] for f in manifest["fitxers"].values())
    print(f"Es baixaran {len(manifest['fitxers'])} fitxers ({total / 1e6:.0f} MB) des de github.com.")
    for name, f in manifest["fitxers"].items():
        dst = MODELS / name
        if dst.exists() and hashlib.sha256(dst.read_bytes()).hexdigest() == f["sha256"]:
            print(f"{name}: ja present i verificat")
            continue
        part = dst.with_suffix(dst.suffix + ".part")
        req = urllib.request.Request(f["url"], headers={"User-Agent": "WallpaperStudio-model-fetch"})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
            while chunk := r.read(1 << 20):
                out.write(chunk)
        data = part.read_bytes()
        if len(data) != f["bytes"] or hashlib.sha256(data).hexdigest() != f["sha256"]:
            part.unlink()
            print(f"{name}: la mida o el SHA-256 NO coincideixen; s'ha descartat", file=sys.stderr)
            return 1
        part.replace(dst)
        print(f"{name}: baixat i verificat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
