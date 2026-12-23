import json
from pathlib import Path

import pytest

from ingest.baseline import baseline_chunks
from ingest.chunking import split_by_page, split_table_markdown


def test_split_by_page_never_mixes_pages() -> None:
    items = [(1, "a" * 10), (1, "b" * 10), (2, "c" * 10), (2, "d" * 2000)]
    pieces = split_by_page(items, max_chars=100)
    assert pieces[0] == (1, "a" * 10 + "\n\n" + "b" * 10)
    assert all(len(text) <= 100 for _, text in pieces)
    assert [page for page, _ in pieces if "a" in _ or "b" in _] == [1]
    assert {page for page, text in pieces if "c" in text or "d" in text} == {2}


def test_split_table_repeats_header() -> None:
    header = "| Substance | LMR |\n|---|---|"
    rows = "\n".join(f"| sub{i} | 0,0{i} |" for i in range(40))
    parts = split_table_markdown(header + "\n" + rows, max_chars=120)
    assert len(parts) > 1
    assert all(part.startswith(header + "\n") for part in parts)
    assert "| sub39 | 0,039 |" in parts[-1]


def test_split_table_never_exceeds_limit_even_with_huge_row() -> None:
    md = "| A |\n|---|\n| " + "x" * 10_000 + " |\n| court |"
    parts = split_table_markdown(md, max_chars=500)
    assert all(len(part) <= 500 for part in parts)
    assert any("[…]" in part for part in parts)
    assert "| court |" in parts[-1]


def test_baseline_chunks_keep_page_and_size(avis_pdf: Path, entry) -> None:
    chunks = baseline_chunks(avis_pdf, entry, size=200)
    assert {chunk.page for chunk in chunks} == {1, 2}
    assert all(len(chunk.content) <= 200 for chunk in chunks)
    page_one = [chunk.n for chunk in chunks if chunk.page == 1]
    assert page_one == list(range(1, len(page_one) + 1))
    assert any("CONCLUSIONS" in chunk.content and chunk.page == 2 for chunk in chunks)


@pytest.mark.slow
def test_docling_fixture_yields_table_chunk_and_conclusions(avis_pdf: Path, entry, tmp_path: Path) -> None:
    from ingest.docling_extract import docling_chunks, extract_summary, parse_cached
    from ingest.profil import load_profil

    doc = parse_cached(avis_pdf, tmp_path / "cache")
    chunks = docling_chunks(doc, entry)
    tables = [chunk for chunk in chunks if chunk.kind == "table"]
    assert tables and tables[0].page == 1 and "0,05" in tables[0].content
    assert all(chunk.page in (1, 2) for chunk in chunks)
    conclusions = extract_summary(doc, load_profil("anses"))
    assert "inférieure à la DJA" in conclusions
    assert "experts" not in conclusions


@pytest.mark.slow
def test_rebuild_is_identical_and_uses_cache(avis_pdf: Path, tmp_path: Path, monkeypatch) -> None:
    from ingest import docling_extract
    from ingest.cli import main

    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "file,url,title,saisine,published_at,classification\n"
        "avis.pdf,https://example.org/avis.pdf,Avis,2021-SA-0001,2023-01-01,public\n",
        encoding="utf-8",
    )
    args = ["build", "--variant", "docling", "--manifest", str(manifest), "--raw", str(tmp_path),
            "--cache", str(tmp_path / "cache"), "--reports", str(tmp_path / "reports")]
    assert main(args + ["--published", str(tmp_path / "pub1")]) == 0
    monkeypatch.setattr(docling_extract, "_convert", lambda pdf: pytest.fail("re-parsed a cached PDF"))
    assert main(args + ["--published", str(tmp_path / "pub2")]) == 0
    for name in ("corpus.jsonl", "documents.jsonl"):
        assert (tmp_path / "pub1" / "current" / name).read_bytes() == (tmp_path / "pub2" / "current" / name).read_bytes()
    [fiche] = [json.loads(line) for line in (tmp_path / "pub1" / "current" / "documents.jsonl").read_text().splitlines()]
    assert "inférieure à la DJA" in fiche["summary"]


