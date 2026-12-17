"""manifest.csv: one row per PDF, with its access level (a trust boundary)."""

import csv
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ingest.contract import Classification, bare_file_name


class ManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(min_length=5, max_length=200)
    url: str = Field(min_length=9, max_length=500)
    title: str = Field(min_length=1, max_length=200)
    saisine: str = Field(default="", max_length=40)
    published_at: str = Field(min_length=1, max_length=20)
    classification: Classification

    @field_validator("file")
    @classmethod
    def _pdf_file_name(cls, value: str) -> str:
        bare_file_name(value)
        if not value.lower().endswith(".pdf"):
            raise ValueError("file must end with .pdf")
        return value

    @field_validator("url")
    @classmethod
    def _https_only(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("url must start with https://")
        return value


def load_manifest(path: Path) -> list[ManifestEntry]:
    entries: list[ManifestEntry] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for line_number, row in enumerate(csv.DictReader(handle), start=2):
            try:
                entry = ManifestEntry.model_validate(row)
            except ValidationError as exc:
                raise ValueError(f"manifest line {line_number}: {exc}") from exc
            if entry.file in seen:
                raise ValueError(f"manifest line {line_number}: duplicate file {entry.file!r}")
            seen.add(entry.file)
            entries.append(entry)
    if not entries:
        raise ValueError(f"manifest is empty: {path}")
    return entries
