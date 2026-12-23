"""The shared folder: inbox/public, inbox/interne, inbox/admin. The subfolder is the access level."""

import csv
import os
import re
from dataclasses import dataclass
from pathlib import Path

from ingest.contract import Classification, bare_file_name, slugify

LEVELS: tuple[Classification, ...] = ("public", "interne", "admin")
OVERRIDES_FILE = "metadonnees.csv"
LISTS_DIR = "listes"
_NAME_MAX = 200
_ISO_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")


@dataclass(frozen=True)
class InboxFile:
    file: str
    path: Path
    classification: Classification


def scan_inbox(inbox: Path) -> tuple[list[InboxFile], list[str], dict[str, str]]:
    """(files, blocking, ignored: path -> reason). A PDF outside the three level folders is ignored: the
    status line counts it as not integrated, so nobody believes it is searchable."""
    if not inbox.is_dir():
        raise ValueError(f"boîte de dépôt introuvable : {inbox}")
    files: list[InboxFile] = []
    ignored: dict[str, str] = {}
    # rglob skips unreadable folders silently: a level would vanish from the corpus unnoticed
    blocking = [f"{level}/ : dossier illisible" for level in LEVELS
                if (inbox / level).is_dir() and not os.access(inbox / level, os.R_OK | os.X_OK)]
    by_slug: dict[str, list[tuple[str, str]]] = {}
    for path in sorted(inbox.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        relative = path.relative_to(inbox).as_posix()
        if relative.startswith(f"{LISTS_DIR}/"):  # official lists: read by ingest.lists, not avis
            continue
        level = path.parent.name if path.parent.parent == inbox else None
        if level not in LEVELS:
            ignored[relative] = "ignoré : à déposer directement dans public/, interne/ ou admin/"
            continue
        try:
            name = bare_file_name(path.name)
        except ValueError:
            name = ""
        if not name or len(name) > _NAME_MAX:
            ignored[relative] = "ignoré : nom de fichier invalide ou trop long"
            continue
        by_slug.setdefault(slugify(name), []).append((name, level))
        files.append(InboxFile(file=name, path=path, classification=level))
    for slug, entries in sorted(by_slug.items()):  # the slug is the doc_id prefix: it must be unique
        names = sorted({name for name, _ in entries})
        if len(entries) < 2:
            continue
        if len(names) == 1:
            blocking.append(f"{names[0]} : présent dans plusieurs niveaux ({', '.join(sorted(l for _, l in entries))})")
        else:
            blocking.append(f"{', '.join(names)} : noms trop proches (même identifiant « {slug} »), renommer l'un d'eux")
    return files, blocking, ignored


def load_overrides(inbox: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    """metadonnees.csv (fichier,titre,reference,date; the older "saisine" column is still read): non-empty
    cells override what is read in the PDF."""
    path = inbox / OVERRIDES_FILE
    if not path.exists():
        return {}, []
    overrides: dict[str, dict[str, str]] = {}
    warnings: list[str] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for line_number, row in enumerate(csv.DictReader(handle), start=2):
            file = (row.get("fichier") or "").strip()
            if not file:
                warnings.append(f"{OVERRIDES_FILE} ligne {line_number} : colonne « fichier » vide")
                continue
            values = {key: (row.get(key) or "").strip() for key in ("titre", "reference", "date")}
            values["reference"] = values["reference"] or (row.get("saisine") or "").strip()
            if values["date"] and not _ISO_DATE.fullmatch(values["date"]):
                warnings.append(
                    f"{OVERRIDES_FILE} ligne {line_number} : date invalide « {values['date']} » (attendu AAAA-MM-JJ)"
                )
                values["date"] = ""
            values["titre"] = values["titre"][:_NAME_MAX]
            values["reference"] = values["reference"][:40]
            overrides[file] = {key: value for key, value in values.items() if value}
    return overrides, warnings
