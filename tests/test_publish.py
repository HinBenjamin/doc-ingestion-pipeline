import json
from pathlib import Path

import pytest
from docling.datamodel.base_models import ConversionStatus
from docling_core.types.doc import BoundingBox, DocItemLabel, DoclingDocument, ProvenanceItem, Size

from ingest import docling_extract
from ingest.cli import main
from ingest.contract import CorpusRecord, DocumentRecord
from ingest.publish import release, run_lock
from conftest import make_sc_version as _sc


class _Result:
    def __init__(self, status, document=None):
        self.status, self.document = status, document


def _doc(name: str) -> DoclingDocument:
    doc = DoclingDocument(name=name)
    doc.add_page(page_no=1, size=Size(width=600, height=800))
    for text in ("Maisons-Alfort, le 17 novembre 2023", f"Texte de {name} sur le glyphosate."):
        doc.add_text(label=DocItemLabel.TEXT, text=text,
                     prov=ProvenanceItem(page_no=1, bbox=BoundingBox(l=0, t=0, r=1, b=1), charspan=(0, len(text))))
    return doc


@pytest.fixture
def conversions(monkeypatch) -> list[str]:
    """Fake Docling: '<x>casse<y>.pdf' fails, every other PDF converts; returns the names converted."""
    calls: list[str] = []

    def fake(pdf: Path):
        calls.append(pdf.name)
        if "casse" in pdf.name:
            return _Result(ConversionStatus.FAILURE)
        return _Result(ConversionStatus.SUCCESS, _doc(pdf.stem))

    monkeypatch.setattr(docling_extract, "_convert", fake)
    return calls


def _put(inbox: Path, level: str, name: str) -> Path:
    path = inbox / level / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-1.4 " + name.encode())
    return path


def _build(inbox: Path, root: Path, tmp_path: Path) -> int:
    return main(["build", "--inbox", str(inbox), "--published", str(root),
                 "--cache", str(tmp_path / "cache"), "--reports", str(tmp_path / "reports")])


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _record(n: int) -> CorpusRecord:
    return CorpusRecord(doc_id=f"a-p1-c{n}", title="A", classification="public", content="x",
                        source="a.pdf#page=1", updated_at="2023")


def test_release_switches_current_atomically(tmp_path: Path) -> None:
    pdf = _put(tmp_path / "in", "public", "a.pdf")
    first = release(tmp_path / "pub", [_record(1)], [], {"a.pdf": pdf}, stamp="20261219-020000")
    second = release(tmp_path / "pub", [_record(2)], [], {"a.pdf": pdf}, stamp="20261220-020000")
    current = tmp_path / "pub" / "current"
    assert current.is_symlink() and current.resolve() == second.resolve()
    assert first.exists() and (current / "pdf" / "a.pdf").read_bytes() == pdf.read_bytes()
    assert _jsonl(current / "corpus.jsonl")[0]["doc_id"] == "a-p1-c2"


def test_keeps_only_three_releases(tmp_path: Path) -> None:
    for day in range(10, 15):
        release(tmp_path / "pub", [_record(day)], [], {}, stamp=f"202612{day}-020000")
    assert sorted(p.name for p in (tmp_path / "pub" / "releases").iterdir()) == [
        "20261212-020000", "20261213-020000", "20261214-020000"
    ]


