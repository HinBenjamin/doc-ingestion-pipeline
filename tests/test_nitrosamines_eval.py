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
