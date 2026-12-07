"""Lectura segura i normalització de color.

Política de color (vegeu docs/decisions.md):
- `srgb` (per defecte): si la imatge porta un perfil ICC que no és sRGB, es converteixen
  els píxels a sRGB amb LittleCMS (intenció colorimètrica relativa + compensació del punt
  negre) i la sortida s'etiqueta amb sRGB. Si ja és sRGB, no es toquen els píxels.
- `preserve`: no es converteixen els píxels i s'incrusta el mateix perfil original.
- Sense perfil: es tracta com a sRGB per a la visualització, però la sortida NO s'etiqueta,
  per no afirmar un espai de color que no consta a l'original.
Els metadades EXIF/XMP no es copien (poden contenir GPS o dades personals); l'orientació
EXIF s'aplica als píxels abans de processar.
"""
from __future__ import annotations

import io
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

from . import errors, limits

SUPPORTED_FORMATS = {"PNG", "JPEG", "WEBP"}
COLOR_POLICIES = ("srgb", "preserve")

# Fem el control de mida nosaltres abans de descodificar; el límit de Pillow queda alineat
# i el seu avís redundant se silencia (l'error per sobre del doble continua actiu).
Image.MAX_IMAGE_PIXELS = limits.MAX_INPUT_PIXELS
warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning)

_SRGB_PROFILE = ImageCms.createProfile("sRGB")
SRGB_ICC_BYTES: bytes = ImageCms.ImageCmsProfile(_SRGB_PROFILE).tobytes()


@dataclass
class ProbeInfo:
    format: str | None
    width: int  # dimensions ja orientades segons EXIF
    height: int
    raw_size: tuple[int, int]
    mode: str
    orientation: int
    has_alpha: bool
    icc_description: str | None


@dataclass
class LoadedImage:
    image: Image.Image  # RGB, RGBA, L o LA (L/LA només amb política preserve i perfil de grisos)
    icc_out: bytes | None  # perfil a incrustar a la sortida (None = sense etiquetar)
    notes: list[str] = field(default_factory=list)

    @property
    def size(self) -> tuple[int, int]:
        return self.image.size


def icc_description(icc: bytes | None) -> str | None:
    if not icc:
        return None
    try:
        return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).strip()
    except Exception:  # perfil malmès: no és fatal, però s'informa
        return "(perfil ICC il·legible)"


def _is_srgb(desc: str | None) -> bool:
    return bool(desc) and "srgb" in desc.lower()


def _has_alpha(im: Image.Image) -> bool:
    return im.mode in ("RGBA", "LA", "PA", "La", "RGBa") or (
        im.mode in ("P", "L", "RGB") and "transparency" in im.info
    )


def _open_checked(path: Path) -> Image.Image:
    """Obre la imatge comprovant format, animació i límit de píxels (sense descodificar)."""
    try:
        size = path.stat().st_size
    except OSError as e:
        raise errors.WSError(errors.READ_ERROR, "No s'ha pogut llegir el fitxer.", str(e)) from e
    if size > limits.MAX_INPUT_BYTES:
        raise errors.WSError(errors.TOO_LARGE, "El fitxer supera la mida màxima admesa.", f"{size} bytes")
    try:
        im = Image.open(path)
    except Image.DecompressionBombError as e:
        raise errors.WSError(errors.TOO_LARGE, "La imatge té massa píxels.", str(e)) from e
    except Image.UnidentifiedImageError as e:
        raise errors.WSError(errors.UNSUPPORTED_FORMAT, "Format no reconegut o fitxer malmès.") from e
    except OSError as e:
        raise errors.WSError(errors.READ_ERROR, "No s'ha pogut obrir el fitxer.", str(e)) from e
    if im.format not in SUPPORTED_FORMATS:
        fmt = im.format
        im.close()
        raise errors.WSError(errors.UNSUPPORTED_FORMAT, f"Format {fmt} no compatible (PNG, JPEG o WebP).")
    if getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1:
        im.close()
        raise errors.WSError(errors.ANIMATED, "Imatge animada: només s'admeten imatges estàtiques.")
    w, h = im.size
    if w * h > limits.MAX_INPUT_PIXELS:
        im.close()
        raise errors.WSError(errors.TOO_LARGE, f"La imatge té {w * h / 1e6:.0f} MP (màxim {limits.MAX_INPUT_PIXELS / 1e6:.0f} MP).")
    return im


def _decode(im: Image.Image) -> None:
    try:
        im.load()
    except (OSError, SyntaxError, ValueError) as e:
        raise errors.WSError(errors.CORRUPT, "El fitxer està malmès o truncat.", str(e)) from e


def probe(path: Path) -> ProbeInfo:
    """Inspecció completa per a l'inventari: inclou descodificació per detectar corrupció."""
    path = Path(path)
    im = _open_checked(path)
    try:
        if im.format == "PNG":  # verify() comprova els CRC dels blocs PNG
            try:
                im.verify()
            except Exception as e:
                raise errors.WSError(errors.CORRUPT, "El fitxer PNG està malmès.", str(e)) from e
            im.close()
            im = _open_checked(path)
        _decode(im)
        orientation = int(im.getexif().get(0x0112, 1) or 1)
        w, h = im.size
        if orientation in (5, 6, 7, 8):
            w, h = h, w
        return ProbeInfo(
            format=im.format,
            width=w,
            height=h,
            raw_size=im.size,
            mode=im.mode,
            orientation=orientation,
            has_alpha=_has_alpha(im),
            icc_description=icc_description(im.info.get("icc_profile")),
        )
    finally:
        im.close()