def test_one_broken_pdf_is_rejected_and_others_published(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    for name in ("a.pdf", "b.pdf", "casse.pdf"):
        _put(inbox, "public", name)
    assert _build(inbox, root, tmp_path) == 0
    status = json.loads((root / "status.json").read_text(encoding="utf-8"))
    assert status["published"] is True and status["documents"] == 2
    assert [r["file"] for r in status["rejected"]] == ["casse.pdf"]
    assert not (root / "current" / "pdf" / "casse.pdf").exists()
    assert {d["file"] for d in _jsonl(root / "current" / "documents.jsonl")} == {"a.pdf", "b.pdf"}


def test_nothing_published_when_all_rejected_keeps_previous_release(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "public", "a.pdf")
    assert _build(inbox, root, tmp_path) == 0
    before = (root / "current").resolve()
    (inbox / "public" / "a.pdf").unlink()
    _put(inbox, "public", "casse.pdf")
    assert _build(inbox, root, tmp_path) == 1
    assert (root / "current").resolve() == before
    status = json.loads((root / "status.json").read_text(encoding="utf-8"))
    assert status["published"] is False and status["rejected"][0]["file"] == "casse.pdf"


def test_duplicate_name_across_levels_publishes_nothing(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "public", "a.pdf")
    _put(inbox, "interne", "a.pdf")
    assert _build(inbox, root, tmp_path) == 1
    assert not (root / "current").exists()


def test_moved_pdf_changes_level_without_reconverting(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    moved = _put(inbox, "interne", "a.pdf")
    assert _build(inbox, root, tmp_path) == 0
    (inbox / "public").mkdir(exist_ok=True)
    moved.rename(inbox / "public" / "a.pdf")
    assert _build(inbox, root, tmp_path) == 0
    assert conversions == ["a.pdf"]
    assert {r["classification"] for r in _jsonl(root / "current" / "corpus.jsonl")} == {"public"}
    assert _jsonl(root / "current" / "documents.jsonl")[0]["classification"] == "public"


def test_removed_pdf_disappears_from_next_release(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "public", "a.pdf")
    _put(inbox, "public", "b.pdf")
    assert _build(inbox, root, tmp_path) == 0
    (inbox / "public" / "b.pdf").unlink()
    assert _build(inbox, root, tmp_path) == 0
    current = root / "current"
    assert all(not r["source"].startswith("b.pdf") for r in _jsonl(current / "corpus.jsonl"))
    assert [d["file"] for d in _jsonl(current / "documents.jsonl")] == ["a.pdf"]
    assert not (current / "pdf" / "b.pdf").exists()


def test_second_concurrent_run_exits_without_publishing(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "public", "a.pdf")
    with run_lock(root):
        assert _build(inbox, root, tmp_path) == 2
    assert not (root / "current").exists() and conversions == []


def test_metadata_read_from_pdf_reaches_the_fiche(tmp_path: Path, conversions) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "admin", "a.pdf")
    assert _build(inbox, root, tmp_path) == 0
    [fiche] = _jsonl(root / "current" / "documents.jsonl")
    assert DocumentRecord(**fiche).published_at == "2023-11-17" and fiche["classification"] == "admin"


def _status(root: Path) -> dict:
    return json.loads((root / "status.json").read_text(encoding="utf-8"))


def test_ignored_pdf_is_counted_as_not_integrated(tmp_path: Path, conversions) -> None:
    _put(tmp_path / "in", "public", "a.pdf")
    _put(tmp_path / "in", "public/2024", "b.pdf")
    assert _build(tmp_path / "in", tmp_path / "pub", tmp_path) == 0
    assert [item["file"] for item in _status(tmp_path / "pub")["rejected"]] == ["public/2024/b.pdf"]


def test_published_pdf_is_readable_by_the_api(tmp_path: Path) -> None:
    pdf = _put(tmp_path / "in", "interne", "a.pdf")
    pdf.chmod(0o600)  # the share restricts interne/: the API runs under another uid
    final = release(tmp_path / "pub", [_record(1)], [], {"a.pdf": pdf}, stamp="20261219-020000")
    assert (final / "pdf" / "a.pdf").stat().st_mode & 0o777 == 0o644


def test_unexpected_failure_marks_status_failed(tmp_path: Path, conversions, monkeypatch) -> None:
    import ingest.cli

    def full_disk(*args, **kwargs):
        raise OSError("plus de place sur le disque")

    _put(tmp_path / "in", "public", "a.pdf")
    monkeypatch.setattr(ingest.cli, "release", full_disk)
    assert _build(tmp_path / "in", tmp_path / "pub", tmp_path) == 2
    status = _status(tmp_path / "pub")
    assert status["published"] is False and "plus de place" in status["error"]


def test_rejected_files_carry_their_level(tmp_path: Path, conversions) -> None:
    # The router shows a rejected name only to roles allowed to read its folder; unknown folder = admin.
    _put(tmp_path / "in", "public", "a.pdf")
    _put(tmp_path / "in", "interne", "casse.pdf")
    _put(tmp_path / "in", "public/2024", "b.pdf")
    _put(tmp_path / "in", ".", "racine.pdf")
    assert _build(tmp_path / "in", tmp_path / "pub", tmp_path) == 0
    assert {item["file"]: item["level"] for item in _status(tmp_path / "pub")["rejected"]} == {
        "casse.pdf": "interne", "public/2024/b.pdf": "public", "racine.pdf": "admin",
    }


def test_inbox_with_only_lists_publishes_values_and_empty_corpus(tmp_path: Path, conversions) -> None:
    inbox = tmp_path / "inbox"
    _sc(inbox, "2026-03-11", [("N-nitroso-a", "100")])
    assert _build(inbox, tmp_path / "pub", tmp_path) == 0
    current = tmp_path / "pub" / "current"
    assert _jsonl(current / "corpus.jsonl") == []
    assert len(_jsonl(current / "valeurs.jsonl")) == 1
    assert _jsonl(current / "changements.jsonl") == []


def test_all_pdfs_rejected_still_blocks_even_with_lists(tmp_path: Path, conversions) -> None:
    inbox = tmp_path / "inbox"
    _put(inbox, "public", "casse.pdf")
    _sc(inbox, "2026-03-11", [("N-nitroso-a", "100")])
    assert _build(inbox, tmp_path / "pub", tmp_path) == 1
    assert not (tmp_path / "pub" / "current").exists()


def test_unreadable_list_is_reported_in_status(tmp_path: Path, conversions) -> None:
    inbox = tmp_path / "inbox"
    _put(inbox, "public", "a.pdf")
    (inbox / "listes/fda").mkdir(parents=True)
    (inbox / "listes/fda/fda.html").write_text("x")
    _build(inbox, tmp_path / "pub", tmp_path)
    status = json.loads((tmp_path / "pub" / "status.json").read_text(encoding="utf-8"))
    assert status["rejected_lists"] == [{"file": "listes/fda/fda.html",
                                         "reason": "mis de côté : le nom doit commencer par la date de la version (AAAA-MM-JJ)"}]


def test_second_night_marks_newly_deposited_version_as_new(tmp_path: Path, conversions) -> None:
    inbox, pub = tmp_path / "inbox", tmp_path / "pub"
    _sc(inbox, "2026-01-10", [("N-nitroso-a", "100")])
    _build(inbox, pub, tmp_path)
    _sc(inbox, "2026-03-11", [("N-nitroso-a", "400")])
    _build(inbox, pub, tmp_path)
    assert [(c["genre"], c["nouveau"]) for c in _jsonl(pub / "current" / "changements.jsonl")] == [("valeur", True)]


def test_invalid_profile_stops_the_run_and_shows_failure(tmp_path: Path, conversions, monkeypatch) -> None:
    inbox, root = tmp_path / "inbox", tmp_path / "pub"
    _put(inbox, "public", "a.pdf")
    monkeypatch.setenv("PROFIL", "inconnu")
    assert _build(inbox, root, tmp_path) == 2
    status = json.loads((root / "status.json").read_text(encoding="utf-8"))
    assert status["published"] is False and "profil inconnu" in status["error"]
    assert not (root / "current").exists()
