from pathlib import Path

from conftest import make_sc_version as _sc
from ingest.registry import build_registry


def _filler(n: int) -> list[tuple]:
    return [(f"N-nitroso-f{i}", "100") for i in range(n)]


def _fda(inbox: Path, version: str, rows: list[tuple]) -> Path:
    lines = "".join(f"<tr><td>{name}</td><td></td><td></td><td>{value}</td></tr>" for name, value in rows)
    path = inbox / "listes" / "fda" / f"{version}-fda.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<h2>Table 1. Recommended AI Limits</h2><table><tr><th>Nitrosamine Name</th><th>Source*</th>"
                    f"<th>Potency Category</th><th>Recommended AI Limit</th></tr>{lines}</table>", encoding="utf-8")
    return path


def test_first_run_has_history_but_nothing_new(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "100")])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "400")])
    build = build_registry(tmp_path, previous=None)
    assert [(c.genre, c.avant, c.apres, c.nouveau) for c in build.changes] == [("valeur", "100 ng/day", "400 ng/day", False)]
    assert {v.version for v in build.values} == {"2026-01-10", "2026-03-11"}
    assert {v.etat for v in build.values} == {"tableau_officiel"}


def test_version_deposited_since_last_release_is_new(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "100")])
    first = build_registry(tmp_path, previous=None)
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "100"), ("N-nitroso-b", "26.5")])
    build = build_registry(tmp_path, previous=first.values)
    assert [(c.genre, c.substance, c.nouveau) for c in build.changes] == [("ajout", "N-nitroso-b", True)]


def test_value_change_detected_numerically_not_textually(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "1500")])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "1,500")])
    assert build_registry(tmp_path, previous=None).changes == []


def test_precision_change_is_its_own_kind(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "100*")])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "100")])
    assert [c.genre for c in build_registry(tmp_path, previous=None).changes] == ["precision"]


def test_removal_is_a_change(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "100")] + _filler(19))
    _sc(tmp_path, "2026-03-11", _filler(19))
    assert [(c.genre, c.substance) for c in build_registry(tmp_path, previous=None).changes] == [("retrait", "N-nitroso-a")]


