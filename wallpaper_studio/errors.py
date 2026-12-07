"""Errors estructurats del nucli. Cada error té un codi estable i un missatge en l'idioma de la
interfície (vegeu i18n.py)."""
from __future__ import annotations


class WSError(Exception):
    """Error controlat de Wallpaper Studio.

    `code` és estable (per a tests i informes);
    `message` és el text per a l'usuari; `detail` és informació tècnica opcional.
    """

    def __init__(self, code: str, message: str, detail: str = "") -> None:
        super().__init__(f"{code}: {message}" + (f" ({detail})" if detail else ""))
        self.code = code
        self.message = message
        self.detail = detail


# Codis
UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
CORRUPT = "CORRUPT"
ANIMATED = "ANIMATED"
TOO_LARGE = "TOO_LARGE"
READ_ERROR = "READ_ERROR"
PATH_OUTSIDE_ROOT = "PATH_OUTSIDE_ROOT"
SOURCE_CHANGED = "SOURCE_CHANGED"
OUTPUT_EQUALS_SOURCE = "OUTPUT_EQUALS_SOURCE"
OUTPUT_INVALID = "OUTPUT_INVALID"
NO_SPACE = "NO_SPACE"
WRITE_ERROR = "WRITE_ERROR"
VALIDATION_FAILED = "VALIDATION_FAILED"
NEEDS_COMPOSITION = "NEEDS_COMPOSITION"
INVALID_TARGET = "INVALID_TARGET"
INVALID_OPTION = "INVALID_OPTION"
CANCELLED = "CANCELLED"
ENGINE_UNAVAILABLE = "ENGINE_UNAVAILABLE"
ENGINE_FAILED = "ENGINE_FAILED"
