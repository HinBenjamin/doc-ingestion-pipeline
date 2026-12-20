"""EMA: Excel appendix 1 « Acceptable intakes (AIs) established for N-nitrosamines », two sheets."""

import re
from datetime import date, datetime
from pathlib import Path

from ingest.lists import ListRow, UnreadableList, split_acronym
from ingest.reader_sc import _fold, _text

EMA_URL = ("https://www.ema.europa.eu/en/documents/other/"
           "appendix-1-acceptable-intakes-established-n-nitrosamines_en.xlsx")
NMI_LABEL = "non mutagène : contrôlée selon ICH Q3A/B, pas de limite en ng/jour"
OTHER_LABEL = "autre structure N-nitroso"
SHEET, OTHER_SHEET = "N-nitrosamines", "Other N-nitroso-structures"
SHEETS = {SHEET: "n-nitrosamines", OTHER_SHEET: "other n-nitroso"}
NAME, SMILES, CAS, SYNONYM, SOURCE, CATEGORY, LIMIT, NOTE, PUBLISHED = (
    "Name", "SMILES", "CAS RN", "Synonym", "Source", "CPCA Category", "AI (ng/day)", "Note", "Publication date")
COLUMNS = {NAME: "name", SMILES: "smiles", CAS: "cas rn", SYNONYM: "synonym", SOURCE: "source",
           CATEGORY: "cpca category", LIMIT: "ai", NOTE: "note", PUBLISHED: "publication date"}
_SHOWN_ONLY = ("structure", "iupac name")  # known, not read
_CAS = re.compile(r"^\d{2,7}-\d{2}-\d$")
_TWO_NAMES = re.compile(r"\s*/\s+|\s+/\s*")  # "N-nitroso-pseudoephedrine/ N-nitrosoephedrine": two molecules
_DATE_FORMATS = ("%d %B %Y", "%d/%m/%Y", "%Y-%m-%d")
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def ema_row_date(value) -> str:
    """"AAAA-MM-JJ", then " (mark)" when the cell carries one ("01 October 2026 (new)"); the text if unreadable."""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = " ".join(str(value or "").split())
    day, _, mark = text.partition("(")
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(day.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
        return f"{parsed} ({mark.strip()}" if mark else parsed
    return text


def _known(header: str) -> str | None:
    folded = _fold(header)
    if folded.startswith(_SHOWN_ONLY):
        return ""
    return next((name for name, start in COLUMNS.items() if folded.startswith(start)), None)


def _version(lines: list[tuple]) -> str:
    for line in lines[:12]:
        for cell in line:
            if cell not in (None, "") and _ISO_DAY.match(ema_row_date(cell)):
                return ema_row_date(cell)
    return ""


def _rows(lines: list[tuple], sheet: str) -> tuple[list[ListRow], list[str]]:
    other = sheet == OTHER_SHEET
    header_at = next((i for i, line in enumerate(lines[:40])
                      if sum(1 for c in line if _text(c) and _known(_text(c)) is not None) >= 3), None)
    headers = [_text(c) for c in lines[header_at]] if header_at is not None else []
    column: dict[str, int] = {}
    for i, header in enumerate(headers):
        if header and _known(header):
            column.setdefault(_known(header), i)
    for name in COLUMNS:
        if name not in column and not (other and name == CATEGORY):
            raise UnreadableList(f"onglet « {sheet} » : colonne « {name} » absente")
    warnings = [f"colonne inconnue ignorée : « {h} »" for h in headers if h and _known(h) is None]
    rows: list[ListRow] = []
    for line in lines[header_at + 1:]:
        def get(name: str, line=line):
            at = column.get(name)
            return line[at] if at is not None and at < len(line) else None

        names = [n.strip() for n in _TWO_NAMES.split(_text(get(NAME))) if n.strip()]
        if not names:
            continue
        limit = _text(get(LIMIT))
        verdict = limit.upper() == "NMI"
        precision = [NMI_LABEL] if verdict else []
        precision += [OTHER_LABEL] if other else ([f"catégorie {_text(get(CATEGORY))}"] if _text(get(CATEGORY)) else [])
        precision += [_text(get(NOTE))] if _text(get(NOTE)) else []
        cas = get(CAS).strip() if isinstance(get(CAS), str) else ""
        smiles = _text(get(SMILES))
        if len(smiles) < 5 or " " in smiles:  # a filler (« NA », « NS », « - »), not a formula
            smiles = ""
        if len(names) > 1:  # one CAS and one formula for two molecules: they identify neither
            cas = smiles = ""
        parts = [p.strip() for p in re.split(r"[,/]", _text(get(SYNONYM))) if p.strip() and p.strip() != "NA"]
        synonyms = tuple(p for p in parts if "nitros" in p.lower() and len(p) >= 10)
        for name in names:
            name, acronym = split_acronym(name)
            rows.append(ListRow(
                name=name, acronym=acronym, origin=_text(get(SOURCE)), cas=cas if _CAS.match(cas) else "",
                valeur="NMI" if verdict else limit[:40], unite="" if verdict else "ng/day", precision=" · ".join(precision),
                extrait=" | ".join(t for t in (_text(c) for c in line) if t)[:2000], row_date=ema_row_date(get(PUBLISHED)),
                smiles=smiles, synonyms=synonyms,
                acronyms=tuple(p for p in parts if p not in synonyms), verdict=verdict,
            ))
    return rows, warnings


def read_ema(path: Path) -> tuple[list[ListRow], list[str]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(path, read_only=True, data_only=True)
        sheets = {ws.title: list(ws.iter_rows(values_only=True)) for ws in book.worksheets}
    except Exception as exc:  # openpyxl raises zipfile, KeyError, ValueError... on a damaged file
        raise UnreadableList("fichier Excel illisible") from exc
    found: dict[str, list[tuple]] = {}
    warnings: list[str] = []
    for title, lines in sheets.items():
        sheet = next((name for name, start in SHEETS.items() if _fold(title).startswith(start)), None)
        if sheet is None:
            warnings.append(f"onglet inconnu ignoré : « {title} »")
        else:
            found.setdefault(sheet, lines)
    for sheet in SHEETS:
        if sheet not in found:
            raise UnreadableList(f"onglet « {sheet} » absent")
    version = _version(found[SHEET])
    if not version:
        raise UnreadableList(f"onglet « {SHEET} » : date de version absente")
    named = re.match(r"\d{4}-\d{2}-\d{2}", path.name)
    if named and named.group(0) != version:
        raise UnreadableList(f"la date du nom de fichier ({named.group(0)}) diffère de la date de version du fichier ({version})")
    rows: list[ListRow] = []
    for sheet in SHEETS:
        sheet_rows, sheet_warnings = _rows(found[sheet], sheet)
        rows += sheet_rows
        warnings += [f"onglet « {sheet} » : {w}" for w in sheet_warnings]
    return rows, warnings
