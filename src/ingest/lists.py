"""Official lists deposited by hand: <inbox>/listes/<source>/<AAAA-MM-JJ>-<name>.<ext>, one version per file.

Also the matching key: the same nitrosamine is recognised across lists by its folded full name or its
CAS number, never by resemblance and never by an acronym (two lists may give one acronym to two molecules).
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ingest.contract import ValueSource
from ingest.inbox import LISTS_DIR

SOURCE_FOLDERS: dict[str, ValueSource] = {"sc": "SC", "fda": "FDA", "ema": "EMA"}
ALIASES_FILE = "nitrosamines.csv"
_DATED = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_ACRONYM = re.compile(r"\s*\(([A-Z0-9-]{2,12})\)\s*$")


@dataclass(frozen=True)
class ListFile:
    source: ValueSource
    version: str
    path: Path
    relative: str


@dataclass(frozen=True)
class ListRow:
    """One line of an official list, as its reader found it (texts verbatim)."""

    name: str
    acronym: str
    origin: str
    cas: str
    valeur: str
    unite: str
    precision: str
    extrait: str
    row_date: str = ""
    smiles: str = ""  # structure formula as the list writes it (EMA): links versions only when identical
    synonyms: tuple[str, ...] = ()  # full names published by the agency: they link like the name
    acronyms: tuple[str, ...] = ()  # for search only: an acronym never links two rows
    verdict: bool = False  # a word the agency writes instead of a number (EMA « NMI »): copied, not a doubt


class UnreadableList(Exception):
    """A list file its reader cannot read: the message is the reason shown, the file is set aside."""


@dataclass(frozen=True)
class NameRow:
    """Names that designate one molecule, with its CAS number if known ("" otherwise)."""

    names: tuple[str, ...]
    cas: str
    smiles: str = ""  # identical formula text links two versions of one list; never a key by itself


def scan_lists(inbox: Path) -> tuple[list[ListFile], dict[str, str]]:
    """(files by source then version, set aside: relative path -> reason)."""
    files: list[ListFile] = []
    ignored: dict[str, str] = {}
    seen: set[tuple[str, str]] = set()
    root = inbox / LISTS_DIR
    for path in sorted(p for p in root.glob("*/*") if p.is_file()) if root.is_dir() else []:
        if path.name.startswith((".", "~$")):  # .DS_Store, Excel lock files: not a deposit
            continue
        relative = path.relative_to(inbox).as_posix()
        folder = path.parent.name
        source = SOURCE_FOLDERS.get(folder)
        if source is None:
            ignored[relative] = f"mis de côté : source inconnue « {folder} »"
            continue
        match = _DATED.match(path.name)
        try:
            version = date.fromisoformat(match.group(1)).isoformat() if match else ""
        except ValueError:
            version = ""
        if not version:
            ignored[relative] = "mis de côté : le nom doit commencer par la date de la version (AAAA-MM-JJ)"
            continue
        if (source, version) in seen:
            ignored[relative] = f"mis de côté : une autre version de {folder} porte la même date"
            continue
        seen.add((source, version))
        files.append(ListFile(source=source, version=version, path=path, relative=relative))
    return sorted(files, key=lambda f: (f.source, f.version)), ignored


def split_acronym(name: str) -> tuple[str, str]:
    """("N-nitrosodimethylamine (NDMA)") -> ("N-nitrosodimethylamine", "NDMA")."""
    match = _ACRONYM.search(name)
    if not match:
        return name.strip(), ""
    return name[: match.start()].strip(), match.group(1)


_TWO_NAMES = re.compile(r"\s+(?:or|aka)\s+", re.I)


def alternative_names(name: str) -> list[tuple[str, str]]:
    """The (name, acronym) pairs a cell gives side by side: "A (NIPEA) or B" -> [("A", "NIPEA"), ("B", "")];
    [] for a single name. Read from the cell's own words (FDA writes "aka" and "or"), never guessed."""
    parts = _TWO_NAMES.split(name)
    return [split_acronym(part) for part in parts] if len(parts) > 1 else []


def fold_name(text: str) -> str:
    """Lower case, no accents, spaces or punctuation, no final acronym; separators between digits become
    "," so that 1,2- and 12- stay apart."""
    ascii_text = unicodedata.normalize("NFKD", split_acronym(text)[0]).encode("ascii", "ignore").decode().lower()
    ascii_text = re.sub(r"(?<=\d)[^a-z0-9](?=\d)", ",", ascii_text)
    return re.sub(r"[^a-z0-9,]", "", ascii_text)


