"""Exportació segura: fitxer temporal -> validació reobrint -> publicació sense sobreescriure."""
from __future__ import annotations

import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from . import errors, fsutil
from .pipeline import RenderResult

TMP_PREFIX = ".ws-tmp-"
_FREE_MARGIN = 64 * 1024 * 1024
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class ExportInfo:
    path: Path
    size: tuple[int, int]
    mode: str
    bytes: int
    sha256: str


def check_output_dir(out_dir: Path, source_root: Path | None) -> list[str]:
    """Valida la destinació. Error si coincideix amb l'origen; avís si n'és a dins."""
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        raise errors.WSError(errors.OUTPUT_INVALID, "La carpeta de sortida no existeix.")
    if fsutil.is_link_like(out_dir):
        raise errors.WSError(errors.OUTPUT_INVALID, "La carpeta de sortida no pot ser un enllaç o junction.")
    warns: list[str] = []
    if source_root is not None:
        if fsutil.same_path(out_dir, source_root):
            raise errors.WSError(
                errors.OUTPUT_EQUALS_SOURCE, "La carpeta de sortida coincideix amb la d'origen. Tria'n una altra."
            )
        if fsutil.is_within(out_dir, source_root):
            warns.append("La sortida és dins de la carpeta d'origen; s'exclourà dels inventaris.")
        if fsutil.is_within(source_root, out_dir):
            warns.append("La carpeta d'origen és dins de la de sortida.")
    return warns


def safe_stem(name: str, max_len: int = 120) -> str:
    stem = _INVALID_CHARS.sub("_", name).strip(" .") or "imatge"
    return stem[:max_len]


def output_name(src_stem: str, size: tuple[int, int], engine_id: str) -> str:
    return f"{safe_stem(src_stem)}_{size[0]}x{size[1]}_{engine_id}"


def _check_space(out_dir: Path, img: Image.Image) -> None:
    estimate = img.width * img.height * len(img.getbands()) + _FREE_MARGIN
    try:
        free = shutil.disk_usage(out_dir).free
    except OSError as e:
        raise errors.WSError(errors.WRITE_ERROR, "No s'ha pogut consultar l'espai lliure.", str(e)) from e
    if free < estimate:
        raise errors.WSError(errors.NO_SPACE, "No hi ha prou espai lliure a la destinació.", f"lliure={free}")


def validate_png(path: Path, size: tuple[int, int], mode: str, icc: bytes | None) -> None:
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            problems = []
            if im.format != "PNG":
                problems.append(f"format {im.format}")
            if im.size != size:
                problems.append(f"mida {im.size} != {size}")
            if im.mode != mode:
                problems.append(f"mode {im.mode} != {mode}")
            if (im.info.get("icc_profile") or None) != icc:
                problems.append("perfil ICC diferent de l'esperat")
    except Exception as e:
        raise errors.WSError(errors.VALIDATION_FAILED, "La sortida no s'ha pogut reobrir correctament.", repr(e)) from e
    if problems:
        raise errors.WSError(errors.VALIDATION_FAILED, "La sortida no supera la validació.", "; ".join(problems))


def _publish(tmp: Path, out_dir: Path, base: str) -> Path:
    """Mou el temporal al nom final sense sobreescriure mai (sufix _2, _3...)."""
    for n in range(1, 10_000):
        cand = out_dir / (f"{base}.png" if n == 1 else f"{base}_{n}.png")
        try:
            if os.name == "nt":
                os.rename(tmp, cand)  # a Windows falla si el destí existeix
            else:
                os.link(tmp, cand)  # falla si existeix; després s'esborra el temporal
                os.unlink(tmp)
            return cand
        except FileExistsError:
            continue
    raise errors.WSError(errors.WRITE_ERROR, "No s'ha trobat cap nom lliure per a la sortida.")


def export_png(result: RenderResult, out_dir: Path, base_name: str) -> ExportInfo:
    out_dir = Path(out_dir)
    img = result.image
    _check_space(out_dir, img)
    tmp = out_dir / f"{TMP_PREFIX}{uuid.uuid4().hex}.png"
    try:
        try:
            kwargs = {"compress_level": 6}
            if result.icc:
                kwargs["icc_profile"] = result.icc
            img.save(tmp, "PNG", **kwargs)
        except PermissionError as e:
            raise errors.WSError(errors.WRITE_ERROR, "No hi ha permís d'escriptura a la carpeta de sortida.", str(e)) from e
        except OSError as e:
            code = errors.NO_SPACE if getattr(e, "errno", None) == 28 else errors.WRITE_ERROR
            raise errors.WSError(code, "No s'ha pogut escriure la sortida.", str(e)) from e
        validate_png(tmp, img.size, img.mode, result.icc)
        final = _publish(tmp, out_dir, base_name)
        return ExportInfo(final, img.size, img.mode, final.stat().st_size, fsutil.sha256_file(final))
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
