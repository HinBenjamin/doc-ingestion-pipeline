"""The value registry: every version of every deposited list, read, keyed, and compared to the version before.

A file that cannot be read, or a version that lost more than 10 % of the rows of the version before, is set
aside: its source keeps its last good version, and a failed reading never shows up as « 40 retraits ».
"""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ingest.contract import ChangeRecord, ValueRecord, parse_number
from ingest.lists import (ALIASES_FILE, KeyResolver, ListFile, ListRow, NameRow, UnreadableList, alternative_names, load_aliases,
                          scan_lists)
from ingest.reader_fda import FDA_URL, read_fda
from ingest.reader_sc import SC_URL, read_health_canada

READERS = {("SC", ".xlsx"): read_health_canada, ("FDA", ".html"): read_fda, ("FDA", ".htm"): read_fda}
URLS = {"SC": SC_URL, "FDA": FDA_URL}


@dataclass
class RegistryBuild:
    values: list[ValueRecord] = field(default_factory=list)
    changes: list[ChangeRecord] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)  # relative path -> reason
    warnings: list[str] = field(default_factory=list)


def _read(file: ListFile) -> tuple[list[ListRow], list[str]]:
    reader = READERS.get((file.source, file.path.suffix.lower()))
    if reader is None:
        raise UnreadableList("format non pris en charge pour cette source")
    return reader(file.path)


def _record(file: ListFile, row: ListRow, keys: KeyResolver) -> ValueRecord:
    number = parse_number(row.valeur, file.source)
    doubts = ["valeur sans nombre"] if number is None else []
    if keys.disputed_cas(row.name):
        doubts.append(f"deux numéros CAS publiés pour ce nom : {', '.join(keys.disputed_cas(row.name))}")
    return ValueRecord(
        substance=row.name[:200], cle=keys.key(row.name, row.cas)[:120], type="AI", valeur=row.valeur or "(vide)",
        unite=row.unite, precision=row.precision[:300], source=file.source, version=file.version,
        fichier=file.path.name, lien=URLS.get(file.source, ""), classification="public",
        etat="tableau_officiel" if number is not None else "a_verifier",
        raison=" ; ".join(doubts)[:200], extrait=(row.extrait or row.name)[:2000],
        cas=row.cas[:20],
        autres_noms=[n for n in (row.acronym, *(n for pair in alternative_names(row.name) for n in pair)) if n],
        origine=row.origin[:200],
    )


def _shown(rows: list[ValueRecord]) -> str:
    texts = sorted(f"{v.valeur} {v.unite}".strip() + (f" ({v.precision})" if v.precision else "") for v in rows)
    return "; ".join(texts)[:300]


def diff_versions(old: list[ValueRecord], new: list[ValueRecord], nouveau: bool) -> list[ChangeRecord]:
    """Changes from one version of a source to the next, by key; numbers are compared as numbers."""
    if not old or not new:
        return []
    by_key: dict[str, tuple[list[ValueRecord], list[ValueRecord]]] = defaultdict(lambda: ([], []))
    for value in old:
        by_key[value.cle][0].append(value)
    for value in new:
        by_key[value.cle][1].append(value)

    def figures(rows):
        numbers = [(parse_number(v.valeur, v.source), v) for v in rows]
        return {(v.valeur if n is None else n, "".join(v.unite.lower().split())) for n, v in numbers}

    changes: list[ChangeRecord] = []
    for cle, (before, after) in sorted(by_key.items()):
        if before and not after:
            genre = "retrait"
        elif after and not before:
            genre = "ajout"
        elif figures(before) != figures(after):
            genre = "valeur"
        elif {v.precision for v in before} != {v.precision for v in after}:
            genre = "precision"
        elif {v.origine for v in before} != {v.origine for v in after}:  # same limit, listed for another drug
            genre = "origine"
        else:
            continue
        sample = (after or before)[0]
        shown = (lambda rows: "; ".join(sorted({v.origine for v in rows}))[:300]) if genre == "origine" else _shown
        changes.append(ChangeRecord(
            cle=cle, substance=sample.substance, source=sample.source, version=new[0].version,
            version_avant=old[0].version, genre=genre, avant=shown(before), apres=shown(after),
            classification=sample.classification, fichier=new[0].fichier, nouveau=nouveau,
        ))
    return changes


def build_registry(inbox: Path, previous: list[ValueRecord] | None) -> RegistryBuild:
    files, ignored = scan_lists(inbox)
    build = RegistryBuild(rejected=dict(ignored))
    accepted: list[tuple[ListFile, list[ListRow]]] = []
    last: dict[str, tuple[ListFile, list[ListRow]]] = {}
    for file in files:  # by source, then version
        try:
            rows, warnings = _read(file)
        except UnreadableList as exc:
            build.rejected[file.relative] = str(exc)
            continue
        except Exception as exc:  # third-party parsers raise anything: set the file aside, keep going
            build.rejected[file.relative] = f"{type(exc).__name__} : {exc}"[:300]
            continue
        before = last.get(file.source)
        if before and len(rows) * 10 < len(before[1]) * 9:
            build.rejected[file.relative] = (f"version suspecte : {len(rows)} lignes contre {len(before[1])} "
                                             f"dans la version du {before[0].version}")
            continue
        build.warnings += [f"{file.relative} : {warning}" for warning in warnings]
        last[file.source] = (file, rows)
        accepted.append((file, rows))

    try:
        aliases, alias_warnings = load_aliases(inbox)
    except UnreadableList as exc:  # the team's file is set aside like a list; the night goes on
        build.rejected[ALIASES_FILE] = str(exc)
        aliases, alias_warnings = [], []
    # full names only: an acronym never links two rows
    names = [NameRow((row.name, *(n for n, _ in alternative_names(row.name))), row.cas) for _, rows in accepted for row in rows]
    keys = KeyResolver(names + aliases)
    build.warnings += alias_warnings + keys.warnings
    known = {(v.source, v.fichier) for v in previous or []}
    by_source: dict[str, list[list[ValueRecord]]] = defaultdict(list)
    for file, rows in accepted:
        records = [_record(file, row, keys) for row in rows]
        build.values += records
        by_source[file.source].append(records)
    for versions in by_source.values():
        for old, new in zip(versions, versions[1:]):
            is_new = bool(known) and bool(new) and (new[0].source, new[0].fichier) not in known
            build.changes += diff_versions(old, new, nouveau=is_new)
    return build
