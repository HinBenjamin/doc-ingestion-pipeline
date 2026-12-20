from pathlib import Path

from ingest.contract import parse_number
import pytest

from ingest.lists import KeyResolver, NameRow, UnreadableList, fold_name, load_aliases, scan_lists, split_acronym


def _touch(root: Path, *relatives: str) -> None:
    for rel in relatives:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x")


def test_fold_name_ignores_case_accents_spaces_hyphens_and_acronym() -> None:
    assert fold_name("N-nitroso-varenicline (NNV)") == fold_name("N-Nitroso Varénicline") == "nnitrosovarenicline"


def test_fold_name_keeps_digit_separators() -> None:
    assert fold_name("N-nitroso-1,2-dimethyl") == fold_name("N-nitroso-1-2-dimethyl") == "nnitroso1,2dimethyl"
    assert fold_name("N-nitroso-12-dimethyl") == "nnitroso12dimethyl"


def test_split_acronym() -> None:
    assert split_acronym("N-nitrosodimethylamine (NDMA)") == ("N-nitrosodimethylamine", "NDMA")
    assert split_acronym("N-nitroso-foo") == ("N-nitroso-foo", "")


def test_cas_links_same_name_across_lists() -> None:
    keys = KeyResolver([NameRow(("N-nitrosodimethylamine",), "62-75-9"), NameRow(("N-Nitrosodimethylamine",), "")])
    assert keys.key("N-Nitrosodimethylamine", "") == keys.key("N-nitrosodimethylamine", "62-75-9") == "cas:62-75-9"


def test_acronym_never_links_two_rows() -> None:
    keys = KeyResolver([NameRow(("N-nitroso-a",), ""), NameRow(("N-nitroso-b",), "")])
    assert keys.key("N-nitroso-a", "") != keys.key("N-nitroso-b", "")


def test_name_with_two_cas_is_keyed_by_name_alone() -> None:
    # Health Canada corrected a CAS typo between two versions (269760-88-8 -> 296760-88-8): one molecule, one key
    keys = KeyResolver([NameRow(("X-nitroso",), "1-1-1"), NameRow(("X nitroso",), "2-2-2"), NameRow(("X-Nitroso",), ""),
                        NameRow(("Y-nitroso",), "1-1-1")])
    assert keys.key("X-nitroso", "1-1-1") == keys.key("X nitroso", "2-2-2") == keys.key("X-Nitroso", "") == "nom:xnitroso"
    assert keys.key("Y-nitroso", "1-1-1") == "nom:ynitroso"  # never merged through the disputed CAS
    assert keys.warnings == ["« xnitroso » : deux numéros CAS (1-1-1, 2-2-2), rapprochement par le nom seul",
                             "« ynitroso » : deux numéros CAS (1-1-1, 2-2-2), rapprochement par le nom seul"]


def test_alias_file_links_names(tmp_path: Path) -> None:
    (tmp_path / "nitrosamines.csv").write_text("nom,cas,autres_noms\nN-nitroso-foo,,N-nitroso foo acid;NFA-x\n", encoding="utf-8")
    rows, warnings = load_aliases(tmp_path)
    keys = KeyResolver(rows)
    assert keys.key("N-nitroso foo acid", "") == keys.key("N-nitroso-foo", "")
    assert warnings == []


def test_scan_lists_reads_source_and_version(tmp_path: Path) -> None:
    _touch(tmp_path, "listes/fda/2026-09-24-fda.html", "listes/sc/2026-03-11-appendix-1.xlsx")
    files, ignored = scan_lists(tmp_path)
    assert [(f.source, f.version, f.relative) for f in files] == [
        ("FDA", "2026-09-24", "listes/fda/2026-09-24-fda.html"),
        ("SC", "2026-03-11", "listes/sc/2026-03-11-appendix-1.xlsx"),
    ]
    assert ignored == {}


def test_scan_lists_sets_aside_undated_and_unknown_source(tmp_path: Path) -> None:
    _touch(tmp_path, "listes/fda/fda.html", "listes/swissmedic/2026-01-01-x.pdf")
    _, ignored = scan_lists(tmp_path)
    assert ignored == {
        "listes/fda/fda.html": "mis de côté : le nom doit commencer par la date de la version (AAAA-MM-JJ)",
        "listes/swissmedic/2026-01-01-x.pdf": "mis de côté : source inconnue « swissmedic »",
    }


