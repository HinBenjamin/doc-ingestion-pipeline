import json
import sys
from pathlib import Path

from conftest import make_sc_version
from ingest.reader_fda import FdaRevision

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from nitrosamines_eval import main, revisions_found  # noqa: E402


def test_revision_found_only_if_change_on_same_name_between_versions() -> None:
    found, missed = revisions_found([FdaRevision("30", "N-nitroso-foo", "Added", "2026-09-24")],
                                    changes=[("FDA", "nnitrosofoo", "2026-09-24")], first="2026-03-19", last="2026-09-24")
    assert (found, missed) == (1, [])


def test_revision_without_matching_change_is_missed() -> None:
    revision = FdaRevision("30", "N-nitroso-foo", "Added", "2026-09-24")
    assert revisions_found([revision], [("FDA", "nnitrosobar", "2026-09-24")], "2026-03-19", "2026-09-24") == (0, [revision])


def test_revision_outside_deposited_range_is_not_counted() -> None:
    assert revisions_found([FdaRevision("3", "N-nitroso-x", "Added", "2024-01-01")], [], "2026-03-19", "2026-09-24") == (0, [])


def test_revision_on_multiple_substances_is_not_counted() -> None:
    footnotes = FdaRevision("30", "Multiple", "Added footnotes to tables 1 and 2.", "2026-09-24")
    assert revisions_found([footnotes], [], "2026-03-19", "2026-09-24") == (0, [])


def _key(tmp_path: Path, lines: list[dict]) -> Path:
    path = tmp_path / "key.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return path


def test_key_with_right_values_and_pairs_passes(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    make_sc_version(inbox, "2026-01-10", [("N-nitroso-a", "100", "1-1-1"), ("N-nitroso-b", "26.5")])
    key = _key(tmp_path, [{"source": "SC", "version": "2026-01-10", "substance": "N-nitroso-a", "valeur": "100", "unite": "ng/day"},
                          {"differentes": ["N-nitroso-a", "N-nitroso-b"]}])
    assert main(["--inbox", str(inbox), "--key", str(key)]) == 0


def test_wrong_figure_fails(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    make_sc_version(inbox, "2026-01-10", [("N-nitroso-a", "100")])
    key = _key(tmp_path, [{"source": "SC", "version": "2026-01-10", "substance": "N-nitroso-a", "valeur": "18", "unite": "ng/day"}])
    assert main(["--inbox", str(inbox), "--key", str(key)]) == 1


from conftest import make_ema_version  # noqa: E402

EMA_KEY = {"source": "EMA", "version": "2026-10-01", "substance": "N-nitroso-a", "valeur": "1500", "unite": "ng/day"}


def test_ema_marked_rows_are_announced(tmp_path: Path, capsys) -> None:
    inbox = tmp_path / "inbox"
    make_ema_version(inbox, "2026-06-01", [{"name": "N-nitroso-a", "ai": 400}])
    make_ema_version(inbox, "2026-10-01", [{"name": "N-nitroso-a", "ai": 1500, "pub": "01 July 2023 (update)"},
                                           {"name": "N-nitroso-b", "ai": 400, "pub": "01 October 2026 (new)"}])
    assert main(["--inbox", str(inbox), "--key", str(_key(tmp_path, [EMA_KEY]))]) == 0
    out = capsys.readouterr().out
    assert "Changements annoncés retrouvés : 2/2" in out and "à relire un par un (cible : 0 signalé à tort) : 0" in out


def test_ema_new_row_linked_by_key_counts_as_linked_rename(tmp_path: Path, capsys) -> None:
    inbox = tmp_path / "inbox"
    make_ema_version(inbox, "2026-06-01", [{"name": "N-nitroso-a", "ai": 1500, "smiles": "CN(C)N=O"}])
    make_ema_version(inbox, "2026-10-01", [{"name": "N-nitroso-a-renamed", "ai": 1500, "smiles": "CN(C)N=O",
                                            "pub": "01 October 2026 (new)"}])
    key = dict(EMA_KEY, substance="N-nitroso-a-renamed")
    assert main(["--inbox", str(inbox), "--key", str(_key(tmp_path, [key]))]) == 0
    out = capsys.readouterr().out
    assert "Changements annoncés retrouvés : 1/1" in out and "  renommage relié : EMA 2026-10-01 : N-nitroso-a-renamed" in out


def test_unexplained_changes_show_their_rename_note(tmp_path: Path, capsys) -> None:
    inbox = tmp_path / "inbox"
    make_ema_version(inbox, "2026-06-01", [{"name": "N-deshydroxyethyl-N-nitroso dasatinib", "ai": 400, "source": "Dasatinib"}])
    make_ema_version(inbox, "2026-10-01", [{"name": "N-nitroso-N-deshydroxyethyl-dasatinib", "ai": 400, "source": "Dasatinib"}])
    key = dict(EMA_KEY, substance="N-nitroso-N-deshydroxyethyl-dasatinib", valeur="400")
    main(["--inbox", str(inbox), "--key", str(_key(tmp_path, [key]))])
    out = capsys.readouterr().out
    assert ": 2, dont 2 avec l'avertissement « peut-être un renommage »" in out
    assert "    peut-être renommée en « N-nitroso-N-deshydroxyethyl-dasatinib »" in out


def test_a_name_with_its_own_rows_is_measured_by_them_not_by_a_synonym(tmp_path: Path, capsys) -> None:
    # EMA Rev. 13 cites ephedrine as a synonym of pseudoephedrine; the registry keeps the two apart (FDA has two rows)
    inbox = tmp_path / "inbox"
    make_ema_version(inbox, "2026-06-01", [{"name": "N-nitroso-pseudoephedrine", "ai": 1500, "synonym": "N-nitrosoephedrine"},
                                           {"name": "N-nitrosoephedrine", "ai": 1500}])
    make_sc_version(inbox, "2026-01-10", [("N-nitroso-pseudoephedrine", "1500"), ("N-nitrosoephedrine", "1500")])
    key = _key(tmp_path, [dict(EMA_KEY, version="2026-06-01", substance="N-nitrosoephedrine"),
                          {"differentes": ["N-nitroso-pseudoephedrine", "N-nitrosoephedrine"]}])
    main(["--inbox", str(inbox), "--key", str(key)])
    assert "Clé : nitrosamines différentes fusionnées : 0 (cible 0)" in capsys.readouterr().out
