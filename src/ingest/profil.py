"""Profile: what is specific to one kind of document (reference pattern, title rule, summary section).

PROFIL_PATH (a client's file) wins over PROFIL (a bundled name, default "generique"). A missing key
takes the generique value; an unknown key, a bad pattern or a bad value stops the run.
"""

import os
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

_BUNDLED = Path(__file__).parent / "profils"
_SITE_SECTIONS = {"interface", "ia"}  # read by the search site from the same file
_ENDS = ("majuscules", "intertitre")


@dataclass(frozen=True)
class Profil:
    reference_motif: re.Pattern[str] | None
    reference_format: str
    reference_introuvable: str
    titre_ancre: str
    titre_marqueur: str
    titre_prefixe: str
    resume_titres: tuple[str, ...]
    resume_prefere: tuple[str, ...]
    resume_fin: Literal["majuscules", "intertitre"]
    resume_introuvable: str


def _fold(word: str) -> str:
    """Headings are compared lowercased and without accents: the profile's words must be too."""
    return unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode().lower()


def _read(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"profil illisible {path}: {exc}") from exc


def load_profil(name: str | None = None, path: Path | None = None) -> Profil:
    base = _read(_BUNDLED / "generique.toml")
    if path is None:
        name = name or "generique"
        if not re.fullmatch(r"[a-z0-9_-]+", name) or not (_BUNDLED / f"{name}.toml").exists():
            raise ValueError(f"profil inconnu : {name!r}")
        path = _BUNDLED / f"{name}.toml"
    data = _read(path)
    for section, values in data.items():
        if section in _SITE_SECTIONS:
            continue
        if section not in base or not isinstance(values, dict):
            raise ValueError(f"profil {path}: section inconnue [{section}]")
        for key, value in values.items():
            if key not in base[section]:
                raise ValueError(f"profil {path}: clé inconnue {section}.{key}")
            if type(value) is not type(base[section][key]) or (isinstance(value, list) and not all(isinstance(v, str) for v in value)):
                raise ValueError(f"profil {path}: type invalide pour {section}.{key}")
            base[section][key] = value
    ref, titre, resume = base["reference"], base["titre"], base["resume"]
    if resume["fin"] not in _ENDS:
        raise ValueError(f"profil {path}: resume.fin doit valoir {' ou '.join(_ENDS)}")
    try:
        motif = re.compile(ref["motif"]) if ref["motif"] else None
    except re.error as exc:
        raise ValueError(f"profil {path}: reference.motif invalide ({exc})") from exc
    groups = [int(g) for g in re.findall(r"\{(\d+)\}", ref["format"])]
    if groups and (motif is None or max(groups) > motif.groups):
        raise ValueError(f"profil {path}: reference.format cite un groupe absent de reference.motif")
    return Profil(
        reference_motif=motif, reference_format=ref["format"], reference_introuvable=ref["introuvable"],
        titre_ancre=_fold(titre["ancre"]), titre_marqueur=_fold(titre["marqueur"]), titre_prefixe=titre["prefixe"],
        resume_titres=tuple(map(_fold, resume["titres"])), resume_prefere=tuple(map(_fold, resume["prefere"])),
        resume_fin=resume["fin"], resume_introuvable=resume["introuvable"],
    )


def resolve_profil() -> Profil:
    path = (os.getenv("PROFIL_PATH") or "").strip()
    return load_profil(path=Path(path)) if path else load_profil((os.getenv("PROFIL") or "").strip() or None)
