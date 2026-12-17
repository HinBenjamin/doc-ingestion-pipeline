import hashlib
import io
from pathlib import Path

import pytest

from ingest.fetch import fetch_all, sha256_file
from ingest.manifest import ManifestEntry

PDF = b"%PDF-1.4 avis de test"


def _entry(file: str = "avis.pdf") -> ManifestEntry:
    return ManifestEntry(
        file=file,
        url=f"https://example.org/{file}",
        title="Avis",
        saisine="2021-SA-0001",
        published_at="2023-01-01",
        classification="public",
    )


class _Opener:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.urls: list[str] = []

        self.agents: list[str] = []

    def __call__(self, request, timeout: float) -> io.BytesIO:
        self.urls.append(request.full_url)
        self.agents.append(request.get_header("User-agent"))
        return io.BytesIO(self.body)


def test_downloads_and_hashes(tmp_path: Path) -> None:
    opener = _Opener(PDF)
    hashes = fetch_all([_entry()], tmp_path, opener=opener)
    assert (tmp_path / "avis.pdf").read_bytes() == PDF
    assert hashes == {"avis.pdf": hashlib.sha256(PDF).hexdigest()}
    assert sha256_file(tmp_path / "avis.pdf") == hashes["avis.pdf"]
    assert opener.urls == ["https://example.org/avis.pdf"]


def test_existing_file_not_redownloaded(tmp_path: Path) -> None:
    (tmp_path / "avis.pdf").write_bytes(PDF)
    opener = _Opener(b"%PDF-other")
    hashes = fetch_all([_entry()], tmp_path, opener=opener)
    assert opener.urls == []
    assert hashes["avis.pdf"] == hashlib.sha256(PDF).hexdigest()


def test_non_pdf_response_rejected_and_no_file_left(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="avis.pdf"):
        fetch_all([_entry()], tmp_path, opener=_Opener(b"<html>erreur</html>"))
    assert list(tmp_path.iterdir()) == []


def test_sends_an_honest_user_agent(tmp_path: Path) -> None:
    opener = _Opener(PDF)
    fetch_all([_entry()], tmp_path, opener=opener)
    assert opener.agents[0].startswith("doc-ingestion-pipeline/")
