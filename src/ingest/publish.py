"""Versioned publication: each run writes a full release, then swaps the `current` link in one step.

published/
  current -> releases/<stamp>      read by the router
  releases/<stamp>/corpus.jsonl, documents.jsonl, pdf/<file>
  status.json                      last run, even when nothing was published
  .lock                            one run at a time
"""

import fcntl
import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ingest.contract import CorpusRecord, DocumentRecord, write_jsonl


class AlreadyRunning(Exception):
    """Another update holds the lock: this one must not touch anything."""


@contextmanager
def run_lock(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AlreadyRunning(f"une mise à jour est déjà en cours ({root / '.lock'})") from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def release(
    root: Path,
    records: list[CorpusRecord],
    documents: list[DocumentRecord],
    pdfs: dict[str, Path],
    keep: int = 3,
    stamp: str | None = None,
) -> Path:
    """Write a complete release, point `current` at it atomically, drop releases beyond `keep`."""
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    releases = root / "releases"
    final = releases / stamp
    suffix = 0
    while final.exists():  # two runs in the same second (a manual rerun): never overwrite a release
        suffix += 1
        final = releases / f"{stamp}-{suffix}"
    stamp = final.name
    building = releases / f"{stamp}.tmp"
    shutil.rmtree(building, ignore_errors=True)
    write_jsonl(records, building / "corpus.jsonl")
    write_jsonl(documents, building / "documents.jsonl")
    (building / "pdf").mkdir(parents=True, exist_ok=True)
    for file, source in pdfs.items():
        target = building / "pdf" / file
        shutil.copyfile(source, target)
        target.chmod(0o644)  # the API runs under another uid: never inherit the share's restrictions
    os.replace(building, final)
    link = root / "current.tmp"
    link.unlink(missing_ok=True)
    link.symlink_to(Path("releases") / stamp)
    os.replace(link, root / "current")  # the router sees the old release or the new one, never half of one
    finished = sorted(p for p in releases.iterdir() if p.is_dir() and not p.name.endswith(".tmp"))
    for old in finished[:-keep]:
        shutil.rmtree(old)
    return final


def write_status(root: Path, status: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    partial = root / "status.json.tmp"
    partial.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(partial, root / "status.json")
