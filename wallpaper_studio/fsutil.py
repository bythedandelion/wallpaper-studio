"""Utilitats de sistema de fitxers: hash, enllaços, rutes dins de l'arrel autoritzada."""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

from . import errors

_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def is_link_like(path: Path) -> bool:
    """Cert per a enllaços simbòlics, junctions i qualsevol altre punt de reanàlisi de Windows."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(os.path, "isjunction", None) and os.path.isjunction(path):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE)


def resolve(path: Path) -> Path:
    return Path(os.path.realpath(path))


def same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(resolve(a))) == os.path.normcase(str(resolve(b)))


def is_within(child: Path, root: Path) -> bool:
    c = os.path.normcase(str(resolve(child)))
    r = os.path.normcase(str(resolve(root)))
    try:
        return os.path.commonpath([c, r]) == r
    except ValueError:  # unitats diferents
        return False


def ensure_inside(path: Path, root: Path) -> None:
    if is_link_like(path) or not is_within(path, root):
        raise errors.WSError(errors.PATH_OUTSIDE_ROOT, "El fitxer és fora de la carpeta autoritzada o és un enllaç.")