def _to_8bit_gray(im: Image.Image) -> Image.Image:
    """I;16/I -> L escalant (Pillow retalla en lloc d'escalar si es fa convert('L'))."""
    arr = np.asarray(im).astype(np.int64)
    maxv = 65535 if im.mode.startswith("I;16") or arr.max(initial=0) > 255 else 255
    arr = np.clip(np.rint(arr * (255.0 / maxv)), 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def _normalize_mode(im: Image.Image, notes: list[str]) -> Image.Image:
    m = im.mode
    if m.startswith("I;16") or m == "I":
        notes.append("Imatge de 16 bits per canal: la sortida és de 8 bits per canal.")
        return _to_8bit_gray(im)
    if m == "P":
        return im.convert("RGBA" if "transparency" in im.info else "RGB")
    if m in ("PA", "La"):
        return im.convert("RGBA")
    if m == "RGBa":
        return im.convert("RGBA")
    if m == "1":
        return im.convert("L")
    if m in ("L", "LA", "RGB", "RGBA", "CMYK"):
        if m in ("L", "RGB") and "transparency" in im.info:
            return im.convert("LA" if m == "L" else "RGBA")
        return im
    if m in ("YCbCr", "LAB", "HSV"):
        return im.convert("RGB")
    raise errors.WSError(errors.UNSUPPORTED_FORMAT, f"Mode de color {m} no compatible.")


def _split_alpha(im: Image.Image) -> tuple[Image.Image, Image.Image | None]:
    if im.mode in ("RGBA", "LA"):
        return im.convert("RGB" if im.mode == "RGBA" else "L"), im.getchannel("A")
    return im, None


def _join_alpha(color: Image.Image, alpha: Image.Image | None) -> Image.Image:
    if alpha is None:
        return color
    if color.mode == "L":
        color = color.convert("RGB")
    out = color.convert("RGBA")
    out.putalpha(alpha)
    return out


def _icc_to_srgb(im: Image.Image, icc: bytes) -> Image.Image:
    color, alpha = _split_alpha(im)
    src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    try:
        converted = ImageCms.profileToProfile(
            color,
            src,
            _SRGB_PROFILE,
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            outputMode="RGB",
            flags=ImageCms.Flags.BLACKPOINTCOMPENSATION,
        )
    except ImageCms.PyCMSError as e:
        raise errors.WSError(errors.READ_ERROR, "No s'ha pogut convertir el perfil de color a sRGB.", str(e)) from e
    return _join_alpha(converted, alpha)


def normalize_color(im: Image.Image, policy: str = "srgb") -> LoadedImage:
    """Converteix a un mode de treball (RGB/RGBA, o L/LA preservat) segons la política."""
    if policy not in COLOR_POLICIES:
        raise errors.WSError(errors.INVALID_OPTION, f"Política de color desconeguda: {policy}")
    notes: list[str] = []
    icc = im.info.get("icc_profile") or None
    desc = icc_description(icc)
    im = _normalize_mode(im, notes)

    if icc and desc == "(perfil ICC il·legible)":
        notes.append("Perfil ICC il·legible: s'ignora i la sortida no s'etiqueta.")
        icc, desc = None, None

    if im.mode == "CMYK":
        if icc:
            notes.append(f"CMYK convertit a sRGB amb el perfil incrustat ({desc}).")
            return LoadedImage(_icc_to_srgb(im, icc), SRGB_ICC_BYTES, notes)
        notes.append("CMYK sense perfil: conversió aproximada a RGB; la sortida no s'etiqueta.")
        return LoadedImage(im.convert("RGB"), None, notes)

    if not icc:
        notes.append("Sense perfil ICC: es tracta com a sRGB i la sortida no s'etiqueta.")
        if im.mode in ("L", "LA"):
            im = im.convert("RGBA" if im.mode == "LA" else "RGB")
        return LoadedImage(im, None, notes)

    if policy == "preserve":
        notes.append(f"Perfil conservat sense convertir píxels: {desc}.")
        return LoadedImage(im, icc, notes)

    if _is_srgb(desc) and im.mode not in ("L", "LA"):
        return LoadedImage(im, SRGB_ICC_BYTES, notes)
    notes.append(f"Convertit de «{desc}» a sRGB.")
    return LoadedImage(_icc_to_srgb(im, icc), SRGB_ICC_BYTES, notes)


def load_preview(path: Path, max_side: int = 1024) -> Image.Image:
    """Previsualització reduïda (sRGB) per a la biblioteca. Només per mostrar, mai per exportar."""
    im = _open_checked(Path(path))
    try:
        if im.format == "JPEG":
            im.draft("RGB", (max_side, max_side))  # descodificació reduïda: menys memòria
        _decode(im)
        oriented = ImageOps.exif_transpose(im)
        if im.info.get("icc_profile"):
            oriented.info["icc_profile"] = im.info["icc_profile"]
        loaded = normalize_color(oriented, "srgb")
        out = loaded.image
        out.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        return out
    finally:
        im.close()


def load_for_processing(path: Path, policy: str = "srgb") -> LoadedImage:
    """Obre, descodifica, aplica l'orientació EXIF i normalitza el color. No toca el fitxer."""
    im = _open_checked(Path(path))
    try:
        _decode(im)
        icc = im.info.get("icc_profile")
        oriented = ImageOps.exif_transpose(im)  # retorna una còpia; l'original no es modifica
        if icc and "icc_profile" not in oriented.info:
            oriented.info["icc_profile"] = icc
        return normalize_color(oriented, policy)
    finally:
        im.close()
