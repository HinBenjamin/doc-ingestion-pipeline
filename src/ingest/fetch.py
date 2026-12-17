"""Download the manifest's PDFs into data/raw, once."""

import hashlib
import os
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from ingest.manifest import ManifestEntry

Opener = Callable[..., BinaryIO]
_TIMEOUT_SECONDS = 60.0
# Some hosts refuse the default "Python-urllib" agent; say honestly what we are.
_USER_AGENT = "doc-ingestion-pipeline/0.1 (demo pipeline, avis publics)"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(entry: ManifestEntry, target: Path, opener: Opener) -> None:
    # Write to a temp file and rename, so a failed download never leaves a partial PDF.
    descriptor, temp_name = tempfile.mkstemp(dir=target.parent, suffix=".part")
    try:
        request = urllib.request.Request(entry.url, headers={"User-Agent": _USER_AGENT})
        with opener(request, timeout=_TIMEOUT_SECONDS) as response, os.fdopen(descriptor, "wb") as out:
            head = response.read(5)
            if head != b"%PDF-":
                raise ValueError(f"{entry.file}: the URL did not return a PDF")
            out.write(head)
            for block in iter(lambda: response.read(1 << 20), b""):
                out.write(block)
        os.replace(temp_name, target)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def fetch_all(
    entries: list[ManifestEntry], raw_dir: Path, opener: Opener = urllib.request.urlopen
) -> dict[str, str]:
    """Download missing PDFs (a file already present is kept, e.g. placed by hand)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for entry in entries:
        target = raw_dir / entry.file
        if not target.exists():
            _download(entry, target, opener)
        hashes[entry.file] = sha256_file(target)
    return hashes
