from pathlib import Path

import pytest
from fpdf import FPDF

from ingest.manifest import ManifestEntry

FILLER = "Le comité a examiné les données de résidus disponibles pour chaque denrée. " * 6


def make_avis_pdf(path: Path) -> Path:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)
    pdf.set_font("Helvetica", size=11)  # latin-1 only: keep fixture text free of curly quotes
    pdf.add_page()
    pdf.set_font(style="B", size=14)
    pdf.cell(0, 12, "1. CONTEXTE DE LA SAISINE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(style="", size=11)
    pdf.multi_cell(0, 6, FILLER)
    pdf.ln(4)
    with pdf.table(col_widths=(60, 40, 40)) as table:
        for row in (("Substance", "LMR (mg/kg)", "DJA"), ("glyphosate", "0,05", "0,5"), ("2,4-D", "0,01", "0,02")):
            line = table.row()
            for value in row:
                line.cell(value)
    pdf.add_page()
    pdf.set_font(style="B", size=14)
    pdf.cell(0, 12, "2. CONCLUSIONS ET RECOMMANDATIONS", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(style="", size=11)
    pdf.multi_cell(0, 6, "L'Agence conclut que l'exposition reste inférieure à la DJA.")
    pdf.ln(12)
    pdf.set_font(style="B", size=14)
    pdf.cell(0, 12, "ANNEXES", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(style="", size=11)
    pdf.multi_cell(0, 6, "Liste des experts consultés.")
    pdf.output(str(path))
    return path


@pytest.fixture
def entry() -> ManifestEntry:
    return ManifestEntry(
        file="avis.pdf",
        url="https://example.org/avis.pdf",
        title="Avis de test",
        saisine="2021-SA-0001",
        published_at="2023-01-01",
        classification="public",
    )


@pytest.fixture
def avis_pdf(tmp_path: Path) -> Path:
    return make_avis_pdf(tmp_path / "avis.pdf")


# verbatim from the real appendix-1.xlsx (version 2026-03-11), line breaks included
SC_HEADERS = ["Date Most Recently Published\n(YYYY-MM-DD)", "Related Drug Substance",
              "N-nitrosamine (and acronym, if available)", "Chemical Structure", "CAS RN \n(if available)", "CPCA Category",
              "AI Limit\n(ng/day)*"]


def make_sc_xlsx(path: Path, headers: list[str], rows: list[list], title_rows: int = 1) -> Path:
    """A Health Canada appendix: a few title lines, the header row, then the rows."""
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    for n in range(title_rows):
        sheet.append([f"Appendix 1 (titre {n + 1})"])
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


def make_sc_version(inbox: Path, version: str, rows: list[tuple]) -> Path:
    """inbox/listes/sc/<version>-x.xlsx; each row is (name, AI value[, CAS[, related drug substance]])."""
    lines = [[version, row[3] if len(row) > 3 else "", row[0], None, row[2] if len(row) > 2 else "", "", row[1]]
             for row in rows]
    return make_sc_xlsx(inbox / "listes" / "sc" / f"{version}-x.xlsx", SC_HEADERS, lines)


# verbatim from the real EMA appendix 1 (Rev. 14, 2026-10-01); « Synonym » alone before 2026
EMA_HEADERS = ["Structure", "Name", "IUPAC name", "SMILES", "CAS RN", "Synonym/ Acronym", "Source", "CPCA Category",
               "AI (ng/day)", "Note", "Publication date"]
EMA_OTHER_HEADERS = [h for h in EMA_HEADERS if h != "CPCA Category"]
EMA_SHEET, EMA_OTHER_SHEET = "N-nitrosamines", "Other N-nitroso-structures"
_EMA_FIELDS = {"Structure": None, "Name": "name", "IUPAC name": None, "SMILES": "smiles", "CAS RN": "cas",
               "Synonym/ Acronym": "synonym", "Source": "source", "CPCA Category": "category", "AI (ng/day)": "ai",
               "Note": "note", "Publication date": "pub"}


def make_ema_xlsx(path: Path, sheets: dict[str, list[dict]], version: str, version_cell=None,
                  headers: dict[str, list[str]] | None = None) -> Path:
    """An EMA appendix: version date on line 5, reference on line 6, headers on line 20, then the rows.
    Each row is a dict: name, ai, and optionally cas ("NA"), smiles, synonym, source, category (3), note, pub."""
    from datetime import datetime

    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        default = EMA_OTHER_HEADERS if title.lower().startswith("other") else EMA_HEADERS
        shown = (headers or {}).get(title, default)
        sheet.cell(row=5, column=1, value=version_cell if version_cell is not None else datetime.fromisoformat(version))
        sheet.cell(row=6, column=1, value="EMA/CHMP/1/2026/Rev. 1")
        for col, header in enumerate(shown, start=1):
            sheet.cell(row=20, column=col, value=header)
        defaults = {"cas": "NA", "smiles": "", "synonym": None, "source": "", "category": 3, "note": None,
                    "pub": datetime(2023, 7, 1)}
        for line, row in enumerate(rows, start=21):
            values = defaults | row
            for col, header in enumerate(default, start=1):
                field = _EMA_FIELDS[header]
                if field:
                    sheet.cell(row=line, column=col, value=values.get(field))
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


def make_ema_version(inbox: Path, version: str, rows: list[dict], other_rows: list[dict] = ()) -> Path:
    """inbox/listes/ema/<version>-ema.xlsx with both sheets."""
    return make_ema_xlsx(inbox / "listes" / "ema" / f"{version}-ema.xlsx",
                         {EMA_SHEET: rows, EMA_OTHER_SHEET: list(other_rows)}, version)
