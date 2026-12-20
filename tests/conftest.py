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
