"""FDA: the "CDER Nitrosamine Impurity Acceptable Intake Limits" page, saved as HTML by a person."""

import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from ingest.lists import ListRow, UnreadableList, split_acronym

FDA_URL = ("https://www.fda.gov/regulatory-information/search-fda-guidance-documents/"
           "cder-nitrosamine-impurity-acceptable-intake-limits")
# table number -> precision label; other numbered tables are reported, not read
FDA_TABLES = {"1": "", "2": "valeur propre à la substance", "3": "provisoire"}
_TABLE_NUMBER = re.compile(r"^Table\s+(\d+)\b", re.I)
_VALUE = re.compile(r"^\s*([\d.,\s]+?)\s*([nµu]?g/day)\b\s*(.*)$", re.I)
_BARE_VALUE = re.compile(r"^\s*(\d[\d.,\s]*?)\s*([*†‡#]*)\s*$")
_HEADER_UNIT = re.compile(r"\(([nµu]?g/day)\)", re.I)
_TITLE_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "caption"}


@dataclass(frozen=True)
class FdaRevision:
    revision: str
    name: str
    change: str
    date: str  # AAAA-MM-JJ, "" if unreadable


class _Tables(HTMLParser):
    """Every top-level <table> as rows of cell texts, with the last title seen before it (or its caption)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[tuple[str, list[list[str]]]] = []
        self._title = ""
        self._title_parts: list[str] | None = None
        self._depth = 0
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in _TITLE_TAGS:
            self._title_parts = []
        elif tag == "table":
            self._depth += 1
            if self._depth == 1:
                self.tables.append((self._title, []))
        elif tag == "tr" and self._depth == 1:
            self.tables[-1][1].append([])
        elif tag in ("td", "th") and self._depth == 1:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in _TITLE_TAGS and self._title_parts is not None:
            title = " ".join("".join(self._title_parts).split())
            self._title_parts = None
            if tag == "caption" and self._depth == 1:
                self.tables[-1] = (title, self.tables[-1][1])
            elif title:
                self._title = title
        elif tag == "table":
            self._depth = max(0, self._depth - 1)
        elif tag in ("td", "th") and self._cell is not None:
            if self.tables and self.tables[-1][1]:
                self.tables[-1][1][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data):
        if self._title_parts is not None:
            self._title_parts.append(data)
        if self._cell is not None:
            self._cell.append(data)


def _tables(path: Path) -> list[tuple[str, list[list[str]]]]:
    parser = _Tables()
    parser.feed(path.read_bytes().decode("utf-8", errors="replace"))
    return parser.tables


def _column(header: list[str], words: str) -> int | None:
    return next((i for i, cell in enumerate(header) if words in cell.lower()), None)


def _rows(table: list[list[str]], number: str) -> list[ListRow]:
    """A renamed or missing column sets the whole file aside: read silently, it would publish a wave of changes."""
    label = FDA_TABLES[number]
    header_at = next((i for i, row in enumerate(table) if _column(row, "nitrosamine name") is not None), None)
    if header_at is None:
        raise UnreadableList(f"tableau {number} : colonne « Nitrosamine Name » absente")
    header = table[header_at]
    name_at, origin_at = _column(header, "nitrosamine name"), _column(header, "source")
    category_at, value_at = _column(header, "potency category"), _column(header, "ai limit")
    required = {"Source": origin_at, "AI Limit": value_at} | ({"Potency Category": category_at} if number == "1" else {})
    for column, at in required.items():
        if at is None:
            raise UnreadableList(f"tableau {number} : colonne « {column} » absente")
    cell = lambda row, at: row[at] if at is not None and at < len(row) else ""  # noqa: E731
    header_unit = _HEADER_UNIT.search(cell(header, value_at))  # Table 2 writes "100", the unit is in the header
    rows: list[ListRow] = []
    for row in table[header_at + 1:]:
        if not cell(row, name_at) or value_at is None:
            continue
        name, acronym = split_acronym(cell(row, name_at))
        origin = cell(row, origin_at)
        match = _VALUE.match(cell(row, value_at))
        bare = _BARE_VALUE.match(cell(row, value_at)) if header_unit and not match else None
        if match:
            valeur, unite, note = match.group(1).strip(), match.group(2), match.group(3).strip()
        elif bare:
            valeur, unite, note = bare.group(1).strip(), header_unit.group(1), bare.group(2)
        else:
            valeur, unite, note = cell(row, value_at), "", ""
        precision = [f"catégorie {cell(row, category_at)}"] if cell(row, category_at) else []
        precision += [label] if label else []
        precision += ["marque #"] if "#" in origin else []
        precision += [f"note {note}"] if note else []
        rows.append(ListRow(
            name=name, acronym=acronym, origin=origin.replace("#", "").strip(), cas="", valeur=valeur[:40],
            unite=unite, precision=" · ".join(precision), extrait=" | ".join(c for c in row if c)[:2000],
        ))
    return rows


def read_fda(path: Path) -> tuple[list[ListRow], list[str]]:
    rows: list[ListRow] = []
    warnings: list[str] = []
    found_table_1 = False
    for title, table in _tables(path):
        if title.lower().startswith("revision table"):
            continue
        match = _TABLE_NUMBER.match(title)
        if not match:
            continue  # layout tables of the page
        number = match.group(1)
        if number not in FDA_TABLES:
            warnings.append(f"tableau inconnu ignoré : « {title} »")
            continue
        found_table_1 |= number == "1"
        rows += _rows(table, number)
    if not found_table_1:
        raise UnreadableList("tableau 1 introuvable")
    return rows, warnings


def _iso(text: str) -> str:
    try:
        return datetime.strptime(text.strip(), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return ""


def read_fda_revisions(path: Path) -> list[FdaRevision]:
    revisions: list[FdaRevision] = []
    for title, table in _tables(path):
        if not title.lower().startswith("revision table") or not table:
            continue
        header = table[0]
        at = [_column(header, w) for w in ("revision", "nitrosamine name", "change", "date")]
        for row in table[1:]:
            values = [row[i] if i is not None and i < len(row) else "" for i in at]
            if values[1]:
                revisions.append(FdaRevision(values[0], values[1], values[2], _iso(values[3])))
    return revisions
