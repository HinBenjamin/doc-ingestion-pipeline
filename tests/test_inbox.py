from pathlib import Path

from docling_core.types.doc import DoclingDocument

from ingest.inbox import InboxFile, load_overrides, scan_inbox
from ingest.metadata import UNDATED, describe, find_reference, find_signature_date
from ingest.profil import load_profil

ANSES = load_profil("anses")
GENERIQUE = load_profil("generique")


def _pdf(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-1.4")


def test_scan_reads_three_levels_and_ignores_others(tmp_path: Path) -> None:
    for level in ("public", "interne", "admin"):
        _pdf(tmp_path / level / f"{level}.pdf")
    _pdf(tmp_path / "perdu.pdf")
    _pdf(tmp_path / "brouillon" / "x.pdf")
    files, blocking, ignored = scan_inbox(tmp_path)
    assert {(f.file, f.classification) for f in files} == {
        ("public.pdf", "public"), ("interne.pdf", "interne"), ("admin.pdf", "admin")
    }
    assert sorted(ignored) == ["brouillon/x.pdf", "perdu.pdf"] and blocking == []


def test_names_with_same_identifier_are_blocking(tmp_path: Path) -> None:
    _pdf(tmp_path / "public" / "Avis 2023.pdf")
    _pdf(tmp_path / "interne" / "avis_2023.pdf")
    assert scan_inbox(tmp_path)[1] == [
        "Avis 2023.pdf, avis_2023.pdf : noms trop proches (même identifiant « avis-2023 »), renommer l'un d'eux"
    ]


def test_unreadable_level_folder_is_blocking(tmp_path: Path) -> None:
    _pdf(tmp_path / "interne" / "a.pdf")
    (tmp_path / "interne").chmod(0)
    try:
        assert scan_inbox(tmp_path)[1] == ["interne/ : dossier illisible"]
    finally:
        (tmp_path / "interne").chmod(0o755)


def test_same_name_in_two_levels_is_blocking(tmp_path: Path) -> None:
    for level in ("public", "interne"):
        _pdf(tmp_path / level / "avis.pdf")
    assert scan_inbox(tmp_path)[1] == ["avis.pdf : présent dans plusieurs niveaux (interne, public)"]


def test_inbox_accepts_spaced_accented_name(tmp_path: Path) -> None:
    _pdf(tmp_path / "public" / "Avis Anses Été 2023 (copie).pdf")
    assert scan_inbox(tmp_path)[0][0].file == "Avis Anses Été 2023 (copie).pdf"


def test_find_saisine_across_line_break() -> None:
    assert find_reference("Avis de l'Anses\nSaisine n° 2018-SA-\n0214\n", ANSES) == "2018-SA-0214"
    assert find_reference("saisine 2018-sa-0214", ANSES) == "2018-SA-0214"
    assert find_reference("aucun numéro", ANSES) == ""
    assert find_reference("2018-SA-0214", GENERIQUE) == ""


def test_find_signature_date() -> None:
    assert find_signature_date("Maisons-Alfort, le 17 novembre 2023\nAVIS") == "2023-11-17"
    assert find_signature_date("Maisons-Alfort, le 1er février 2021") == "2021-02-01"
    assert find_signature_date("Maisons-Alfort, le 3 aout 2020") == "2020-08-03"
    assert find_signature_date("sans date") == ""


def test_overrides_win_and_bad_date_is_warned(tmp_path: Path) -> None:
    (tmp_path / "metadonnees.csv").write_text(
        "fichier,titre,saisine,date\na.pdf,Titre corrigé,,2022-13-01\n", encoding="utf-8"
    )
    overrides, warnings = load_overrides(tmp_path)
    assert overrides == {"a.pdf": {"titre": "Titre corrigé"}}
    assert warnings == ["metadonnees.csv ligne 2 : date invalide « 2022-13-01 » (attendu AAAA-MM-JJ)"]


def test_overrides_absent_file_is_fine(tmp_path: Path) -> None:
    assert load_overrides(tmp_path) == ({}, [])


def test_describe_falls_back_and_warns() -> None:
    info, warnings = describe(DoclingDocument(name="vide"), InboxFile("x.pdf", Path("x.pdf"), "public"), {}, ANSES)
    assert (info.title, info.reference, info.published_at, info.classification) == ("x", "", UNDATED, "public")
    assert warnings == ["x.pdf : saisine introuvable", "x.pdf : date introuvable"]


def test_describe_applies_overrides_last() -> None:
    info, warnings = describe(
        DoclingDocument(name="vide"), InboxFile("x.pdf", Path("x.pdf"), "interne"),
        {"titre": "Titre", "reference": "2020-SA-0001", "date": "2020-05-04"}, ANSES,
    )
    assert (info.title, info.reference, info.published_at) == ("Titre", "2020-SA-0001", "2020-05-04")
    assert warnings == []


def test_pick_title_uses_relatif_line_after_bare_avis_heading() -> None:
    from ingest.metadata import pick_title

    lines = [("text", "Maisons-Alfort, le 7 janvier 2016"), ("heading", "AVIS"),
             ("text", "relatif « aux risques des néonicotinoïdes »"), ("heading", "1. CONTEXTE")]
    assert pick_title(lines, ANSES) == "Avis relatif « aux risques des néonicotinoïdes »"
    agency = [("heading", "AVIS*"), ("heading", "de l'Agence nationale ... relatif à une extension d'usage")]
    assert pick_title(agency, ANSES) == "Avis relatif à une extension d'usage"


def test_pick_title_prefers_long_title_then_heading() -> None:
    from ingest.metadata import pick_title

    assert pick_title([("text", "Valeurs"), ("heading", "Actualisation des données SDHI")], ANSES) == "Actualisation des données SDHI"
    assert pick_title([("title", "AVIS"), ("text", "court")], ANSES) == ""


def test_pdf_under_listes_is_not_a_misplaced_avis(tmp_path: Path) -> None:
    (tmp_path / "public").mkdir()
    _pdf(tmp_path / "listes" / "ema" / "2026-11-04-annexe.pdf")
    files, blocking, ignored = scan_inbox(tmp_path)
    assert (files, blocking, ignored) == ([], [], {})


def test_generic_profile_has_no_reference_and_no_warning() -> None:
    info, warnings = describe(DoclingDocument(name="vide"), InboxFile("x.pdf", Path("x.pdf"), "public"), {}, GENERIQUE)
    assert info.reference == "" and warnings == ["x.pdf : date introuvable"]


def test_generic_title_falls_back_to_first_title() -> None:
    from ingest.metadata import pick_title
    lines = [("heading", "AVIS"), ("text", "relatif à une extension d'usage"), ("heading", "Rapport annuel 2024")]
    assert pick_title(lines, GENERIQUE) == "Rapport annuel 2024"
    assert pick_title(lines, ANSES) == "Avis relatif à une extension d'usage"


def test_overrides_accept_saisine_or_reference_column(tmp_path: Path) -> None:
    for header in ("fichier,titre,saisine,date", "fichier,titre,reference,date"):
        (tmp_path / "metadonnees.csv").write_text(f"{header}\na.pdf,,2021-SA-0123,\n", encoding="utf-8")
        assert load_overrides(tmp_path) == ({"a.pdf": {"reference": "2021-SA-0123"}}, [])
    (tmp_path / "metadonnees.csv").write_text("fichier,saisine,reference\na.pdf,ancien,nouveau\n", encoding="utf-8")
    assert load_overrides(tmp_path)[0] == {"a.pdf": {"reference": "nouveau"}}
