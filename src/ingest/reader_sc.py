"""Health Canada: Excel appendix of established acceptable intake limits for N-nitrosamines."""

import re
from datetime import date, datetime
from pathlib import Path

from ingest.lists import ListRow, UnreadableList, split_acronym

SC_URL = ("https://www.canada.ca/en/health-canada/services/drugs-health-products/compliance-enforcement/"
          "information-health-product/drugs/nitrosamine-impurities/established-acceptable-intake-limits.html")
DATE, ORIGIN, NAME, STRUCTURE, CAS, CATEGORY, LIMIT = (
    "Date most recently published (YYYY-MM-DD)", "Related drug substance",
    "N-nitrosamine (and acronym, if available)", "Chemical structure", "CAS RN", "CPCA category", "AI limit (ng/day)")
SC_HEADERS = (DATE, ORIGIN, NAME, STRUCTURE, CAS, CATEGORY, LIMIT)
_REQUIRED = (DATE, ORIGIN, NAME, CAS, CATEGORY, LIMIT)
_NUMBER_THEN_NOTE = re.compile(r"^\s*(\d[\d.,\s]*?)\s*([*†‡¹²³⁴⁵⁶⁷⁸⁹⁰]+|\(\w+\))?\s*$")


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return " ".join(str(value).split())


def read_health_canada(path: Path) -> tuple[list[ListRow], list[str]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(path, read_only=True, data_only=True)
        lines = [[_text(cell) for cell in row] for row in book.worksheets[0].iter_rows(values_only=True)]
    except Exception as exc:  # openpyxl raises zipfile, KeyError, ValueError... on a damaged file
        raise UnreadableList("fichier Excel illisible") from exc
    # the header row: the first of the 10 first lines that holds at least 3 known headers
    header_at = next((i for i, line in enumerate(lines[:10]) if len(set(line) & set(SC_HEADERS)) >= 3), None)
    headers = lines[header_at] if header_at is not None else []
    for name in _REQUIRED:
        if name not in headers:
            raise UnreadableList(f"colonne « {name} » absente")
    column = {name: headers.index(name) for name in SC_HEADERS if name in headers}
    warnings = [f"colonne inconnue ignorée : « {h} »" for h in headers if h and h not in SC_HEADERS]
    rows: list[ListRow] = []
    for line in lines[header_at + 1:]:
        cell = lambda name: line[column[name]] if column.get(name, len(line)) < len(line) else ""  # noqa: E731
        if not cell(NAME):
            continue
        name, acronym = split_acronym(cell(NAME))
        limit = cell(LIMIT)
        match = _NUMBER_THEN_NOTE.match(limit)
        valeur, note = (match.group(1).strip(), match.group(2) or "") if match else (limit, "")
        precision = [f"catégorie {cell(CATEGORY)}"] if cell(CATEGORY) else []
        precision += [f"note {note}"] if note else []
        rows.append(ListRow(
            name=name, acronym=acronym, origin=cell(ORIGIN), cas=cell(CAS), valeur=valeur[:40], unite="ng/day",
            precision=" · ".join(precision), extrait=" | ".join(v for v in line if v)[:2000], row_date=cell(DATE),
        ))
    return rows, warnings
