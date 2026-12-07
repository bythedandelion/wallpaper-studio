"""Idiomes de la interfície: anglès (base i per defecte), castellà i català.

Cada idioma és un diccionari clau -> text a `wallpaper_studio/locales/`. Els textos amb
variables fan servir `str.format` amb noms: `tr("queue.processing_n", i=1, n=5, name="a.png")`.
L'idioma es tria un sol cop en obrir l'aplicació (preferència `language` de la configuració);
canviar-lo s'aplica en tornar-la a obrir.

Per afegir un text: posa'l amb la mateixa clau als tres fitxers de `locales/` (un test ho comprova).
"""
from __future__ import annotations

from .locales import ca, en, es

# Nom de cada idioma en el mateix idioma, tal com es mostra al selector.
LANGUAGES: dict[str, str] = {"en": "English", "es": "Español", "ca": "Català"}
DEFAULT_LANGUAGE = "en"
CATALOGS: dict[str, dict[str, str]] = {"en": en.MESSAGES, "es": es.MESSAGES, "ca": ca.MESSAGES}

_current = DEFAULT_LANGUAGE


def set_language(code: str) -> None:
    global _current
    _current = code if code in CATALOGS else DEFAULT_LANGUAGE


def language() -> str:
    return _current


def tr_in(lang: str, key: str, /, **kwargs: object) -> str:
    """Text de `key` en l'idioma `lang`. Si hi falta, en anglès; si tampoc hi és, la clau mateixa."""
    text = CATALOGS.get(lang, {}).get(key) or CATALOGS[DEFAULT_LANGUAGE].get(key, key)
    return text.format(**kwargs) if kwargs else text


def tr(key: str, /, **kwargs: object) -> str:
    """Text de `key` en l'idioma actual de la interfície."""
    return tr_in(_current, key, **kwargs)
