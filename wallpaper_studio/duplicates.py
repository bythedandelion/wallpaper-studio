"""Cerca de fotos duplicades, també quan tenen mides o compressions diferents.

- Còpies exactes: mateix SHA-256.
- Còpies visuals: hash perceptual (pHash: DCT 32×32 de la luminància, 64 bits dels coeficients
  baixos comparats amb la mediana). És insensible a la mida i a la recompressió, i sensible a
  retalls, girs i edicions. La distància és el nombre de bits diferents (0–64).

Cada grup es construeix al voltant de la millor còpia (més píxels, després més bytes): la
«suggerida per conservar». Només es marquen per eliminar, per defecte, les còpies exactes o
pràcticament idèntiques (distància ≤ STRICT). Les semblants (≤ LOOSE: ràfegues, edicions lleus)
es mostren però no es marquen mai automàticament. El pHash no veu els canvis globals de
brillantor, contrast o color; per això la marca automàtica també exigeix que la miniatura 16×16 en
color gairebé coincideixi (THUMB_TOL): una foto editada mai no es marca sola.

L'eliminació va sempre a la Paperera de reciclatge (vegeu `recycle.py`) i es torna a validar:
dins de la carpeta triada, sense enllaços, fitxer sense canvis des de l'anàlisi i, com a mínim,
una imatge conservada per grup.
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageOps

from . import errors, fsutil
from .imageio import _decode, _open_checked
from .inventory import SUPPORTED_EXT, iter_files

STRICT = 4  # ≤: pràcticament idèntiques (mida o compressió diferent). Calibrat a docs/decisions.md §11
THUMB_TOL = 1.0  # i, a més, miniatura 16×16 en color gairebé igual (nivells 0–255): exclou edicions
LOOSE = 12  # ≤: semblants, per revisar a mà
ASPECT_TOL = 0.03  # diferència relativa màxima de proporció dins d'un grup

_N = 32
_k = np.arange(_N)[:, None]
_DCT = np.sqrt(2 / _N) * np.cos(np.pi * (2 * np.arange(_N)[None, :] + 1) * _k / (2 * _N))
_DCT[0] /= np.sqrt(2)


def phash(img: Image.Image) -> int:
    """pHash de 64 bits. La imatge ja ha de tenir l'orientació EXIF aplicada."""
    if img.mode in ("RGBA", "LA", "PA", "P"):
        rgba = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", rgba.size, (128, 128, 128, 255)), rgba)
    g = np.asarray(img.convert("L").resize((_N, _N), Image.Resampling.LANCZOS), dtype=np.float64)
    low = (_DCT @ g @ _DCT.T)[:8, :8].flatten()
    bits = low > np.median(low[1:])  # la mediana sense el terme DC
    return int("".join("1" if b else "0" for b in bits), 2)


def thumbnail(img: Image.Image) -> np.ndarray:
    if img.mode in ("RGBA", "LA", "PA", "P"):
        rgba = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", rgba.size, (128, 128, 128, 255)), rgba)
    return np.asarray(img.convert("RGB").resize((16, 16), Image.Resampling.BOX), dtype=np.float32)


def thumb_diff(a: "PhotoInfo", b: "PhotoInfo") -> float:
    if a.thumb is None or b.thumb is None:
        return float("inf")
    return float(np.abs(a.thumb - b.thumb).mean())


@dataclass
class PhotoInfo:
    path: Path
    rel_path: str
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    mtime: float = 0.0
    sha256: str = ""
    phash: int = 0
    thumb: np.ndarray | None = field(default=None, repr=False)  # 16×16 RGB, float32
    error: str = ""

    @property
    def pixels(self) -> int:
        return self.width * self.height


@dataclass
class Member:
    photo: PhotoInfo
    distance: int  # pHash respecte de la millor còpia del grup (0 per a ella mateixa)
    thumb_diff: float  # diferència mitjana de la miniatura respecte de la millor còpia
    exact: bool  # mateix SHA-256 que la foto de la qual és còpia (`same_as`)
    suggested_delete: bool
    same_as: str = ""  # rel_path de la foto conservada que duplica (buit si no en duplica cap)


