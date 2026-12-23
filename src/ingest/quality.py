"""Ingestion quality gate: a defective document is rejected (set aside), global defects stop the
publication, warnings are reported."""

import re
from dataclasses import dataclass, field

from ingest.chunking import TRUNCATED
from ingest.contract import Chunk
from ingest.profil import Profil, load_profil

_CONTENT_MAX = 10_000
_MIN_CHARS_PER_PAGE = 300  # below this the text layer is probably missing or broken


@dataclass
class DocStats:
    file: str
    pages: int = 0
    chunks: int = 0
    chars: int = 0
    summary: int | None = None  # None: not extracted by this variant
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


_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?%?")


def _numbers(cell: str) -> int:
    return sum(bool(_NUMBER.fullmatch(token)) for token in cell.split())


def _only_numbers(cell: str) -> bool:
    return bool(cell.split()) and all(_NUMBER.fullmatch(token) for token in cell.split())


def table_suspect(markdown: str) -> bool:
    """A table Docling probably got wrong: a row whose values all fell into its first cell, or two
    numbers merged in a column of single numbers, or the label column moved to the end. shortcut: heuristic tuned on the 5 « reglage »
    tables of eval/tables.jsonl; retune on new failures."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in markdown.splitlines()
        if line.strip().startswith("|") and not re.fullmatch(r"\|?(\s*:?-{3,}:?\s*\|)+\s*", line.strip())
    ]
    header, data = (rows[0], rows[1:]) if rows else ([], [])
    if data and len(header) > 2 and not _only_numbers(header[0]) and _only_numbers(header[-1]):
        # « Substance | 2008 … 2020 » above rows « - | 777 … | Benzovindiflupyr »: the label column moved
        if all(row and (_only_numbers(row[0]) or row[0] in ("-", "")) and row[-1] and not _only_numbers(row[-1])
               for row in data):
            return True
    for row in data:
        rest = row[1:]
        if len(rest) >= 2 and _numbers(row[0]) >= 2 and sum(not cell for cell in rest) * 2 > len(rest):
            return True
    width = max((len(row) for row in data), default=0)
    for col in range(1, width):
        cells = [row[col] for row in data if col < len(row) and row[col]]
        merged = sum(_only_numbers(cell) and _numbers(cell) >= 2 for cell in cells)
        singles = sum(_only_numbers(cell) and _numbers(cell) == 1 for cell in cells)
        if merged and singles * 2 > len(cells):
            return True
    return False


def check(chunks: list[Chunk], docs: list[DocStats], profil: Profil | None = None) -> QualityReport:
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
        if doc.summary == 0:
            report.warnings.append(f"{doc.file} : {(profil or load_profil()).resume_introuvable}")
    return report