def test_split_table_of_empty_table_yields_nothing() -> None:
    assert split_table_markdown("", max_chars=500) == []
    assert split_table_markdown("  \n ", max_chars=500) == []


def test_split_table_with_huge_header_stays_under_limit() -> None:
    header = "| " + " | ".join(f"Colonne {i}" + " " * 200 for i in range(30)) + " |"
    separator = "|" + "|".join("-" * 210 for _ in range(30)) + "|"
    md = header + "\n" + separator + "\n| a | b |\n| c | d |"
    parts = split_table_markdown(md, max_chars=500)
    assert parts and all(len(part) <= 500 for part in parts)
    assert "| c | d |" in parts[-1]


def test_conclusions_prefer_the_agency_section() -> None:
    from docling_core.types.doc import DocItemLabel, DoclingDocument

    from ingest.docling_extract import extract_summary
    from ingest.profil import load_profil

    doc = DoclingDocument(name="avis")
    for heading, text in [
        ("3. ANALYSE ET CONCLUSIONS DU CES", "Le CES a analysé les données."),
        ("4. CONCLUSIONS ET RECOMMANDATIONS DE L'AGENCE", "L'Agence recommande de baisser la LMR."),
        ("MOTS-CLES", "pesticides"),
    ]:
        doc.add_heading(text=heading, level=1)
        doc.add_text(label=DocItemLabel.TEXT, text=text)
    assert extract_summary(doc, load_profil("anses")) == "L'Agence recommande de baisser la LMR."


def _doc(sections):
    from docling_core.types.doc import DocItemLabel, DoclingDocument

    doc = DoclingDocument(name="doc")
    for heading, text in sections:
        doc.add_heading(text=heading, level=1)
        doc.add_text(label=DocItemLabel.TEXT, text=text)
    return doc


_LOWERCASE = [("Conclusion", "Le projet est rentable."), ("Discussion des risques", "Les coûts peuvent varier.")]


def test_summary_ends_at_next_heading_with_intertitre() -> None:
    from ingest.docling_extract import extract_summary
    from ingest.profil import load_profil

    assert extract_summary(_doc(_LOWERCASE), load_profil("generique")) == "Le projet est rentable."


def test_summary_runs_past_lowercase_heading_with_majuscules() -> None:
    from ingest.docling_extract import extract_summary
    from ingest.profil import load_profil

    assert "coûts" in extract_summary(_doc(_LOWERCASE), load_profil("anses"))


def test_generic_summary_finds_synthese_heading() -> None:
    from ingest.docling_extract import extract_summary
    from ingest.profil import load_profil

    doc = _doc([("Introduction", "Contexte."), ("Synthèse", "Trois points clés."), ("Annexe A", "Tableaux.")])
    assert extract_summary(doc, load_profil("generique")) == "Trois points clés."


class _Result:
    def __init__(self, status, document=None):
        self.status, self.document = status, document


def _success():
    from docling.datamodel.base_models import ConversionStatus
    from docling_core.types.doc import DoclingDocument

    return _Result(ConversionStatus.SUCCESS, DoclingDocument(name="t"))


def test_cache_key_includes_conversion_options(avis_pdf: Path, tmp_path: Path, monkeypatch) -> None:
    from ingest import docling_extract

    calls = []
    monkeypatch.setattr(docling_extract, "_convert", lambda pdf: calls.append(pdf) or _success())
    monkeypatch.setattr(docling_extract, "conversion_fingerprint", lambda: "aaaa")
    docling_extract.parse_cached(avis_pdf, tmp_path / "c")
    docling_extract.parse_cached(avis_pdf, tmp_path / "c")
    monkeypatch.setattr(docling_extract, "conversion_fingerprint", lambda: "bbbb")
    docling_extract.parse_cached(avis_pdf, tmp_path / "c")
    assert len(calls) == 2


