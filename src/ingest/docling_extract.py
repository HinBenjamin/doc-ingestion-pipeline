"""The "after" variant: Docling layout and tables, page-safe chunks, verbatim conclusions."""

import unicodedata
from functools import cache
from pathlib import Path

from docling_core.types.doc import DoclingDocument, SectionHeaderItem, TableItem, TextItem, TitleItem

from ingest.chunking import split_by_page, split_table_markdown
from ingest.contract import Chunk
from ingest.fetch import sha256_file
from ingest.manifest import ManifestEntry

_CONCLUSIONS_MAX = 20_000
_TABLE_MAX = 4_000


@cache
def _converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    # The avis have a text layer: no OCR (its model also fails to load safely under torch>=2.6).
    options = PdfPipelineOptions(do_ocr=False)
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})


def _convert(pdf: Path) -> DoclingDocument:
    return _converter().convert(pdf).document


def parse_cached(pdf: Path, cache_dir: Path) -> DoclingDocument:
    """Parse once per PDF content: the cache key is the file's sha256."""
    cached = cache_dir / f"{sha256_file(pdf)}.json"
    if cached.exists():
        return DoclingDocument.load_from_json(cached)
    doc = _convert(pdf)
    cache_dir.mkdir(parents=True, exist_ok=True)
    doc.save_as_json(cached)
    return doc


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def docling_chunks(doc: DoclingDocument, entry: ManifestEntry, max_chars: int = 1500) -> list[Chunk]:
    # (page, section, kind, last_page, content); consecutive texts are merged per page and section.
    pieces: list[tuple[int, str, str, int | None, str]] = []
    section = ""
    pending: list[tuple[int, str]] = []

    def flush() -> None:
        for page, text in split_by_page(pending, max_chars):
            pieces.append((page, section, "text", None, text))
        pending.clear()

    for item, _level in doc.iterate_items():
        if not getattr(item, "prov", None):
            continue
        if isinstance(item, (SectionHeaderItem, TitleItem)):
            flush()
            section = item.text.strip()[:120]
            pending.append((item.prov[0].page_no, item.text))
        elif isinstance(item, TableItem):
            flush()
            first, last = item.prov[0].page_no, item.prov[-1].page_no
            for part in split_table_markdown(item.export_to_markdown(doc), _TABLE_MAX):
                pieces.append((first, section, "table", last if last != first else None, part))
        elif isinstance(item, TextItem) and item.text.strip():
            pending.append((item.prov[0].page_no, item.text))
    flush()

    chunks: list[Chunk] = []
    counters: dict[int, int] = {}
    for page, sect, kind, last_page, content in pieces:
        counters[page] = counters.get(page, 0) + 1
        chunks.append(Chunk(
            file=entry.file, page=page, n=counters[page], kind=kind, doc_title=entry.title,
            section=sect, content=content, classification=entry.classification,
            updated_at=entry.published_at, last_page=last_page,
        ))
    return chunks


def _ends_conclusions(title: str) -> bool:
    letters = [c for c in title if c.isalpha()]
    all_caps = len(letters) >= 3 and all(c.isupper() for c in letters)
    return all_caps or _fold(title).lstrip("0123456789. ").startswith(_END_MARKERS)


_END_MARKERS = ("annexe", "bibliograph", "mots-cl", "references")


def extract_conclusions(doc: DoclingDocument) -> str:
    """Verbatim text of the agency's conclusions section (else the first "conclusion" one), subheadings
    included, up to the next all-caps title or annex/bibliography; "" if there is none.

    Docling puts every heading at level 1, so levels cannot delimit the section: ANSES avis
    write their main parts in capitals ("4. CONCLUSIONS ...", "MOTS-CLES", "ANNEXES").
    """
    headings = [item.text for item, _ in doc.iterate_items() if isinstance(item, (SectionHeaderItem, TitleItem))]
    candidates = [h for h in headings if "conclusion" in _fold(h)]
    # Reports also hold "Analyse et conclusions du CES/GT": the agency's own section comes first.
    agency = [h for h in candidates if "agence" in _fold(h) or "anses" in _fold(h)]
    start = (agency or candidates or [None])[0]
    parts: list[str] | None = None
    for item, _ in doc.iterate_items():
        is_heading = isinstance(item, (SectionHeaderItem, TitleItem))
        if is_heading and parts is None:
            if item.text == start:
                parts = []
            continue
        if parts is None:
            continue
        if is_heading and _ends_conclusions(item.text):
            break
        if isinstance(item, TextItem) and item.text.strip():
            parts.append(item.text.strip())
    text = "\n\n".join(parts or [])
    return text if len(text) <= _CONCLUSIONS_MAX else text[: _CONCLUSIONS_MAX - 1] + "…"
