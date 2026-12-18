"""Output contracts shared with secure-rag-router.

``CorpusRecord`` mirrors ``Document`` in rag_fast/src/domain/retriever.py and
``DocumentRecord`` mirrors ``DocumentInfo`` in rag_fast/src/domain/documents.py:
keep the field names and limits identical.
"""

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Classification = Literal["public", "interne", "admin"]
_DOC_ID_MAX = 64
_TITLE_MAX = 200
TABLE_WARNING = "tableau_a_verifier"  # the only warning value; the router shows « Tableau à vérifier sur le PDF »


def slugify(filename: str) -> str:
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    ascii_text = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def bare_file_name(value: str) -> str:
    if "/" in value or "\\" in value or value in {".", ".."}:
        raise ValueError("file must be a bare file name")
    return value


class CorpusRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    classification: Classification
    content: str = Field(min_length=1, max_length=10_000)
    source: str = Field(min_length=1, max_length=200)
    updated_at: str = Field(min_length=1, max_length=20)
    warning: str | None = Field(default=None, max_length=200)


class DocumentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    saisine: str = Field(default="", max_length=40)
    published_at: str = Field(min_length=1, max_length=20)
    classification: Classification
    conclusions: str = Field(default="", max_length=20_000)

    @field_validator("file")
    @classmethod
    def _bare_file(cls, value: str) -> str:
        return bare_file_name(value)


@dataclass(frozen=True)
class SourceInfo:
    """What the chunker and the fiche need about one avis, whatever its source (inbox or manifest)."""

    file: str
    title: str
    saisine: str
    published_at: str
    classification: Classification


@dataclass(frozen=True)
class Chunk:
    file: str
    page: int
    n: int
    kind: Literal["text", "table"]
    doc_title: str
    section: str
    content: str
    classification: Classification
    updated_at: str
    last_page: int | None = None  # tables spanning pages cite their first page
    warning: str | None = None

    @property
    def doc_id(self) -> str:
        suffix = f"-p{self.page}-c{self.n}"
        slug = slugify(self.file)
        if len(slug) + len(suffix) > _DOC_ID_MAX:
            digest = hashlib.sha1(self.file.encode()).hexdigest()[:6]
            slug = f"{slug[: _DOC_ID_MAX - len(suffix) - 7]}-{digest}"
        return slug + suffix

    @property
    def source(self) -> str:
        return f"{self.file}#page={self.page}"

    def to_record(self) -> CorpusRecord:
        title = f"{self.doc_title} — {self.section}" if self.section else self.doc_title
        if len(title) > _TITLE_MAX:
            title = title[: _TITLE_MAX - 1] + "…"
        return CorpusRecord(
            doc_id=self.doc_id,
            title=title,
            classification=self.classification,
            content=self.content,
            source=self.source,
            updated_at=self.updated_at,
            warning=self.warning,
        )


def write_jsonl(records: Iterable[BaseModel], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.model_dump(), ensure_ascii=False) + "\n")
