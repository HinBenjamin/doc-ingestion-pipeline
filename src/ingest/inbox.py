"""The shared folder: inbox/public, inbox/interne, inbox/admin. The subfolder is the access level."""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from ingest.contract import Classification, bare_file_name

LEVELS: tuple[Classification, ...] = ("public", "interne", "admin")
OVERRIDES_FILE = "metadonnees.csv"
_NAME_MAX = 200
_ISO_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")


@dataclass(frozen=True)
class InboxFile:
    file: str
    path: Path
    classification: Classification


def scan_inbox(inbox: Path) -> tuple[list[InboxFile], list[str], list[str]]:
    """(files, warnings, blocking). A PDF outside the three level folders is ignored and reported."""
    if not inbox.is_dir():
        raise ValueError(f"boîte de dépôt introuvable : {inbox}")
    files: list[InboxFile] = []
    warnings: list[str] = []
    levels_by_name: dict[str, list[str]] = {}
    for path in sorted(inbox.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        relative = path.relative_to(inbox).as_posix()
        level = path.parent.name if path.parent.parent == inbox else None
        if level not in LEVELS:
            warnings.append(f"{relative} : ignoré (hors public/, interne/, admin/)")
            continue
        try:
            name = bare_file_name(path.name)
        except ValueError:
            name = ""
        if not name or len(name) > _NAME_MAX:
            warnings.append(f"{relative} : ignoré (nom de fichier invalide ou trop long)")
            continue
        levels_by_name.setdefault(name, []).append(level)
        files.append(InboxFile(file=name, path=path, classification=level))
    blocking = [
        f"{name} : présent dans plusieurs niveaux ({', '.join(sorted(levels))})"
        for name, levels in sorted(levels_by_name.items())
        if len(levels) > 1
    ]
    return files, warnings, blocking


def load_overrides(inbox: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    """metadonnees.csv (fichier,titre,saisine,date): non-empty cells override what is read in the PDF."""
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
            values = {key: (row.get(key) or "").strip() for key in ("titre", "saisine", "date")}
            if values["date"] and not _ISO_DATE.fullmatch(values["date"]):
                warnings.append(
                    f"{OVERRIDES_FILE} ligne {line_number} : date invalide « {values['date']} » (attendu AAAA-MM-JJ)"
                )
                values["date"] = ""
            values["titre"] = values["titre"][:_NAME_MAX]
            values["saisine"] = values["saisine"][:40]
            overrides[file] = {key: value for key, value in values.items() if value}
    return overrides, warnings