def test_suspect_version_losing_over_10_percent_is_set_aside(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", _filler(20))
    _sc(tmp_path, "2026-03-11", _filler(17))
    build = build_registry(tmp_path, previous=None)
    assert build.rejected == {"listes/sc/2026-03-11-x.xlsx": "version suspecte : 17 lignes contre 20 dans la version du 2026-01-10"}
    assert build.changes == [] and {v.version for v in build.values} == {"2026-01-10"}


def test_exactly_10_percent_loss_is_accepted(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", _filler(20))
    _sc(tmp_path, "2026-03-11", _filler(18))
    assert build_registry(tmp_path, previous=None).rejected == {}


def test_unreadable_file_set_aside_previous_version_kept(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-01-10", [("N-nitroso-a", "100")])
    (tmp_path / "listes/sc/2026-03-11-x.xlsx").write_bytes(b"pas un xlsx")
    build = build_registry(tmp_path, previous=None)
    assert build.rejected == {"listes/sc/2026-03-11-x.xlsx": "fichier Excel illisible"}
    assert len(build.values) == 1


def test_scan_rejections_are_reported(tmp_path: Path) -> None:
    (tmp_path / "listes/fda").mkdir(parents=True)
    (tmp_path / "listes/fda/fda.html").write_text("x")
    assert build_registry(tmp_path, previous=None).rejected == {
        "listes/fda/fda.html": "mis de côté : le nom doit commencer par la date de la version (AAAA-MM-JJ)"}


def test_same_nitrosamine_in_two_sources_shares_key(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-03-11", [("N-nitrosodimethylamine (NDMA)", "96", "62-75-9")])
    _fda(tmp_path, "2026-09-24", [("N-Nitrosodimethylamine", "96 ng/day")])
    values = build_registry(tmp_path, previous=None).values
    assert {v.source: v.cle for v in values} == {"SC": "cas:62-75-9", "FDA": "cas:62-75-9"}
    sc = next(v for v in values if v.source == "SC")
    assert (sc.autres_noms, sc.cas, sc.type, sc.classification, sc.lien.startswith("https://www.canada.ca/")) == (
        ["NDMA"], "62-75-9", "AI", "public", True)


def test_value_without_number_is_to_be_checked(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-03-11", [("N-nitroso-y", "See footnote")])
    value = build_registry(tmp_path, previous=None).values[0]
    assert (value.etat, value.raison) == ("a_verifier", "valeur sans nombre")


def test_new_row_for_another_origin_is_an_origin_change(tmp_path: Path) -> None:
    _sc(tmp_path, "2024-12-11", [("N-nitroso-a", "400", "1-1-1", "Hydroxyzine")])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "400", "1-1-1", "Quetiapine"), ("N-nitroso-a", "400", "1-1-1", "Hydroxyzine")])
    assert [(c.genre, c.avant, c.apres) for c in build_registry(tmp_path, previous=None).changes] == [
        ("origine", "Hydroxyzine", "Hydroxyzine; Quetiapine")]


def test_cas_corrected_between_versions_is_not_a_change(tmp_path: Path) -> None:
    _sc(tmp_path, "2024-12-11", [("N-nitroso-N-methyl-1-naphthylmethylamine", "18", "269760-88-8")])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-N-methyl-1-naphthylmethylamine", "18", "296760-88-8")])
    build = build_registry(tmp_path, previous=None)
    assert build.changes == [] and len({v.cle for v in build.values}) == 1
    assert {v.raison for v in build.values} == {"deux numéros CAS publiés pour ce nom : 269760-88-8, 296760-88-8"}


def test_cell_with_two_names_links_through_either(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-03-11", [("N-nitroso-ethylisopropylamine (NEIPA)", "26.5", "16339-04-1"),
                                 ("N-nitroso-desalkyl-quetiapine (NDAQ)", "400")])
    _fda(tmp_path, "2026-09-24", [("N-nitroso-isopropylethylamine (NIPEA) or N-nitroso-ethylisopropylamine (NEIPA)", "26.5 ng/day"),
                                  ("N-nitroso-norquetiapine aka N-nitroso-desalkylquetiapine (NDAQ)", "400 ng/day")])
    values = build_registry(tmp_path, previous=None).values
    keys = {(v.source, v.cle) for v in values}
    assert {cle for source, cle in keys if source == "SC"} == {cle for source, cle in keys if source == "FDA"}
    fda = next(v for v in values if v.source == "FDA" and "NIPEA" in v.substance)
    assert fda.substance == "N-nitroso-isopropylethylamine (NIPEA) or N-nitroso-ethylisopropylamine"  # shown verbatim
    assert fda.autres_noms == ["NEIPA", "N-nitroso-isopropylethylamine", "NIPEA", "N-nitroso-ethylisopropylamine"]


def test_unreadable_alias_file_is_set_aside_and_night_goes_on(tmp_path: Path) -> None:
    _sc(tmp_path, "2026-03-11", [("N-nitroso-a", "100")])
    (tmp_path / "nitrosamines.csv").write_text("name,cas\nx,\n", encoding="utf-8")
    build = build_registry(tmp_path, previous=None)
    assert build.rejected == {"nitrosamines.csv": "colonnes attendues : nom,cas,autres_noms"} and len(build.values) == 1


from conftest import make_ema_version as _ema  # noqa: E402
from ingest.reader_ema import EMA_URL  # noqa: E402

HINT_TAIL = " (même médicament d'origine, même limite) : vérifier"


def test_ema_values_are_official_with_their_link(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-a", "ai": 400}])
    value = build_registry(tmp_path, previous=None).values[0]
    assert (value.source, value.lien, value.etat, value.valeur, value.unite) == ("EMA", EMA_URL, "tableau_officiel", "400", "ng/day")


def test_nmi_is_official_without_doubt_and_empty_cell_is_flagged(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-ramipril", "ai": "NMI"}, {"name": "N-nitroso-olaparib-x", "ai": None}])
    values = build_registry(tmp_path, previous=None).values
    assert [(v.valeur, v.etat, v.raison) for v in values] == [
        ("NMI", "tableau_officiel", ""), ("(vide)", "a_verifier", "case vide dans la liste")]


def test_limit_becoming_nmi_is_a_value_change(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-folic acid", "ai": 1500}])
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-folic acid", "ai": "NMI"}])
    changes = build_registry(tmp_path, previous=None).changes
    assert [(c.genre, c.avant.split(" (")[0], c.apres.split(" (")[0]) for c in changes] == [("valeur", "1500 ng/day", "NMI")]


def test_rename_with_same_smiles_is_not_a_change(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-desbutyldronedarone", "ai": 400, "smiles": "CCCCN(N=O)CCC"}])
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-desbutyldronedaron+B97:B139e", "ai": 400, "smiles": "CCCCN(N=O)CCC"}])
    build = build_registry(tmp_path, previous=None)
    assert build.changes == [] and len({v.cle for v in build.values}) == 1


def test_smiles_shared_inside_one_version_does_not_merge(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-pseudoephedrine/ N-nitrosoephedrine", "ai": 1500,
                                   "smiles": "CC(N(C)N=O)C(O)c1ccccc1"}])
    assert len({v.cle for v in build_registry(tmp_path, previous=None).values}) == 2


def test_ema_synonym_links_to_another_agency_but_acronym_does_not(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-10-01", [
        {"name": "N-nitroso-aryl piperazine", "ai": 400, "synonym": "N-nitroso-desalkyl-quetiapine/ NDAQ"},
        {"name": "4-(methylnitrosamino)-1-(3-pyridyl)-1-butanone", "ai": 100, "synonym": "NNK"}])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-desalkyl-quetiapine", "400"), ("NNK", "100")])
    cle = {v.substance: v.cle for v in build_registry(tmp_path, previous=None).values}
    assert cle["N-nitroso-aryl piperazine"] == cle["N-nitroso-desalkyl-quetiapine"]
    assert cle["4-(methylnitrosamino)-1-(3-pyridyl)-1-butanone"] != cle["NNK"]


def test_rename_hint_on_both_sides(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-deshydroxyethyl-N-nitroso dasatinib", "ai": 400, "source": "Dasatinib"}])
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-N-deshydroxyethyl-dasatinib", "ai": 400, "source": "Dasatinib"}])
    notes = {c.genre: c.note for c in build_registry(tmp_path, previous=None).changes}
    assert notes == {
        "retrait": "peut-être renommée en « N-nitroso-N-deshydroxyethyl-dasatinib »" + HINT_TAIL,
        "ajout": "peut-être l'ancienne « N-deshydroxyethyl-N-nitroso dasatinib » renommée" + HINT_TAIL}


def test_no_rename_hint_without_same_origin_and_limit(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-x", "ai": 400, "source": "Dasatinib"}, {"name": "N-nitroso-p", "ai": 400}])
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-y", "ai": 1500, "source": "Dasatinib"}, {"name": "N-nitroso-q", "ai": 400}])
    changes = build_registry(tmp_path, previous=None).changes
    assert len(changes) == 4 and {c.note for c in changes} == {""}


def test_rename_hint_names_every_candidate_up_to_three(tmp_path: Path) -> None:  # Review Focus 3
    old = [{"name": f"Mirabegron old {n}", "ai": 400, "source": "Mirabegron"} for n in "AB"]
    _ema(tmp_path, "2026-06-01", old)
    _ema(tmp_path, "2026-10-01", [{"name": f"Mirabegron new {n}", "ai": 400, "source": "Mirabegron"} for n in "CD"])
    build = build_registry(tmp_path, previous=None)
    retraits = [c.note for c in build.changes if c.genre == "retrait"]
    assert retraits == ["peut-être renommée en « Mirabegron new C » ou « Mirabegron new D »" + HINT_TAIL] * 2
    assert len({v.cle for v in build.values}) == 4

    other = tmp_path / "quatre"
    _ema(other, "2026-06-01", old)
    _ema(other, "2026-10-01", [{"name": f"Mirabegron new {n}", "ai": 400, "source": "Mirabegron"} for n in "CDEF"])
    retraits = [c.note for c in build_registry(other, previous=None).changes if c.genre == "retrait"]
    assert retraits[0] == "peut-être renommée en « Mirabegron new C » ou « Mirabegron new D » ou « Mirabegron new E »" + HINT_TAIL


def test_cas_of_a_two_name_cell_is_given_to_neither(tmp_path: Path) -> None:
    # EMA writes one CAS for « pseudoephedrine / ephedrine »: given to both, it merged two molecules and their FDA rows
    _ema(tmp_path, "2025-05-15", [{"name": "N-nitroso-pseudoephedrine/ N-nitrosoephedrine", "ai": 1500, "cas": "1850-88-0"}])
    _sc(tmp_path, "2026-03-11", [("N-nitroso-pseudoephedrine", "1500", "1850-88-0")])
    _fda(tmp_path, "2026-09-24", [("N-nitroso-ephedrine", "1500 ng/day")])
    values = build_registry(tmp_path, previous=None).values
    cle = {(v.source, v.substance): v.cle for v in values}
    assert cle[("EMA", "N-nitrosoephedrine")] == cle[("FDA", "N-nitroso-ephedrine")] != cle[("SC", "N-nitroso-pseudoephedrine")]
    assert {v.cas for v in values if v.source == "EMA"} == {""}


def test_synonym_never_merges_two_rows_another_list_keeps_apart(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-pseudoephedrine", "ai": 1500, "synonym": "N-nitrosoephedrine"}])
    _fda(tmp_path, "2026-09-24", [("N-nitroso-ephedrine", "1500 ng/day"), ("N-nitroso-pseudoephedrine", "1500 ng/day")])
    cle = {(v.source, v.substance): v.cle for v in build_registry(tmp_path, previous=None).values}
    assert cle[("FDA", "N-nitroso-ephedrine")] != cle[("FDA", "N-nitroso-pseudoephedrine")] == cle[("EMA", "N-nitroso-pseudoephedrine")]


def test_names_of_one_two_name_cell_are_not_kept_apart(tmp_path: Path) -> None:
    # EMA Rev. 9 « aryl piperazine / desalkylquetiapine » is one row, one molecule: Rev. 13 gives the second as a synonym
    _ema(tmp_path, "2025-05-15", [{"name": "N-nitroso-aryl piperazine/ N-nitroso-desalkylquetiapine", "ai": 400}])
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-aryl piperazine", "ai": 400, "synonym": "N-nitroso-desalkyl-quetiapine/ NDAQ"},
                                  {"name": "N-nitroso-other", "ai": 18}])  # same row count: not a suspect version
    build = build_registry(tmp_path, previous=None)
    assert len({v.cle for v in build.values if v.substance != "N-nitroso-other"}) == 1
    assert not [w for w in build.warnings if "même liste" in w]


def test_a_smiles_placeholder_never_links_two_versions(tmp_path: Path) -> None:
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-a", "ai": 400, "smiles": "NS"}, {"name": "N-nitroso-c", "ai": 18, "smiles": "N/A"}])
    _ema(tmp_path, "2026-10-01", [{"name": "N-nitroso-b", "ai": 1500, "smiles": "NS"}, {"name": "N-nitroso-d", "ai": 18, "smiles": "N/A"}])
    assert len({v.cle for v in build_registry(tmp_path, previous=None).values}) == 4


def test_rename_note_keeps_its_tail_with_long_names(tmp_path: Path) -> None:
    long_a = "N-(2-hydroxy-2-phenylethyl)-N-(4-nitrophenethyl)nitrous amide with a very long descriptive tail"
    long_b = "N-(4-aminophenethyl)-N-(2-hydroxy-2-phenylethyl)nitrous amide with a very long descriptive tail"
    _ema(tmp_path, "2026-06-01", [{"name": long_a, "ai": 400, "source": "Mirabegron"}, {"name": long_b, "ai": 400, "source": "Mirabegron"}])
    _ema(tmp_path, "2026-10-01", [{"name": "Mirabegron Nitroso Impurity 12", "ai": 400, "source": "Mirabegron"},
                                  {"name": "N-nitroso-mirabegron EP Impurity B", "ai": 400, "source": "Mirabegron"}])
    notes = [c.note for c in build_registry(tmp_path, previous=None).changes if c.note]
    assert len(notes) == 4
    assert all(n.endswith(": vérifier") and len(n) <= 200 and n.count("«") == n.count("»") for n in notes)


def test_a_synonym_with_its_own_fiche_is_not_shown_as_another_name(tmp_path: Path) -> None:
    # EMA Rev. 13 cites ephedrine as a synonym of pseudoephedrine; FDA lists both: the pseudoephedrine title must not name ephedrine
    _ema(tmp_path, "2026-06-01", [{"name": "N-nitroso-pseudoephedrine", "ai": 1500, "synonym": "N-nitrosoephedrine, N-nitroso-PSE-x"}])
    _fda(tmp_path, "2026-09-24", [("N-nitroso-ephedrine", "1500 ng/day"), ("N-nitroso-pseudoephedrine", "1500 ng/day")])
    ema = next(v for v in build_registry(tmp_path, previous=None).values if v.source == "EMA")
    assert ema.autres_noms == ["N-nitroso-PSE-x"]
