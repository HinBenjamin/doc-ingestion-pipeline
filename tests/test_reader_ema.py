from datetime import datetime
from pathlib import Path

import pytest

from conftest import EMA_HEADERS, EMA_OTHER_SHEET, EMA_SHEET, make_ema_xlsx
from ingest.lists import UnreadableList
from ingest.reader_ema import ema_row_date, read_ema

NMI_LABEL = "non mutagène : contrôlée selon ICH Q3A/B, pas de limite en ng/jour"


def _file(tmp_path: Path, rows: list[dict], others: list[dict] = (), version: str = "2026-10-01", **options) -> Path:
    return make_ema_xlsx(tmp_path / f"{version}-ema.xlsx", {EMA_SHEET: rows, EMA_OTHER_SHEET: list(others)}, version, **options)


def test_reads_both_sheets_with_category_note_and_origin(tmp_path: Path) -> None:
    rows, warnings = read_ema(_file(
        tmp_path,
        [{"name": "1-methyl-4-nitrosopiperazine", "ai": 400, "cas": "16339-07-4", "synonym": "MeNP",
          "source": "Rifampicin", "note": "Limit derived using SAR"}],
        [{"name": "N-nitroso-biotin", "ai": 1500, "source": "D-biotin"}]))
    assert [(r.valeur, r.unite, r.origin, r.cas, r.precision) for r in rows] == [
        ("400", "ng/day", "Rifampicin", "16339-07-4", "catégorie 3 · Limit derived using SAR"),
        ("1500", "ng/day", "D-biotin", "", "autre structure N-nitroso")]
    assert (rows[0].acronyms, rows[0].synonyms, rows[0].verdict) == (("MeNP",), (), False)
    assert warnings == []


def test_nmi_is_a_verdict_not_a_doubt(tmp_path: Path) -> None:
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-ramipril", "ai": "NMI", "note": "Can be controlled according to ICH Q3A/B."}]))
    assert (rows[0].valeur, rows[0].unite, rows[0].verdict) == ("NMI", "", True)
    assert rows[0].precision.startswith(NMI_LABEL)


def test_empty_limit_and_decimal_limit(tmp_path: Path) -> None:
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-a", "ai": None}, {"name": "N-nitroso-b", "ai": 26.5},
                                        {"name": "N-nitroso-c", "ai": 400}]))
    assert [(r.valeur, r.verdict) for r in rows] == [("", False), ("26.5", False), ("400", False)]


def test_cas_kept_only_when_it_looks_like_a_cas(tmp_path: Path) -> None:
    cells = ["57184-25-5", "NA", "NS", None, datetime(2005, 4, 1)]
    rows, _ = read_ema(_file(tmp_path, [{"name": f"N-nitroso-{i}", "ai": 400, "cas": c} for i, c in enumerate(cells)]))
    assert [r.cas for r in rows] == ["57184-25-5", "", "", "", ""]


def test_two_names_with_a_slash_give_two_rows(tmp_path: Path) -> None:
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-pseudoephedrine/                          N-nitrosoephedrine",
                                         "ai": 1500, "smiles": " CC(N(C)N=O)C(O)c1ccccc1 "}]))
    assert [(r.name, r.valeur, r.smiles, r.cas) for r in rows] == [  # the pair's formula and CAS identify neither
        ("N-nitroso-pseudoephedrine", "1500", "", ""), ("N-nitrosoephedrine", "1500", "", "")]


def test_synonym_cell_splits_full_names_from_acronyms(tmp_path: Path) -> None:
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-aryl piperazine", "ai": 400, "synonym": "N-nitroso-desalkyl-quetiapine/ NDAQ"},
                                        {"name": "N-nitroso-dimethylethylamine", "ai": 26.5, "synonym": "NDMEA, NNDMA"}]))
    assert [(r.synonyms, r.acronyms) for r in rows] == [
        (("N-nitroso-desalkyl-quetiapine",), ("NDAQ",)), ((), ("NDMEA", "NNDMA"))]


def test_publication_dates_keep_their_mark() -> None:
    assert ema_row_date(datetime(2023, 7, 1)) == "2023-07-01"
    assert ema_row_date("01 October 2026 (new)") == "2026-10-01 (new)"
    assert ema_row_date("15/01/2024 \n") == "2024-01-15"
    assert ema_row_date("1 July 2023 (updated)") == "2023-07-01 (updated)"
    assert ema_row_date("bientôt") == "bientôt"


def test_row_date_and_extract_are_kept(tmp_path: Path) -> None:
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-a", "ai": 18, "pub": "01 October 2026 (new)", "source": "Sumatriptan"}]))
    assert rows[0].row_date == "2026-10-01 (new)"
    assert rows[0].extrait == "N-nitroso-a | NA | Sumatriptan | 3 | 18 | 01 October 2026 (new)"


def test_version_written_as_text_is_read(tmp_path: Path) -> None:  # Review Focus 1
    rows, _ = read_ema(_file(tmp_path, [{"name": "N-nitroso-a", "ai": 18}], version_cell="01 October 2026"))
    assert [r.valeur for r in rows] == ["18"]


def test_file_date_must_match_version_date(tmp_path: Path) -> None:
    path = _file(tmp_path, [{"name": "N-nitroso-a", "ai": 18}], version="2026-06-01")
    misnamed = path.rename(tmp_path / "2026-10-01-ema.xlsx")
    with pytest.raises(UnreadableList, match=r"la date du nom de fichier \(2026-10-01\) diffère de la date de version du fichier \(2026-06-01\)"):
        read_ema(misnamed)


def test_missing_sheet_or_column_sets_the_file_aside(tmp_path: Path) -> None:
    only_one = make_ema_xlsx(tmp_path / "2026-10-01-a.xlsx", {EMA_SHEET: [{"name": "N-nitroso-a", "ai": 18}]}, "2026-10-01")
    with pytest.raises(UnreadableList, match="onglet « Other N-nitroso-structures » absent"):
        read_ema(only_one)
    renamed = [("Formula" if h == "SMILES" else h) for h in EMA_HEADERS]
    with pytest.raises(UnreadableList, match="onglet « N-nitrosamines » : colonne « SMILES » absente"):
        read_ema(_file(tmp_path, [{"name": "N-nitroso-a", "ai": 18}], headers={EMA_SHEET: renamed}))


def test_old_synonym_header_is_accepted(tmp_path: Path) -> None:
    old = [("Synonym" if h == "Synonym/ Acronym" else h) for h in EMA_HEADERS]
    rows, warnings = read_ema(_file(tmp_path, [{"name": "N-nitroso-a", "ai": 18, "synonym": "NA1"}], headers={EMA_SHEET: old}))
    assert (rows[0].acronyms, warnings) == (("NA1",), [])


def test_extra_sheet_is_ignored_with_a_warning(tmp_path: Path) -> None:  # Review Focus 5
    path = make_ema_xlsx(tmp_path / "2026-10-01-ema.xlsx", {EMA_SHEET: [{"name": "N-nitroso-a", "ai": 18}], EMA_OTHER_SHEET: [],
                                                             "Revision history": []}, "2026-10-01")
    rows, warnings = read_ema(path)
    assert [r.name for r in rows] == ["N-nitroso-a"]
    assert warnings == ["onglet inconnu ignoré : « Revision history »"]