def test_partial_conversion_is_not_cached(avis_pdf: Path, tmp_path: Path, monkeypatch) -> None:
    from docling.datamodel.base_models import ConversionStatus

    from ingest import docling_extract

    monkeypatch.setattr(docling_extract, "_convert", lambda pdf: _Result(ConversionStatus.PARTIAL_SUCCESS))
    with pytest.raises(docling_extract.ConversionFailed):
        docling_extract.parse_cached(avis_pdf, tmp_path / "c")
    assert not (tmp_path / "c").exists() or list((tmp_path / "c").iterdir()) == []


def test_interrupted_cache_write_leaves_no_entry(avis_pdf: Path, tmp_path: Path, monkeypatch) -> None:
    from docling_core.types.doc import DoclingDocument

    from ingest import docling_extract

    def broken_save(self, path, *args, **kwargs):
        Path(path).write_text("{tronqu", encoding="utf-8")
        raise OSError("disque plein")

    monkeypatch.setattr(docling_extract, "_convert", lambda pdf: _success())
    monkeypatch.setattr(DoclingDocument, "save_as_json", broken_save)
    with pytest.raises(OSError):
        docling_extract.parse_cached(avis_pdf, tmp_path / "c")
    assert list((tmp_path / "c").glob("*.json")) == []


@pytest.mark.slow
def test_converts_offline_with_local_artifacts(avis_pdf: Path, entry, tmp_path: Path, monkeypatch) -> None:
    import os

    from ingest import docling_extract

    if not os.environ.get("DOCLING_ARTIFACTS_PATH"):
        pytest.skip("lancer après `docling-tools models download -o <dossier>`")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    docling_extract._converter.cache_clear()
    assert docling_extract.docling_chunks(docling_extract.parse_cached(avis_pdf, tmp_path), entry)


def test_every_part_of_a_suspect_table_carries_the_warning(monkeypatch) -> None:
    from docling_core.types.doc import BoundingBox, DocItemLabel, DoclingDocument, ProvenanceItem, Size, TableCell, TableData

    from ingest.contract import TABLE_WARNING, SourceInfo
    from ingest.docling_extract import docling_chunks

    rows = [["Année", "Ventes"]] + [[str(2000 + i), "75,4 81,2" if i == 3 else f"{i},0"] for i in range(400)]
    cells = [TableCell(text=v, start_row_offset_idx=r, end_row_offset_idx=r + 1, start_col_offset_idx=c,
                       end_col_offset_idx=c + 1, column_header=r == 0) for r, row in enumerate(rows) for c, v in enumerate(row)]
    doc = DoclingDocument(name="t")
    doc.add_page(page_no=1, size=Size(width=600, height=800))
    doc.add_table(data=TableData(num_rows=len(rows), num_cols=2, table_cells=cells),
                  prov=ProvenanceItem(page_no=1, bbox=BoundingBox(l=0, t=0, r=1, b=1), charspan=(0, 0)))
    source = SourceInfo(file="a.pdf", title="A", reference="", published_at="2023", classification="public")
    parts = [chunk for chunk in docling_chunks(doc, source) if chunk.kind == "table"]
    assert len(parts) > 1 and all(chunk.warning == TABLE_WARNING for chunk in parts)
    assert all(record.warning == TABLE_WARNING for record in (chunk.to_record() for chunk in parts))


def test_table_mode_defaults_to_accurate(monkeypatch) -> None:
    from ingest import docling_extract

    monkeypatch.delenv("TABLE_MODE", raising=False)
    assert docling_extract._table_mode() == "accurate"  # measured: 65/67 cells vs 53/67 in fast (RESULTS.md)
    monkeypatch.setenv("TABLE_MODE", "fast")
    assert docling_extract._table_mode() == "fast"
