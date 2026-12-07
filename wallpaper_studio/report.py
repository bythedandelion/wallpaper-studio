"""Informe local del lot (JSON + CSV). Rutes relatives, sense miniatures ni dades personals."""
from __future__ import annotations

import csv
import json
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import __version__, engines
from .batch import BatchConfig, BatchSummary, Outcome


def _row(r) -> dict:
    d = asdict(r)
    d["outcome"] = r.outcome.value
    d["src_size"] = "%dx%d" % tuple(r.src_size)
    d["out_size"] = "%dx%d" % tuple(r.out_size) if r.out_name else ""
    d["seconds"] = round(r.seconds, 3)
    return d


def _exclusive_path(base: Path) -> Path:
    for n in range(1, 1000):
        p = base if n == 1 else base.with_name(f"{base.stem}_{n}{base.suffix}")
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return p
        except FileExistsError:
            continue
    raise OSError("No hi ha cap nom lliure per a l'informe")


def write_report(summary: BatchSummary, cfg: BatchConfig) -> list[Path]:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    eng = engines.get(cfg.engine_id)
    data = {
        "aplicacio": f"Wallpaper Studio {__version__}",
        "data": datetime.now().isoformat(timespec="seconds"),
        "estat": summary.status_label,
        "destinacio": "%dx%d" % tuple(cfg.target),
        "motor": {"id": eng.id, "nom": eng.label, "neuronal": eng.neural, "parametres": eng.params()},
        "politica_color": cfg.color_policy,
        "nitidesa": None if cfg.sharpen is None else asdict(cfg.sharpen),
        "totals": {o.value: summary.count(o) for o in Outcome},
        "avisos": summary.warnings,
        "elements": [_row(r) for r in summary.results],
    }
    jpath = _exclusive_path(Path(cfg.out_dir) / f"informe-{stamp}.json")
    jpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    cpath = _exclusive_path(Path(cfg.out_dir) / f"informe-{stamp}.csv")
    cols = ["rel_path", "outcome", "src_size", "out_size", "out_name", "engine_id", "neural",
            "composition", "seconds", "error_code", "error_message", "warnings"]
    with open(cpath, "w", newline="", encoding="utf-8-sig") as f:  # BOM: Excel llegeix bé els accents
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", delimiter=";")
        w.writeheader()
        for r in summary.results:
            row = _row(r)
            row["warnings"] = " | ".join(r.warnings)
            w.writerow(row)
    return [jpath, cpath]