def test_two_versions_same_date_second_set_aside(tmp_path: Path) -> None:
    _touch(tmp_path, "listes/fda/2026-09-24-a.html", "listes/fda/2026-09-24-b.html")
    files, ignored = scan_lists(tmp_path)
    assert [f.relative for f in files] == ["listes/fda/2026-09-24-a.html"]
    assert ignored == {"listes/fda/2026-09-24-b.html": "mis de côté : une autre version de fda porte la même date"}


def test_parse_number_follows_source_locale() -> None:
    assert parse_number("1,500", "FDA") == 1500
    assert parse_number("26.5", "SC") == 26.5
    assert parse_number("1 500", "FDA") == 1500
    assert parse_number("0,003", "ANSES") == 0.003
    assert parse_number("voir note", "FDA") is None


def test_alias_file_from_french_excel_loads(tmp_path: Path) -> None:
    # Excel on a French Windows saves cp1252 and « ; » unless told « CSV UTF-8 (délimité par des virgules) »
    (tmp_path / "nitrosamines.csv").write_bytes("nom;cas;autres_noms\nN-nitroso-é;;N-nitroso-e2\n".encode("cp1252"))
    rows, warnings = load_aliases(tmp_path)
    assert (rows, warnings) == ([NameRow(("N-nitroso-é", "N-nitroso-e2"), "")], [])


def test_alias_file_without_expected_columns_is_unreadable(tmp_path: Path) -> None:
    (tmp_path / "nitrosamines.csv").write_text("name,cas\nx,\n", encoding="utf-8")
    with pytest.raises(UnreadableList, match="colonnes attendues : nom,cas,autres_noms"):
        load_aliases(tmp_path)


def test_scan_skips_system_and_lock_files(tmp_path: Path) -> None:
    folder = tmp_path / "listes" / "sc"
    folder.mkdir(parents=True)
    for name in (".DS_Store", "~$2026-03-11-x.xlsx", "2026-03-11-x.xlsx"):
        (folder / name).write_bytes(b"x")
    files, ignored = scan_lists(tmp_path)
    assert [f.relative for f in files] == ["listes/sc/2026-03-11-x.xlsx"] and ignored == {}


def test_scan_reads_ema_folder(tmp_path: Path) -> None:
    folder = tmp_path / "listes" / "ema"
    folder.mkdir(parents=True)
    (folder / "2026-10-01-ema.xlsx").write_bytes(b"x")
    files, ignored = scan_lists(tmp_path)
    assert [(f.source, f.version) for f in files] == [("EMA", "2026-10-01")] and ignored == {}


def test_identical_smiles_links_two_names() -> None:
    keys = KeyResolver([NameRow(("A-nitroso",), "", smiles="CCN(C)N=O"), NameRow(("B-nitroso",), "", smiles="CCN(C)N=O")])
    assert keys.key("A-nitroso", "") == keys.key("B-nitroso", "")


def test_empty_smiles_never_links() -> None:  # Review Focus 2
    keys = KeyResolver([NameRow(("A-nitroso",), "", smiles=""), NameRow(("B-nitroso",), "", smiles="")])
    assert keys.key("A-nitroso", "") != keys.key("B-nitroso", "")


def test_two_rows_of_one_list_are_never_merged() -> None:
    # EMA Rev. 13 gives « N-nitrosoephedrine » as a synonym of pseudoephedrine; FDA lists them as two rows
    rows = [NameRow(("N-nitroso-pseudoephedrine", "N-nitrosoephedrine"), ""), NameRow(("N-nitroso-pseudoephedrine",), "1850-88-0")]
    keys = KeyResolver(rows, apart=[{"N-nitroso-ephedrine", "N-nitroso-pseudoephedrine"}])
    assert keys.key("N-nitrosoephedrine", "") != keys.key("N-nitroso-pseudoephedrine", "1850-88-0")
    assert keys.key("N-nitroso-pseudoephedrine", "") == keys.key("N-nitroso-pseudoephedrine", "1850-88-0")
    assert any("deux lignes d'une même liste" in w for w in keys.warnings)
