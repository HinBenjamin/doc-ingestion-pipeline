from pathlib import Path

import pytest

from ingest.lists import UnreadableList
from ingest.reader_fda import FdaRevision, read_fda, read_fda_revisions

SYNTH = """<h2>Table 1. Recommended AI Limits</h2><table><thead><tr><th>Nitrosamine Name</th><th>Source*</th>
<th>Potency Category</th><th>Recommended AI Limit</th></tr></thead><tbody>
<tr><td>N-nitroso-varenicline (NNV)</td><td>Varenicline</td><td>1</td><td>37 ng/day</td></tr>
<tr><td>N-nitroso-foo</td><td>Foo#</td><td>4</td><td>1500 ng/day**</td></tr></tbody></table>
<h2>Table 3. Interim AI Limits</h2><table><tr><th>Nitrosamine Name</th><th>Source</th><th>Interim AI Limit</th><th>Estimated Duration</th></tr>
<tr><td>N-nitroso-bar</td><td>Bar</td><td>178 ng/day</td><td>Until 2027</td></tr></table>
<h2>Table 9. Something new</h2><table><tr><th>A</th></tr><tr><td>b</td></tr></table>
<h2>Revision Table</h2><table><tr><th>Revision</th><th>Nitrosamine Name</th><th>Change</th><th>Date Posted</th></tr>
<tr><td>30</td><td>N-nitroso-foo</td><td>Added</td><td>9/24/2026</td></tr></table>"""


def _page(tmp_path: Path, html: str) -> Path:
    path = tmp_path / "2026-09-24-fda.html"
    path.write_text(f"<html><body>{html}</body></html>", encoding="utf-8")
    return path


def test_reads_table_1_and_marks(tmp_path: Path) -> None:
    rows, _ = read_fda(_page(tmp_path, SYNTH))
    assert [(r.name, r.acronym, r.origin, r.valeur, r.unite, r.precision) for r in rows[:2]] == [
        ("N-nitroso-varenicline", "NNV", "Varenicline", "37", "ng/day", "catégorie 1"),
        ("N-nitroso-foo", "", "Foo", "1500", "ng/day", "catégorie 4 · marque # · note **")]
    assert rows[0].extrait == "N-nitroso-varenicline (NNV) | Varenicline | 1 | 37 ng/day"


def test_interim_rows_are_provisional(tmp_path: Path) -> None:
    rows, _ = read_fda(_page(tmp_path, SYNTH))
    assert [(r.name, r.precision) for r in rows if r.name == "N-nitroso-bar"] == [("N-nitroso-bar", "provisoire")]


def test_unknown_table_is_reported_not_read(tmp_path: Path) -> None:
    rows, warnings = read_fda(_page(tmp_path, SYNTH))
    assert warnings == ["tableau inconnu ignoré : « Table 9. Something new »"]
    assert all(r.name != "b" for r in rows)


def test_page_without_table_1_is_unreadable(tmp_path: Path) -> None:
    with pytest.raises(UnreadableList, match="tableau 1 introuvable"):
        read_fda(_page(tmp_path, SYNTH.replace("Table 1.", "Table One.")))


def test_revision_table(tmp_path: Path) -> None:
    assert read_fda_revisions(_page(tmp_path, SYNTH)) == [FdaRevision("30", "N-nitroso-foo", "Added", "2026-09-24")]


def test_unit_from_header_when_cell_has_none(tmp_path: Path) -> None:
    page = _page(tmp_path, SYNTH.replace("<h2>Table 9.", """<h2>Table 2: FDA Recommended AI Limits</h2><table><thead><tr>
<th>Nitrosamine Name</th><th>Source</th><th>Recommended AI Limit (ng/day)</th><th>Surrogate</th><th>Date Added to Table</th></tr></thead>
<tbody><tr><td>N-nitroso-desmethyl-diltiazem</td><td>Diltiazem</td><td>100</td><td>x</td><td>3/11/2026</td></tr></tbody></table><h2>Table 9."""))
    row = next(r for r in read_fda(page)[0] if r.name == "N-nitroso-desmethyl-diltiazem")
    assert (row.valeur, row.unite, row.precision) == ("100", "ng/day", "valeur propre à la substance")


def test_real_extract_reads_every_kept_row() -> None:
    page = Path(__file__).parent / "fixtures" / "fda-extrait.html"
    rows, warnings = read_fda(page)
    assert len(rows) == 15  # 5 rows from each of tables 1, 2 and 3
    assert all(r.name and r.valeur[:1].isdigit() and r.unite == "ng/day" for r in rows)
    assert sum("provisoire" in r.precision for r in rows) == 5
    assert sum("propre à la substance" in r.precision for r in rows) == 5
    assert warnings == ["tableau inconnu ignoré : « Table 4: Recommended Implementation Timelines »",
                        "tableau inconnu ignoré : « Table 5: Recommended Analytical Testing Methods »"]
    revisions = read_fda_revisions(page)
    assert revisions and all(r.date for r in revisions)


def test_renamed_category_column_makes_file_unreadable(tmp_path: Path) -> None:
    # a renamed header must not publish « 230 changements de précision »
    with pytest.raises(UnreadableList, match="tableau 1 : colonne « Potency Category » absente"):
        read_fda(_page(tmp_path, SYNTH.replace("<th>Potency Category</th>", "<th>CPCA Category</th>")))


def test_renamed_source_or_limit_column_makes_file_unreadable(tmp_path: Path) -> None:
    with pytest.raises(UnreadableList, match="tableau 3 : colonne « Source » absente"):
        read_fda(_page(tmp_path, SYNTH.replace("<th>Source</th>", "<th>Origin</th>")))
    with pytest.raises(UnreadableList, match="tableau 1 : colonne « AI Limit » absente"):
        read_fda(_page(tmp_path, SYNTH.replace("<th>Recommended AI Limit</th>", "<th>Recommended Intake</th>")))
