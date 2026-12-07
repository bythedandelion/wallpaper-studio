"""Enviar fitxers a la Paperera de reciclatge de Windows (recuperables), mai esborrar-los directament.

Fa servir `SHFileOperationW` amb FOF_ALLOWUNDO. Windows només recicla en unitats locals fixes: a
unitats de xarxa o extraïbles esborraria definitivament, i per això aquí es refusa. Amb
FOF_WANTNUKEWARNING, si un fitxer no cap a la paperera Windows pregunta abans d'esborrar-lo
definitivament; si l'usuari diu que no, es reporta com a cancel·lat.
"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from . import errors
from .i18n import tr

FO_DELETE = 0x0003
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_WANTNUKEWARNING = 0x4000
DRIVE_FIXED = 3
MAX_PATH = 260


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def check_recyclable(path: Path) -> None:
    """Llança WSError si no es pot garantir que el fitxer anirà a la paperera."""
    if sys.platform != "win32":
        raise errors.WSError(errors.WRITE_ERROR, tr("recycle.windows_only"))
    p = Path(os.path.abspath(path))
    if len(str(p)) >= MAX_PATH:
        raise errors.WSError(errors.WRITE_ERROR, tr("recycle.path_too_long"), str(len(str(p))))
    drive = p.drive
    if not drive or drive.startswith("\\\\"):
        raise errors.WSError(errors.WRITE_ERROR,
                             tr("recycle.network"))
    kind = ctypes.windll.kernel32.GetDriveTypeW(drive + "\\")
    if kind != DRIVE_FIXED:
        raise errors.WSError(errors.WRITE_ERROR,
                             tr("recycle.not_fixed"), tr("recycle.drive_type", kind=kind))


def send_to_recycle_bin(path: Path) -> None:
    check_recyclable(path)
    p = os.path.abspath(path)
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = p + "\0"  # llista acabada en doble nul (ctypes n'afegeix un)
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_WANTNUKEWARNING
    shfo = ctypes.windll.shell32.SHFileOperationW
    shfo.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]
    shfo.restype = ctypes.c_int
    rc = shfo(ctypes.byref(op))
    if op.fAnyOperationsAborted:
        raise errors.WSError(errors.CANCELLED, tr("recycle.cancelled"))
    if rc != 0:
        raise errors.WSError(errors.WRITE_ERROR, tr("recycle.failed"), f"{rc:#x}")
    if Path(p).exists():
        raise errors.WSError(errors.WRITE_ERROR, tr("recycle.still_there"))
