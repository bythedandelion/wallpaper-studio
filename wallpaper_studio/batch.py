"""Execució d'un lot aprovat per l'usuari. Errors independents per element i cancel·lació real."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from . import engines, errors, fsutil
from .export import check_output_dir, export_png, output_name
from .geometry import FitMode
from .i18n import tr
from .inventory import InventoryItem
from .pipeline import RenderOptions, Sharpen, render_path


class Outcome(str, Enum):
    DONE = "completada"
    FAILED = "error"
    PENDING = "pendent (no processada)"

    @property
    def label(self) -> str:
        """Nom per mostrar a l'usuari (el valor és estable i surt als informes)."""
        return tr(f"outcome.{self.name}")


@dataclass
class Job:
    item: InventoryItem
    mode: FitMode | None = None
    anchor: tuple[float, float] = (0.5, 0.5)


@dataclass
class BatchConfig:
    source_root: Path
    out_dir: Path
    target: tuple[int, int]
    engine_id: str = engines.DEFAULT_ENGINE
    color_policy: str = "srgb"
    pad_color: tuple[int, int, int] = (0, 0, 0)
    sharpen: Sharpen | None = None


@dataclass
class JobResult:
    rel_path: str
    outcome: Outcome
    src_size: tuple[int, int] = (0, 0)
    out_size: tuple[int, int] = (0, 0)
    out_name: str = ""
    engine_id: str = ""
    neural: bool = False
    composition: str = ""
    params: dict = field(default_factory=dict)
    seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)
    error_code: str = ""
    error_message: str = ""


@dataclass
class BatchSummary:
    results: list[JobResult]
    cancelled: bool
    warnings: list[str]
    report_paths: list[Path] = field(default_factory=list)

    def count(self, outcome: Outcome) -> int:
        return sum(1 for r in self.results if r.outcome is outcome)

    @property
    def status_label(self) -> str:
        if self.cancelled:
            return tr("batch.cancelled")
        if self.count(Outcome.FAILED):
            return tr("batch.completed_errors")
        return tr("batch.completed")


ProgressCb = Callable[[int, int, str, JobResult | None], None]


def _run_one(job: Job, cfg: BatchConfig, cancel: threading.Event) -> JobResult:
    it = job.item
    res = JobResult(it.rel_path, Outcome.FAILED, src_size=(it.width, it.height), engine_id=cfg.engine_id)
    t0 = time.perf_counter()
    try:
        src = Path(it.abs_path)
        fsutil.ensure_inside(src, cfg.source_root)
        if it.sha256 and fsutil.sha256_file(src) != it.sha256:
            raise errors.WSError(errors.SOURCE_CHANGED, tr("batch.source_changed"))
        opts = RenderOptions(
            target=cfg.target, mode=job.mode, anchor=job.anchor, engine_id=cfg.engine_id,
            color_policy=cfg.color_policy, pad_color=cfg.pad_color, sharpen=cfg.sharpen,
        )
        rr = render_path(src, opts, cancel)
        if cancel.is_set():
            raise errors.WSError(errors.CANCELLED, tr("error.cancelled"))
        info = export_png(rr, cfg.out_dir, output_name(src.stem, rr.image.size, rr.engine_id))
        res.outcome = Outcome.DONE
        res.engine_id = rr.engine_id  # motor usat realment (en mode mixt pot ser Lanczos)
        res.out_size, res.out_name = info.size, info.path.name
        res.neural, res.params, res.warnings = rr.neural, rr.params, rr.warnings
        res.composition = rr.plan.describe()
    except errors.WSError as e:
        if e.code == errors.CANCELLED:
            res.outcome = Outcome.PENDING
        res.error_code, res.error_message = e.code, e.message + (f" ({e.detail})" if e.detail else "")
    except Exception as e:  # error inesperat: es registra, no s'amaga
        res.error_code, res.error_message = "UNEXPECTED", repr(e)
    res.seconds = time.perf_counter() - t0
    return res


def run_batch(
    jobs: list[Job],
    cfg: BatchConfig,
    cancel: threading.Event | None = None,
    progress: ProgressCb | None = None,
    write_report: bool = True,
) -> BatchSummary:
    cancel = cancel or threading.Event()
    warns = check_output_dir(cfg.out_dir, cfg.source_root)
    engines.get(cfg.engine_id)  # falla abans de començar si el motor no hi és
    for j in jobs:
        if not j.item.ok:
            raise errors.WSError(errors.INVALID_OPTION, tr("batch.not_usable", name=j.item.rel_path))
    results: list[JobResult] = []
    total = len(jobs)
    for i, job in enumerate(jobs):
        if cancel.is_set():
            break
        if progress:
            progress(i, total, job.item.rel_path, None)
        r = _run_one(job, cfg, cancel)
        results.append(r)
        if progress:
            progress(i + 1, total, job.item.rel_path, r)
    done = {r.rel_path for r in results}
    for job in jobs:
        if job.item.rel_path not in done:
            results.append(JobResult(job.item.rel_path, Outcome.PENDING, src_size=(job.item.width, job.item.height)))
    summary = BatchSummary(results, cancel.is_set(), warns)
    if write_report:
        from .report import write_report as _write

        summary.report_paths = _write(summary, cfg)
    return summary
