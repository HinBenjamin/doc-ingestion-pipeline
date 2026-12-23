"""The "after" variant: Docling layout and tables, page-safe chunks, verbatim summary section."""

import hashlib
import os
import unicodedata
from functools import cache
from importlib.metadata import version
from pathlib import Path

from docling_core.types.doc import DoclingDocument, SectionHeaderItem, TableItem, TextItem, TitleItem

from ingest.chunking import split_by_page, split_table_markdown
from ingest.contract import TABLE_WARNING, Chunk, SourceInfo
from ingest.fetch import sha256_file
from ingest.manifest import ManifestEntry
from ingest.profil import Profil
from ingest.quality import table_suspect

_SUMMARY_MAX = 20_000
_TABLE_MAX = 4_000


class ConversionFailed(Exception):
    """Docling did not fully convert a PDF: nothing is cached, the document is set aside."""


def _table_mode() -> str:
    mode = (os.getenv("TABLE_MODE") or "accurate").strip().lower()
    if mode not in ("fast", "accurate"):
        raise ValueError(f"TABLE_MODE must be fast or accurate, not {mode!r}")
    return mode


def conversion_fingerprint() -> str:
    """Part of the cache key: a new Docling version or option re-converts."""
    settings = f"{version('docling')}|do_ocr=False|table_mode={_table_mode()}"
    return hashlib.sha256(settings.encode()).hexdigest()[:12]


@cache
def _converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    # The avis have a text layer: no OCR (its model also fails to load safely under torch>=2.6).
    artifacts = (os.getenv("DOCLING_ARTIFACTS_PATH") or "").strip() or None
    options = PdfPipelineOptions(do_ocr=False, artifacts_path=artifacts)
    options.table_structure_options.mode = (
        TableFormerMode.ACCURATE if _table_mode() == "accurate" else TableFormerMode.FAST
    )
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})


def _convert(pdf: Path):
    return _converter().convert(pdf, raises_on_error=False)


def parse_cached(pdf: Path, cache_dir: Path) -> DoclingDocument:
    """Parse once per PDF content and conversion settings; only full successes are cached."""
    from docling.datamodel.base_models import ConversionStatus

    cached = cache_dir / f"{sha256_file(pdf)}-{conversion_fingerprint()}.json"
    if cached.exists():
        return DoclingDocument.load_from_json(cached)
    result = _convert(pdf)
    if result.status != ConversionStatus.SUCCESS:
        raise ConversionFailed(f"{pdf.name}: conversion {result.status.value}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    partial = cached.with_name(cached.name + ".tmp")
    try:
        result.document.save_as_json(partial)
        os.replace(partial, cached)  # an interrupted night never leaves a corrupt entry
    finally:
        partial.unlink(missing_ok=True)
    return result.document


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def docling_chunks(doc: DoclingDocument, entry: SourceInfo | ManifestEntry, max_chars: int = 1500) -> list[Chunk]:
    # (page, section, kind, last_page, content, warning); consecutive texts are merged per page and section.
    pieces: list[tuple[int, str, str, int | None, str, str | None]] = []
    section = ""
    pending: list[tuple[int, str]] = []

    def flush() -> None:
        for page, text in split_by_page(pending, max_chars):
            pieces.append((page, section, "text", None, text, None))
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
            markdown = item.export_to_markdown(doc)
            warning = TABLE_WARNING if table_suspect(markdown) else None  # judged on the whole table
            for part in split_table_markdown(markdown, _TABLE_MAX):
                pieces.append((first, section, "table", last if last != first else None, part, warning))
        elif isinstance(item, TextItem) and item.text.strip():
            pending.append((item.prov[0].page_no, item.text))
    flush()

    chunks: list[Chunk] = []
    counters: dict[int, int] = {}
    for page, sect, kind, last_page, content, warning in pieces:
        counters[page] = counters.get(page, 0) + 1
        chunks.append(Chunk(
            file=entry.file, page=page, n=counters[page], kind=kind, doc_title=entry.title,
            section=sect, content=content, classification=entry.classification,
            updated_at=entry.published_at, last_page=last_page, warning=warning,
        ))
    return chunks


def _ends_summary(title: str, rule: str) -> bool:
    """"intertitre": any next heading ends it; "majuscules" (Anses): an all-caps heading or an annex one."""
    if rule == "intertitre":
        return True
    letters = [c for c in title if c.isalpha()]
    all_caps = len(letters) >= 3 and all(c.isupper() for c in letters)
    return all_caps or _fold(title).lstrip("0123456789. ").startswith(_END_MARKERS)


_END_MARKERS = ("annexe", "bibliograph", "mots-cl", "references")


def extract_summary(doc: DoclingDocument, profil: Profil) -> str:
    """Verbatim text of the summary section: the first heading holding a word of resume_titres, preferring
    one that also holds a word of resume_prefere; up to the end rule (resume_fin); "" if there is none.

    Docling puts every heading at level 1, so levels cannot delimit the section: Anses avis
    write their main parts in capitals ("4. CONCLUSIONS ...", "MOTS-CLES", "ANNEXES").
    """
    headings = [item.text for item, _ in doc.iterate_items() if isinstance(item, (SectionHeaderItem, TitleItem))]
    candidates = [h for h in headings if any(word in _fold(h) for word in profil.resume_titres)]
    # Anses reports also hold "Analyse et conclusions du CES/GT": the agency's own section comes first.
    preferred = [h for h in candidates if any(word in _fold(h) for word in profil.resume_prefere)]
    start = (preferred or candidates or [None])[0]
    parts: list[str] | None = None
    for item, _ in doc.iterate_items():
        is_heading = isinstance(item, (SectionHeaderItem, TitleItem))
        if is_heading and parts is None:
            if item.text == start:
                parts = []
            continue
        if parts is None:
            continue
        if is_heading and _ends_summary(item.text, profil.resume_fin):
            break
        if isinstance(item, TextItem) and item.text.strip():
            parts.append(item.text.strip())
    text = "\n\n".join(parts or [])
    return text if len(text) <= _SUMMARY_MAX else text[: _SUMMARY_MAX - 1] + "…"
