"""Inventari d'una carpeta escollida per l'usuari. Només llegeix; no processa res."""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from enum import Enum
from math import gcd
from pathlib import Path
from typing import Callable, Iterable

from . import errors, fsutil, imageio
from .export import TMP_PREFIX
from .i18n import tr

# Extensions que es consideren imatges (les compatibles i les que cal declarar incompatibles).
SUPPORTED_EXT = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp"}
OTHER_IMAGE_EXT = {".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".avif", ".jxl", ".ico", ".psd", ".raw",
                   ".cr2", ".nef", ".arw", ".dng", ".svg", ".tga", ".jp2"}
_FORMAT_EXT = {"PNG": {".png"}, "JPEG": {".jpg", ".jpeg", ".jpe", ".jfif"}, "WEBP": {".webp"}}


class Status(str, Enum):
    OK = "apta"
    UNSUPPORTED = "format no compatible"
    CORRUPT = "malmesa"
    ANIMATED = "animada"
    TOO_LARGE = "massa gran"
    ERROR = "error de lectura"

    @property
    def label(self) -> str:
        """Nom per mostrar a l'usuari (el valor és estable)."""
        return tr(f"status.{self.name}")


_CODE_TO_STATUS = {
    errors.UNSUPPORTED_FORMAT: Status.UNSUPPORTED,
    errors.CORRUPT: Status.CORRUPT,
    errors.ANIMATED: Status.ANIMATED,
    errors.TOO_LARGE: Status.TOO_LARGE,
}


@dataclass
class InventoryItem:
    rel_path: str
    abs_path: Path
    size_bytes: int
    status: Status
    message: str = ""
    format: str | None = None
    width: int = 0
    height: int = 0
    orientation: int = 1
    mode: str = ""
    has_alpha: bool = False
    icc: str | None = None
    sha256: str = ""
    duplicate_of: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status is Status.OK

    @property
    def aspect_label(self) -> str:
        if not self.width or not self.height:
            return ""
        g = gcd(self.width, self.height)
        a, b = self.width // g, self.height // g
        ratio = self.width / self.height
        return f"{a}:{b}" if a <= 32 and b <= 32 else f"{ratio:.3f}:1"


@dataclass
class Inventory:
    root: Path
    items: list[InventoryItem]
    skipped_links: int = 0
    ignored_files: int = 0
    cancelled: bool = False

    def duplicates(self) -> dict[str, list[str]]:
        groups: dict[str, list[str]] = {}
        for it in self.items:
            if it.sha256:
                groups.setdefault(it.sha256, []).append(it.rel_path)
        return {h: v for h, v in groups.items() if len(v) > 1}


def iter_files(root: Path, recursive: bool, exclude: Iterable[Path] = ()) -> tuple[list[Path], int]:
    """Recorre la carpeta sense seguir enllaços ni junctions i sense entrar a carpetes excloses."""
    root = Path(root)
    excl = [fsutil.resolve(Path(p)) for p in exclude]
    out: list[Path] = []
    skipped = 0
    stack = [root]
    seen: set[str] = set()
    while stack:
        d = stack.pop()
        key = os.path.normcase(str(fsutil.resolve(d)))
        if key in seen:  # protecció addicional contra bucles
            continue
        seen.add(key)
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name.casefold())
        except OSError:
            continue
        for e in entries:
            p = Path(e.path)
            if fsutil.is_link_like(p):
                skipped += 1
                continue
            if e.is_dir(follow_symlinks=False):
                if recursive and not any(fsutil.same_path(p, x) for x in excl):
                    stack.append(p)
            elif e.is_file(follow_symlinks=False) and not e.name.startswith(TMP_PREFIX):
                out.append(p)
    out.sort(key=lambda p: str(p.relative_to(root)).casefold())
    return out, skipped


def inspect_file(path: Path, root: Path) -> InventoryItem | None:
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXT and ext not in OTHER_IMAGE_EXT:
        return None
    rel = str(path.relative_to(root))
    try:
        size = path.stat().st_size
    except OSError as e:
        return InventoryItem(rel, path, 0, Status.ERROR, tr("inventory.read_failed", reason=e.strerror))
    item = InventoryItem(rel, path, size, Status.OK)
    if ext in OTHER_IMAGE_EXT:
        item.status = Status.UNSUPPORTED
        item.message = tr("inventory.bad_ext", ext=ext)
    try:
        item.sha256 = fsutil.sha256_file(path)
    except OSError as e:
        item.status, item.message = Status.ERROR, tr("inventory.read_failed", reason=e.strerror)
        return item
    if item.status is not Status.OK:
        return item
    try:
        info = imageio.probe(path)
    except errors.WSError as e:
        item.status = _CODE_TO_STATUS.get(e.code, Status.ERROR)
        item.message = e.message
        return item
    except Exception as e:  # mai amagar un error inesperat
        item.status, item.message = Status.ERROR, tr("error.unexpected", error=repr(e))
        return item
    item.format, item.width, item.height = info.format, info.width, info.height
    item.orientation, item.mode, item.has_alpha, item.icc = info.orientation, info.mode, info.has_alpha, info.icc_description
    if ext not in _FORMAT_EXT.get(info.format or "", set()):
        item.warnings.append(tr("inventory.ext_mismatch", ext=ext, format=info.format))
    if info.orientation != 1:
        item.warnings.append(tr("inventory.orientation", n=info.orientation))
    return item


def scan(
    root: Path,
    recursive: bool = False,
    exclude: Iterable[Path] = (),
    progress: Callable[[int, int, str], None] | None = None,
    cancel: threading.Event | None = None,
) -> Inventory:
    root = Path(root)
    if not root.is_dir():
        raise errors.WSError(errors.READ_ERROR, tr("inventory.no_source"))
    files, skipped = iter_files(root, recursive, exclude)
    items: list[InventoryItem] = []
    ignored = 0
    for i, p in enumerate(files):
        if progress:
            progress(i, len(files), p.name)
        if cancel is not None and cancel.is_set():
            inv = Inventory(root, items, skipped, ignored, cancelled=True)
            _mark_duplicates(inv)
            return inv
        it = inspect_file(p, root)
        if it is None:
            ignored += 1
        else:
            items.append(it)
    if progress:
        progress(len(files), len(files), "")
    inv = Inventory(root, items, skipped, ignored)
    _mark_duplicates(inv)
    return inv


def _mark_duplicates(inv: Inventory) -> None:
    first: dict[str, str] = {}
    for it in inv.items:
        if not it.sha256:
            continue
        if it.sha256 in first:
            it.duplicate_of = first[it.sha256]
        else:
            first[it.sha256] = it.rel_path
