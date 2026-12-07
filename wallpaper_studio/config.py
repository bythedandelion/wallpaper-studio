"""Configuració local en JSON. Només preferències: cap ruta, cap dada personal.

Ubicació: %LOCALAPPDATA%\\WallpaperStudio\\config.json
(es pot canviar amb la variable WALLPAPER_STUDIO_CONFIG_DIR, útil per a proves).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import engines, i18n, limits
from .imageio import COLOR_POLICIES
from .pipeline import Sharpen

CONFIG_VERSION = 1


@dataclass
class Settings:
    target_key: str = limits.DEFAULT_PRESET  # qhd | fhd | uhd | custom
    custom_width: int = 2560
    custom_height: int = 1440
    engine_id: str = engines.DEFAULT_ENGINE
    color_policy: str = "srgb"
    pad_color: str = "#000000"
    sharpen_enabled: bool = False
    sharpen_radius: float = 1.0
    sharpen_percent: int = 40
    sharpen_threshold: int = 3
    include_subfolders: bool = False
    language: str = i18n.DEFAULT_LANGUAGE  # en | es | ca

    def target(self) -> limits.Target:
        if self.target_key in limits.PRESETS:
            return limits.PRESETS[self.target_key]
        return limits.custom_target(self.custom_width, self.custom_height)

    def pad_rgb(self) -> tuple[int, int, int]:
        h = self.pad_color.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]

    def sharpen(self) -> Sharpen | None:
        if not self.sharpen_enabled:
            return None
        return Sharpen(self.sharpen_radius, self.sharpen_percent, self.sharpen_threshold).validated()

    def sanitized(self) -> "Settings":
        """Torna una còpia vàlida: valors fora de rang tornen al valor per defecte."""
        d = Settings()
        s = Settings(**asdict(self))
        if s.target_key not in (*limits.PRESETS, "custom"):
            s.target_key = d.target_key
        try:
            limits.custom_target(int(s.custom_width), int(s.custom_height))
        except Exception:
            s.custom_width, s.custom_height = d.custom_width, d.custom_height
        if s.engine_id not in {e.id for e in engines.all_engines(exportable_only=True)}:
            s.engine_id = d.engine_id
        if s.color_policy not in COLOR_POLICIES:
            s.color_policy = d.color_policy
        try:
            s.pad_rgb()
            assert len(s.pad_color.lstrip("#")) == 6
        except Exception:
            s.pad_color = d.pad_color
        try:
            Sharpen(float(s.sharpen_radius), int(s.sharpen_percent), int(s.sharpen_threshold)).validated()
        except Exception:
            s.sharpen_radius, s.sharpen_percent, s.sharpen_threshold = d.sharpen_radius, d.sharpen_percent, d.sharpen_threshold
        s.sharpen_enabled = bool(s.sharpen_enabled)
        s.include_subfolders = bool(s.include_subfolders)
        if s.language not in i18n.LANGUAGES:
            s.language = d.language
        return s


def config_dir() -> Path:
    env = os.environ.get("WALLPAPER_STUDIO_CONFIG_DIR")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "WallpaperStudio"


def config_path() -> Path:
    return config_dir() / "config.json"


def load() -> tuple[Settings, str | None]:
    """Retorna (configuració, avís). Un fitxer malmès no bloqueja l'aplicació."""
    p = config_path()
    if not p.exists():
        return Settings(), None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Settings)}
        s = Settings(**{k: v for k, v in raw.get("settings", {}).items() if k in known})
        return s.sanitized(), None
    except Exception as e:
        return Settings(), i18n.tr("config.unreadable", error=repr(e))


def save(s: Settings) -> Path:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": CONFIG_VERSION, "settings": asdict(s.sanitized())}, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return p
