import json
from pathlib import Path

from ingest.cli import main
from ingest.contract import Chunk
from ingest.quality import DocStats, check


def _chunk(content: str = "Texte.", kind: str = "text", page: int = 1, last_page: int | None = None) -> Chunk:
    return Chunk(
        file="avis.pdf", page=page, n=1, kind=kind, doc_title="Avis", section="",
        content=content, classification="public", updated_at="2023", last_page=last_page,
    )


def _stats(**overrides) -> DocStats:
    values = dict(file="avis.pdf", pages=1, chunks=1, chars=2000, conclusions=500)
    values.update(overrides)
    return DocStats(**values)


def test_empty_chunk_rejects_the_document() -> None:
    report = check([_chunk("   ")], [_stats()])
    assert any("vide" in message for message in report.rejected["avis.pdf"]) and report.blocking == []


def test_ragged_table_rejects_the_document() -> None:
    table = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 |"
    report = check([_chunk(table, kind="table")], [_stats()])
    assert any("colonnes" in message for message in report.rejected["avis.pdf"])


def test_truncated_table_row_is_not_ragged() -> None:
    table = "| A | B |\n|---|---|\n| 1 | très long […]"
    assert check([_chunk(table, kind="table")], [_stats()]).rejected == {}


def test_multi_page_table_is_warning() -> None:
    table = "| A |\n|---|\n| 1 |"
    report = check([_chunk(table, kind="table", last_page=2)], [_stats(pages=2)])
    assert report.blocking == []
    assert any("plusieurs pages" in message for message in report.warnings)


def test_missing_conclusions_is_warning() -> None:
    report = check([_chunk()], [_stats(conclusions=0)])
    assert report.blocking == []
    assert any("conclusions" in message for message in report.warnings)


def test_corrupt_pdf_recorded_others_processed(avis_pdf: Path, tmp_path: Path) -> None:
    (tmp_path / "casse.pdf").write_bytes(b"%PDF-1.4 ceci n'est pas un PDF")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "file,url,title,saisine,published_at,classification\n"
        "avis.pdf,https://example.org/a.pdf,Avis,,2023,public\n"
        "casse.pdf,https://example.org/c.pdf,Cassé,,2023,public\n",
        encoding="utf-8",
    )
    code = main(["build", "--variant", "baseline", "--manifest", str(manifest), "--raw", str(tmp_path),
                 "--published", str(tmp_path / "pub"), "--reports", str(tmp_path / "reports")])
    assert code == 0  # the broken PDF is set aside, the others are published
    [report_file] = (tmp_path / "reports").glob("ingest-*-baseline.json")
    report = json.loads(report_file.read_text())
    stats = {doc["file"]: doc for doc in report["docs"]}
    assert stats["casse.pdf"]["error"] and list(report["rejected"]) == ["casse.pdf"]
    assert stats["avis.pdf"]["chunks"] > 0 and not stats["avis.pdf"]["error"]
    published = (tmp_path / "pub" / "current" / "corpus.jsonl").read_text()
    assert "avis.pdf" in published and "casse.pdf" not in published


def test_merged_numbers_in_single_value_column_is_suspect() -> None:
    from ingest.quality import table_suspect

    md = "| Année | Ventes (t) |\n|---|---|\n| 2019 | 70,1 |\n| 2020 | 75,4 81,2 |\n| 2021 | 80,0 |"
    assert table_suspect(md)


def test_half_empty_row_is_suspect() -> None:
    from ingest.quality import table_suspect

    assert table_suspect("| a | b | c | d |\n|---|---|---|---|\n| x |  |  |  |\n| 1 | 2 | 3 | 4 |")


def test_clean_table_is_not_suspect() -> None:
    from ingest.quality import table_suspect

    assert not table_suspect("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |")
