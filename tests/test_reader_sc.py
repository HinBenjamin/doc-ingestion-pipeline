from pathlib import Path

import pytest

from conftest import SC_HEADERS, make_sc_xlsx
from ingest.lists import UnreadableList
from ingest.reader_sc import read_health_canada


def test_reads_rows_verbatim(tmp_path: Path) -> None:
    path = make_sc_xlsx(tmp_path / "sc.xlsx", SC_HEADERS, [
        ["2026-03-11", "varenicline", "N-nitroso-varenicline (NNV)", None, None, "1", "37*"],
        ["2024-05-02", None, "N-nitrosodimethylamine (NDMA)", None, "62-75-9", None, 96.0]], title_rows=2)
    rows, warnings = read_health_canada(path)
    assert warnings == []
    assert [(r.name, r.acronym, r.origin, r.cas, r.valeur, r.unite, r.precision, r.row_date) for r in rows] == [
        ("N-nitroso-varenicline", "NNV", "varenicline", "", "37", "ng/day", "catégorie 1 · note *", "2026-03-11"),
        ("N-nitrosodimethylamine", "NDMA", "", "62-75-9", "96", "ng/day", "", "2024-05-02")]
    assert rows[1].extrait == "2024-05-02 | N-nitrosodimethylamine (NDMA) | 62-75-9 | 96"


def test_columns_found_by_header_not_position(tmp_path: Path) -> None:
    headers = list(reversed(SC_HEADERS))
    path = make_sc_xlsx(tmp_path / "sc.xlsx", headers, [list(reversed(["2026-03-11", "x", "N-nitroso-x", None, None, "2", "100"]))])
    assert read_health_canada(path)[0][0].valeur == "100"


def test_unknown_column_is_reported(tmp_path: Path) -> None:
    path = make_sc_xlsx(tmp_path / "sc.xlsx", SC_HEADERS + ["New column"],
                        [["2026-03-11", "", "N-nitroso-x", None, None, "", "100", "y"]])
    assert read_health_canada(path)[1] == ["colonne inconnue ignorée : « New column »"]


def test_missing_column_makes_file_unreadable(tmp_path: Path) -> None:
    path = make_sc_xlsx(tmp_path / "sc.xlsx", SC_HEADERS[:-1], [["2026-03-11"]])
    with pytest.raises(UnreadableList, match="colonne « AI Limit \\(ng/day\\) » absente"):
        read_health_canada(path)


def test_value_without_number_is_kept_for_review(tmp_path: Path) -> None:
    path = make_sc_xlsx(tmp_path / "sc.xlsx", SC_HEADERS, [["2026-03-11", "", "N-nitroso-y", None, None, "", "See footnote"]])
    row = read_health_canada(path)[0][0]
    assert (row.valeur, row.unite) == ("See footnote", "ng/day")


def test_broken_file_is_unreadable(tmp_path: Path) -> None:
    (tmp_path / "sc.xlsx").write_bytes(b"pas un xlsx")
    with pytest.raises(UnreadableList, match="fichier Excel illisible"):
        read_health_canada(tmp_path / "sc.xlsx")


def test_real_layout_header_after_title_lines_and_not_applicable_marks(tmp_path: Path) -> None:
    from datetime import datetime

    path = make_sc_xlsx(tmp_path / "sc.xlsx", SC_HEADERS, [
        [datetime(2026, 3, 11), "Labetalol", "N-nitroso-labetalol", None, "2820170-74-7", "―", "1500***"],
        [datetime(2026, 3, 11), "Folic acid", "N-nitroso-folic acid", None, "26360-21-4", "―", "**"],
        [datetime(2024, 12, 11), "―", "N-nitroso-x", None, "_", "4", "1500^"],
        [datetime(2019, 10, 2), "―", "N-nitroso-dimethylamine (NDMA)", None, "62-75-9", "―", 96]], title_rows=20)
    rows, warnings = read_health_canada(path)
    assert warnings == []
    assert [(r.name, r.origin, r.cas, r.valeur, r.precision, r.row_date) for r in rows] == [
        ("N-nitroso-labetalol", "Labetalol", "2820170-74-7", "1500", "note ***", "2026-03-11"),
        ("N-nitroso-folic acid", "Folic acid", "26360-21-4", "**", "", "2026-03-11"),
        ("N-nitroso-x", "", "", "1500", "catégorie 4 · note ^", "2024-12-11"),
        ("N-nitroso-dimethylamine", "", "62-75-9", "96", "", "2019-10-02")]
