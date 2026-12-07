"""Genera taules Markdown a partir de bench/out/resultats.json (cap xifra escrita a mà)."""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "bench" / "out" / "resultats.json"
    d = json.loads(path.read_text("utf-8"))
    rows = d["files"]
    out = []
    env = d["entorn"]
    out.append(f"Dades generades el {env['data']} · {env['os']} · Python {env['python']} · Pillow {env['pillow']} · "
               f"{env['repeticions']} repeticions per mesura de temps (mediana).\n")
    out.append("### Mitjanes per degradació i variant\n")
    out.append("| Degradació | Variant | PSNR mitjà (dB) | SSIM mitjà | Sobreoscil·lació mitjana | Deriva de color màx. | Temps mitjà (ms) |")
    out.append("|---|---|---:|---:|---:|---:|---:|")
    agg = defaultdict(list)
    for r in rows:
        agg[(r["degradacio"], r["variant"])].append(r)
    for (deg, var), rs in agg.items():
        out.append(f"| {deg} | {var} | {statistics.mean(x['psnr'] for x in rs):.2f} | "
                   f"{statistics.mean(x['ssim'] for x in rs):.4f} | {statistics.mean(x['sobreoscil'] for x in rs):.4f} | "
                   f"{max(x.get('deriva_color', 0) for x in rs):.2f} | "
                   f"{statistics.mean(x['ms_mediana'] for x in rs):.1f} |")
    out.append("\n### Detall ×2 (1280×720 → 2560×1440)\n")
    out.append("| Imatge | Variant | PSNR | SSIM | Sobreoscil·lació | Deriva de color | ms |")
    out.append("|---|---|---:|---:|---:|---:|---:|")
    for r in rows:
        if r["degradacio"] == "x2":
            out.append(f"| {r['imatge']} | {r['variant']} | {r['psnr']:.2f} | {r['ssim']:.4f} | {r['sobreoscil']:.4f} | {r.get('deriva_color', 0):.2f} | {r['ms_mediana']:.1f} |")
    out.append("\n### Memòria addicional pic per redimensionament (procés separat)\n")
    out.append("| Motor | 1280×720 → QHD (MB) | 1920×1080 → UHD (MB) |")
    out.append("|---|---:|---:|")
    for e, m in d["memoria_mb"].items():
        out.append(f"| {e} | {m['1280x720->QHD']} | {m['1920x1080->UHD']} |")
    if d.get("vram_proces_net_mb"):
        out.append("\n### VRAM (procés net, 1280×720 → QHD)\n")
        out.append("| Motor | Pic de VRAM sobre la base de l'adaptador (MB) |")
        out.append("|---|---:|")
        for e, v in d["vram_proces_net_mb"].items():
            out.append(f"| {e} | {v} |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
