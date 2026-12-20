import pytest
from pydantic import ValidationError

from ingest.contract import Chunk, CorpusRecord, DocumentRecord, slugify


def _chunk(**overrides) -> Chunk:
    values = dict(
        file="avis.pdf",
        page=12,
        n=3,
        kind="text",
        doc_title="Avis relatif aux résidus",
        section="Conclusions",
        content="Texte.",
        classification="public",
        updated_at="2023-05-01",
    )
    values.update(overrides)
    return Chunk(**values)


def test_slugify_strips_accents_and_extension() -> None:
    assert slugify("Avis ANSES 2023-SA-0045 Résidus.pdf") == "avis-anses-2023-sa-0045-residus"


def test_doc_id_fits_64_chars_with_long_slug() -> None:
    chunk = _chunk(file="a" * 120 + ".pdf")
    assert len(chunk.doc_id) <= 64
    assert chunk.doc_id.endswith("-p12-c3")


def test_long_names_with_same_prefix_get_distinct_doc_ids() -> None:
    first = _chunk(file="a" * 120 + "1.pdf")
    second = _chunk(file="a" * 120 + "2.pdf")
    assert first.doc_id != second.doc_id


def test_doc_id_and_source_format() -> None:
    chunk = _chunk()
    assert chunk.doc_id == "avis-p12-c3"
    assert chunk.source == "avis.pdf#page=12"


def test_record_title_joins_document_and_section() -> None:
    assert _chunk().to_record().title == "Avis relatif aux résidus — Conclusions"


def test_title_truncated_to_200() -> None:
    assert len(_chunk(doc_title="T" * 300).to_record().title) <= 200


def test_record_rejects_content_over_10000() -> None:
    with pytest.raises(ValidationError):
        _chunk(content="x" * 10_001).to_record()


@pytest.mark.parametrize("file", ["a/b.pdf", "a\\b.pdf", "..", "."])
def test_document_record_rejects_path_in_file(file: str) -> None:
    with pytest.raises(ValidationError):
        DocumentRecord(file=file, title="t", published_at="2023", classification="public")


def test_corpus_record_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        CorpusRecord(
            doc_id="a", title="t", classification="public", content="c",
            source="a.pdf#page=1", updated_at="2023", extra="x",
        )


def test_record_warning_defaults_to_none() -> None:
    from ingest.contract import CorpusRecord

    record = CorpusRecord(doc_id="a-p1-c1", title="A", classification="public", content="x",
                          source="a.pdf#page=1", updated_at="2023")
    assert record.model_dump()["warning"] is None


_VALUE = dict(
    substance="N-nitrosodimethylamine", cle="cas:62-75-9", type="AI", valeur="96", unite="ng/day",
    source="SC", version="2026-03-11", fichier="2026-03-11-appendix-1.xlsx", classification="public",
    etat="tableau_officiel", extrait="N-nitrosodimethylamine (NDMA) | 62-75-9 | 96",
)


def test_value_record_rejects_unknown_state_and_bad_version() -> None:
    from ingest.contract import ValueRecord

    assert ValueRecord(**_VALUE).valeur == "96"
    with pytest.raises(ValidationError):
        ValueRecord(**{**_VALUE, "etat": "peut-etre"})
    with pytest.raises(ValidationError):
        ValueRecord(**{**_VALUE, "version": "24/09/2026"})


def test_change_note_is_optional_and_bounded() -> None:
    from ingest.contract import ChangeRecord

    fields = dict(cle="nom:x", substance="x", source="EMA", version="2026-10-01", version_avant="2026-06-01",
                  genre="retrait", classification="public", fichier="2026-10-01-ema.xlsx", nouveau=False)
    assert ChangeRecord(**fields).note == ""
    with pytest.raises(ValidationError):
        ChangeRecord(**fields, note="x" * 201)