@dataclass
class DupGroup:
    members: list[Member]  # el primer és el suggerit per conservar

    @property
    def keeper(self) -> PhotoInfo:
        return self.members[0].photo

    @property
    def kind(self) -> str:
        others = self.members[1:]
        if all(m.exact for m in others):
            return "còpies exactes"
        if all(m.suggested_delete for m in others):
            return "mateixa foto (mida o compressió diferent)"
        return "fotos semblants: revisa-les"


@dataclass
class DupResult:
    root: Path
    groups: list[DupGroup]
    analysed: int
    failed: list[PhotoInfo]
    unsupported: int
    skipped_links: int


def _analyse(path: Path, root: Path) -> PhotoInfo:
    info = PhotoInfo(path, str(path.relative_to(root)))
    try:
        st = path.stat()
        info.size_bytes, info.mtime = st.st_size, st.st_mtime
        info.sha256 = fsutil.sha256_file(path)
        im = _open_checked(path)
        try:
            w, h = im.size  # mida real (abans del draft)
            if im.format == "JPEG":
                im.draft("RGB", (256, 256))  # descodifica a escala reduïda: molt més ràpid
            _decode(im)
            orientation = int(im.getexif().get(0x0112, 1) or 1)
            info.width, info.height = (h, w) if orientation in (5, 6, 7, 8) else (w, h)
            upright = ImageOps.exif_transpose(im)
            info.phash = phash(upright)
            info.thumb = thumbnail(upright)
        finally:
            im.close()
    except errors.WSError as e:
        info.error = e.message
    except Exception as e:  # visible, no amagat
        info.error = f"Error inesperat: {e!r}"
    return info


def _aspect(p: PhotoInfo) -> float:
    return p.width / p.height if p.height else 0.0


def group_photos(photos: list[PhotoInfo], strict: int = STRICT, loose: int = LOOSE,
                 thumb_tol: float = THUMB_TOL) -> list[DupGroup]:
    """Agrupació en estrella al voltant de la millor còpia. No encadena (A~B~C no uneix A i C
    si C és lluny d'A), per evitar grups grans de fotos només semblants."""
    # Millor còpia: més píxels; a igualtat, la més antiga (sol ser l'original, no l'edició o la
    # recompressió), i després la de més bytes.
    ok = sorted((p for p in photos if not p.error),
                key=lambda p: (-p.pixels, p.mtime, -p.size_bytes, p.rel_path.casefold()))
    if not ok:
        return []
    hashes = np.array([p.phash for p in ok], dtype=np.uint64)
    aspects = np.array([_aspect(p) for p in ok])
    assigned = np.zeros(len(ok), dtype=bool)
    groups: list[DupGroup] = []
    for i, keeper in enumerate(ok):
        if assigned[i]:
            continue
        dist = np.bitwise_count(hashes ^ hashes[i]).astype(int)
        same_aspect = np.abs(aspects - aspects[i]) <= ASPECT_TOL * aspects[i]
        exact = np.array([p.sha256 == keeper.sha256 for p in ok])
        cand = ~assigned & (exact | ((dist <= loose) & same_aspect))
        cand[i] = False
        idx = np.flatnonzero(cand)
        if idx.size == 0:
            continue
        assigned[i] = True
        assigned[idx] = True
        # Marca suggerida: cada foto, en ordre de qualitat, es compara amb les de més qualitat del
        # grup que es conserven. Si en duplica alguna (exacta, o pHash ≤ strict i miniatura ≤ tol),
        # se suggereix eliminar-la i es recorda de quina és còpia. Així una còpia petita de
        # l'original es marca encara que la «millor» del grup sigui una versió editada.
        members = [Member(keeper, 0, 0.0, True, False)]
        kept = [keeper]
        for j in sorted(idx, key=lambda j: (-ok[j].pixels, ok[j].mtime, -ok[j].size_bytes, ok[j].rel_path.casefold())):
            p = ok[j]
            same_as = ""
            for k in kept:
                if k.sha256 == p.sha256 or (
                        int(np.bitwise_count(np.uint64(k.phash) ^ np.uint64(p.phash))) <= strict
                        and thumb_diff(k, p) <= thumb_tol):
                    same_as = k.rel_path
                    break
            if not same_as:
                kept.append(p)
            ref = next((k for k in kept if k.rel_path == same_as), keeper)
            members.append(Member(p, int(dist[j]), thumb_diff(keeper, p), p.sha256 == ref.sha256 and bool(same_as),
                                  bool(same_as), same_as))
        groups.append(DupGroup(members))
    groups.sort(key=lambda g: g.keeper.rel_path.casefold())
    return groups


