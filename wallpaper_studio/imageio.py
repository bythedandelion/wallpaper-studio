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
from .i18n import tr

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
        return tr("imageio.icc_unreadable")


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
        raise errors.WSError(errors.READ_ERROR, tr("imageio.read_failed"), str(e)) from e
    if size > limits.MAX_INPUT_BYTES:
        raise errors.WSError(errors.TOO_LARGE, tr("imageio.file_too_large"), f"{size} bytes")
    try:
        im = Image.open(path)
    except Image.DecompressionBombError as e:
        raise errors.WSError(errors.TOO_LARGE, tr("imageio.too_many_pixels"), str(e)) from e
    except Image.UnidentifiedImageError as e:
        raise errors.WSError(errors.UNSUPPORTED_FORMAT, tr("imageio.unrecognised")) from e
    except OSError as e:
        raise errors.WSError(errors.READ_ERROR, tr("imageio.open_failed"), str(e)) from e
    if im.format not in SUPPORTED_FORMATS:
        fmt = im.format
        im.close()
        raise errors.WSError(errors.UNSUPPORTED_FORMAT, tr("imageio.bad_format", fmt=fmt))
    if getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1:
        im.close()
        raise errors.WSError(errors.ANIMATED, tr("imageio.animated"))
    w, h = im.size
    if w * h > limits.MAX_INPUT_PIXELS:
        im.close()
        raise errors.WSError(errors.TOO_LARGE, tr("imageio.megapixels", mp=f"{w * h / 1e6:.0f}", max=f"{limits.MAX_INPUT_PIXELS / 1e6:.0f}"))
    return im


def _decode(im: Image.Image) -> None:
    try:
        im.load()
    except (OSError, SyntaxError, ValueError) as e:
        raise errors.WSError(errors.CORRUPT, tr("imageio.corrupt"), str(e)) from e


def probe(path: Path) -> ProbeInfo:
    """Inspecció completa per a l'inventari: inclou descodificació per detectar corrupció."""
    path = Path(path)
    im = _open_checked(path)
    try:
        if im.format == "PNG":  # verify() comprova els CRC dels blocs PNG
            try:
                im.verify()
            except Exception as e:
                raise errors.WSError(errors.CORRUPT, tr("imageio.png_corrupt"), str(e)) from e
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
        notes.append(tr("imageio.16bit"))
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
    raise errors.WSError(errors.UNSUPPORTED_FORMAT, tr("imageio.bad_mode", mode=m))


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
        raise errors.WSError(errors.READ_ERROR, tr("imageio.icc_convert_failed"), str(e)) from e
    return _join_alpha(converted, alpha)


def normalize_color(im: Image.Image, policy: str = "srgb") -> LoadedImage:
    """Converteix a un mode de treball (RGB/RGBA, o L/LA preservat) segons la política."""
    if policy not in COLOR_POLICIES:
        raise errors.WSError(errors.INVALID_OPTION, tr("imageio.bad_policy", policy=policy))
    notes: list[str] = []
    icc = im.info.get("icc_profile") or None
    desc = icc_description(icc)
    im = _normalize_mode(im, notes)

    if icc and desc == tr("imageio.icc_unreadable"):
        notes.append(tr("imageio.note.icc_unreadable"))
        icc, desc = None, None

    if im.mode == "CMYK":
        if icc:
            notes.append(tr("imageio.note.cmyk_icc", desc=desc))
            return LoadedImage(_icc_to_srgb(im, icc), SRGB_ICC_BYTES, notes)
        notes.append(tr("imageio.note.cmyk_no_icc"))
        return LoadedImage(im.convert("RGB"), None, notes)

    if not icc:
        notes.append(tr("imageio.note.no_icc"))
        if im.mode in ("L", "LA"):
            im = im.convert("RGBA" if im.mode == "LA" else "RGB")
        return LoadedImage(im, None, notes)

    if policy == "preserve":
        notes.append(tr("imageio.note.preserved", desc=desc))
        return LoadedImage(im, icc, notes)

    if _is_srgb(desc) and im.mode not in ("L", "LA"):
        return LoadedImage(im, SRGB_ICC_BYTES, notes)
    notes.append(tr("imageio.note.converted", desc=desc))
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
