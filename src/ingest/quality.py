"""Ingestion quality gate: a defective document is rejected (set aside), global defects stop the
publication, warnings are reported."""

from dataclasses import dataclass, field

from ingest.chunking import TRUNCATED
from ingest.contract import Chunk

_CONTENT_MAX = 10_000
_MIN_CHARS_PER_PAGE = 300  # below this the text layer is probably missing or broken


@dataclass
class DocStats:
    file: str
    pages: int = 0
    chunks: int = 0
    chars: int = 0
    conclusions: int | None = None  # None: not extracted by this variant
    error: str = ""


@dataclass
class QualityReport:
    docs: list[DocStats]
    blocking: list[str] = field(default_factory=list)  # global: nothing is published
    rejected: dict[str, list[str]] = field(default_factory=dict)  # file -> reasons: that file is set aside
    warnings: list[str] = field(default_factory=list)


def _ragged_rows(markdown: str) -> int:
    rows = [row for row in markdown.splitlines() if row.startswith("|") and not row.endswith(TRUNCATED)]
    if not rows:
        return 0
    width = rows[0].count("|")
    return sum(row.count("|") != width for row in rows[1:])


def check(chunks: list[Chunk], docs: list[DocStats]) -> QualityReport:
    report = QualityReport(docs=docs)
    pages_with_chunks: dict[str, set[int]] = {}
    for chunk in chunks:
        pages_with_chunks.setdefault(chunk.file, set()).add(chunk.page)
        if not chunk.content.strip():
            report.rejected.setdefault(chunk.file, []).append(f"{chunk.doc_id} : morceau vide")
        elif len(chunk.content) > _CONTENT_MAX:
            report.rejected.setdefault(chunk.file, []).append(f"{chunk.doc_id} : morceau de {len(chunk.content)} caractères")
        if chunk.page < 1:
            report.rejected.setdefault(chunk.file, []).append(f"{chunk.doc_id} : morceau sans page")
        if chunk.kind == "table":
            if ragged := _ragged_rows(chunk.content):
                report.rejected.setdefault(chunk.file, []).append(f"{chunk.doc_id} : {ragged} ligne(s) de tableau dont le nombre de colonnes diffère de l'en-tête")
            if chunk.last_page:
                report.warnings.append(f"{chunk.doc_id} : tableau sur plusieurs pages ({chunk.page}–{chunk.last_page})")
    for doc in docs:
        if doc.error:
            report.rejected.setdefault(doc.file, []).append(f"document en échec ({doc.error})")
            continue
        missing = sorted(set(range(1, doc.pages + 1)) - pages_with_chunks.get(doc.file, set()))
        if missing:
            shown = ", ".join(map(str, missing[:10])) + (" …" if len(missing) > 10 else "")
            report.warnings.append(f"{doc.file} : {len(missing)} page(s) sans morceau ({shown})")
        if doc.pages and doc.chars / doc.pages < _MIN_CHARS_PER_PAGE:
            report.warnings.append(f"{doc.file} : extraction courte ({doc.chars // doc.pages} caractères par page)")
        if doc.conclusions == 0:
            report.warnings.append(f"{doc.file} : conclusions introuvables")
    return report