ProgressCb = Callable[[int, int, str, object], None]


def scan_duplicates(root: Path, recursive: bool = True, cancel: threading.Event | None = None,
                    progress: ProgressCb | None = None, workers: int | None = None) -> DupResult:
    root = Path(root)
    if not root.is_dir():
        raise errors.WSError(errors.READ_ERROR, "La carpeta no existeix o no és accessible.")
    files, skipped = iter_files(root, recursive)
    images = [p for p in files if p.suffix.lower() in SUPPORTED_EXT]
    unsupported = len(files) - len(images)
    photos: list[PhotoInfo] = []
    total = len(images)
    workers = workers or min(8, os.cpu_count() or 2)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_analyse, p, root): p for p in images}
        try:
            for n, fut in enumerate(as_completed(futs), 1):
                if cancel is not None and cancel.is_set():
                    raise errors.WSError(errors.CANCELLED, "Cerca cancel·lada.")
                info = fut.result()
                photos.append(info)
                if progress:
                    progress(n, total, info.rel_path, None)
        finally:
            for f in futs:
                f.cancel()
    groups = group_photos(photos)
    return DupResult(root, groups, total, sorted((p for p in photos if p.error), key=lambda p: p.rel_path.casefold()),
                     unsupported, skipped)


# ---------------------------------------------------------------- eliminació


@dataclass
class DeleteOutcome:
    rel_path: str
    ok: bool
    message: str = ""


@dataclass
class DeleteReport:
    outcomes: list[DeleteOutcome] = field(default_factory=list)

    @property
    def deleted(self) -> list[str]:
        return [o.rel_path for o in self.outcomes if o.ok]

    @property
    def failed(self) -> list[DeleteOutcome]:
        return [o for o in self.outcomes if not o.ok]


def delete_marked(result: DupResult, marked: set[str], trash: Callable[[Path], None] | None = None,
                  cancel: threading.Event | None = None) -> DeleteReport:
    """Envia a la paperera les fotos marcades. Torna a validar-ho tot just abans de cada fitxer.
    `trash` es pot injectar a les proves; per defecte és la Paperera de reciclatge de Windows."""
    if trash is None:
        from .recycle import send_to_recycle_bin as trash  # noqa: PLC0415
    rep = DeleteReport()
    for g in result.groups:
        kept =[m.photo for m in g.members if m.photo.rel_path not in marked]
        to_delete = [m.photo for m in g.members if m.photo.rel_path in marked]
        if not to_delete:
            continue
        if not kept:
            rep.outcomes += [DeleteOutcome(p.rel_path, False, "No s'elimina: el grup s'hauria quedat sense cap còpia.")
                             for p in to_delete]
            continue
        if not any(p.path.exists() and fsutil.sha256_file(p.path) == p.sha256 for p in kept):
            rep.outcomes += [DeleteOutcome(p.rel_path, False,
                                           "No s'elimina: la còpia que es conserva ja no hi és o ha canviat.")
                             for p in to_delete]
            continue
        for p in to_delete:
            if cancel is not None and cancel.is_set():
                rep.outcomes.append(DeleteOutcome(p.rel_path, False, "Cancel·lat: no s'ha tocat."))
                continue
            try:
                fsutil.ensure_inside(p.path, result.root)
                if not p.path.is_file():
                    raise errors.WSError(errors.READ_ERROR, "El fitxer ja no hi és.")
                if fsutil.sha256_file(p.path) != p.sha256:
                    raise errors.WSError(errors.SOURCE_CHANGED, "El fitxer ha canviat des de l'anàlisi; torna a cercar.")
                trash(p.path)
                rep.outcomes.append(DeleteOutcome(p.rel_path, True))
            except errors.WSError as e:
                rep.outcomes.append(DeleteOutcome(p.rel_path, False, e.message + (f" ({e.detail})" if e.detail else "")))
            except Exception as e:
                rep.outcomes.append(DeleteOutcome(p.rel_path, False, f"Error inesperat: {e!r}"))
    return rep
