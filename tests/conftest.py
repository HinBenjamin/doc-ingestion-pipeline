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