def load_aliases(inbox: Path) -> tuple[list[NameRow], list[str]]:
    """nitrosamines.csv (nom,cas,autres_noms; autres_noms separated by ';'), kept by the regulatory team."""
    path = inbox / ALIASES_FILE
    if not path.exists():
        return [], []
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:  # Excel on Windows, saved without « CSV UTF-8 »
        text = raw.decode("cp1252")
    first = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=";" if first.count(";") > first.count(",") else ",")
    reader.fieldnames = [f.strip() for f in reader.fieldnames or []]
    if not {"nom", "cas", "autres_noms"} <= set(reader.fieldnames):
        raise UnreadableList("colonnes attendues : nom,cas,autres_noms")
    rows: list[NameRow] = []
    warnings: list[str] = []
    for line_number, row in enumerate(reader, start=2):
        name = (row.get("nom") or "").strip()
        if not name:
            warnings.append(f"{ALIASES_FILE} ligne {line_number} : colonne « nom » vide")
            continue
        others = [n.strip() for n in (row.get("autres_noms") or "").split(";") if n.strip()]
        rows.append(NameRow(names=(name, *others), cas=(row.get("cas") or "").strip()))
    return rows, warnings


class KeyResolver:
    """Groups names linked by a shared CAS number or by the alias file; a group with two CAS numbers is a
    conflict and is not merged through its names."""

    def __init__(self, rows: list[NameRow], apart: list[set[str]] = ()) -> None:
        """apart: the row names of each list version; two of them are two molecules, never one group."""
        self.warnings: list[str] = []
        self._alone: set[str] = set()  # names of a group that held two rows of one list: keyed by the name alone
        versions = [{f"nom:{fold_name(n)}" for n in names if fold_name(n)} for names in apart]
        parent: dict[str, str] = {}

        def find(node: str) -> str:
            parent.setdefault(node, node)
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        def union(a: str, b: str) -> None:
            parent[find(a)] = find(b)

        def nodes(row: NameRow) -> list[str]:
            names = [f"nom:{fold_name(n)}" for n in row.names if fold_name(n)]
            return names + ([f"cas:{row.cas}"] if row.cas else []) + ([f"smi:{row.smiles}"] if row.smiles else [])

        for row in rows:
            linked = nodes(row)
            for node in linked:
                find(node)
            for other in linked[1:]:
                union(linked[0], other)
        groups: dict[str, set[str]] = {}
        for node in list(parent):
            groups.setdefault(find(node), set()).add(node)
        self._key: dict[str, str] = {}
        self._disputed: dict[str, list[str]] = {}  # names seen with two CAS numbers: keyed by the name alone
        for members in groups.values():
            cas = sorted(m for m in members if m.startswith("cas:"))
            names = sorted(m for m in members if m.startswith("nom:"))
            if len(cas) > 1:  # conflict (often a CAS typo corrected between versions): each name stands alone
                for name in names:
                    self._key[name] = name
                    self._disputed[name] = [c[4:] for c in cas]
                    self.warnings.append(f"« {name[4:]} » : deux numéros CAS ({', '.join(c[4:] for c in cas)}), "
                                         "rapprochement par le nom seul")
                continue
            clash = next((sorted(set(names) & v) for v in versions if len(set(names) & v) > 1), None)
            if clash:  # a synonym, CAS or formula joined two rows a list keeps apart: each name stands alone
                for name in names:
                    self._key[name] = name
                    self._alone.add(name)
                self.warnings.append(f"« {clash[0][4:]} » et « {clash[1][4:]} » : deux lignes d'une même liste, "
                                     "pas réunies")
                continue
            key = cas[0] if cas else names[0]
            for member in members:
                self._key[member] = key

    def disputed_cas(self, name: str) -> list[str]:
        """The CAS numbers published for this name when there are several (shown as a doubt), else []."""
        return self._disputed.get(f"nom:{fold_name(name)}", [])

    def key(self, name: str, cas: str) -> str:
        node = f"nom:{fold_name(name)}"
        if cas and node not in self._disputed and node not in self._alone:
            return f"cas:{cas}"
        return self._key.get(node, node)
