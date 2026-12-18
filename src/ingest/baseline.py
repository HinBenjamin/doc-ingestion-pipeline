"""The "before" variant: plain pypdf text, page by page, cut every ``size`` chars."""

from pathlib import Path

from pypdf import PdfReader

from ingest.chunking import pieces
from ingest.contract import Chunk, SourceInfo
from ingest.manifest import ManifestEntry


def baseline_chunks(pdf: Path, entry: SourceInfo | ManifestEntry, size: int = 1500) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page_no, page in enumerate(PdfReader(pdf).pages, start=1):
        for n, text in enumerate(pieces(page.extract_text() or "", size), start=1):
            chunks.append(Chunk(
                file=entry.file, page=page_no, n=n, kind="text", doc_title=entry.title,
                section="", content=text, classification=entry.classification,
                updated_at=entry.published_at,
            ))
    return chunks
