"""Command line: python -m ingest fetch | build."""

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from ingest.contract import DocumentRecord, SourceInfo
from ingest.fetch import fetch_all
from ingest.inbox import LEVELS, InboxFile, load_overrides, scan_inbox
from ingest.manifest import load_manifest
from ingest.metadata import describe
from ingest.profil import Profil, resolve_profil
from ingest.publish import AlreadyRunning, previous_values, release, run_lock, write_status
from ingest.registry import RegistryBuild, build_registry
from ingest.quality import DocStats, check


def _fetch(args: argparse.Namespace) -> int:
    hashes = fetch_all(load_manifest(args.manifest), args.raw)
    for file, digest in hashes.items():
        print(f"{digest[:12]}  {file}")
    return 0


@dataclass
class _Item:
    """One PDF to process, from the inbox or from the manifest."""

    file: str
    path: Path
    source: SourceInfo | None = None  # manifest: known up front; inbox: read from the PDF
    inbox_file: InboxFile | None = None


def _items(args: argparse.Namespace) -> tuple[list[_Item], list[str], list[str], dict[str, str], dict]:
    """(items, warnings, global blocking, ignored PDFs -> reason, overrides)."""
    if args.inbox:
        files, blocking, ignored = scan_inbox(args.inbox)
        overrides, override_warnings = load_overrides(args.inbox)
        items = [_Item(file=f.file, path=f.path, inbox_file=f) for f in files]
        return items, override_warnings, blocking, ignored, overrides
    items = []
    for entry in load_manifest(args.manifest):
        source = SourceInfo(file=entry.file, title=entry.title, reference=entry.saisine,
                            published_at=entry.published_at, classification=entry.classification)
        items.append(_Item(file=entry.file, path=args.raw / entry.file, source=source))
    return items, [], [], {}, {}


def _extract(args: argparse.Namespace, item: _Item, overrides: dict,
             profil: Profil) -> tuple[list, SourceInfo, str | None, int, list[str]]:
    """(chunks, source info, summary or None, page count, warnings) for one PDF."""
    if args.variant == "baseline":
        from pypdf import PdfReader

        from ingest.baseline import baseline_chunks

        return baseline_chunks(item.path, item.source), item.source, None, len(PdfReader(item.path).pages), []
    from ingest.docling_extract import docling_chunks, extract_summary, parse_cached

    doc = parse_cached(item.path, args.cache)
    warnings: list[str] = []
    source = item.source
    if source is None:
        source, warnings = describe(doc, item.inbox_file, overrides.get(item.file, {}), profil)
    return docling_chunks(doc, source), source, extract_summary(doc, profil), len(doc.pages), warnings


def _level(file: str, items: list[_Item]) -> str:
    """Access level of a rejected file: its item's, else its folder's; unknown folder = admin (hide when unsure)."""
    for item in items:
        if item.file == file:
            return item.inbox_file.classification if item.inbox_file else item.source.classification
    folder, separator, _ = file.partition("/")
    return folder if separator and folder in LEVELS else "admin"


def _status(published: bool, documents: int, report, warnings: int, items: list[_Item], registry: RegistryBuild) -> dict:
    return {
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "published": published,
        "documents": documents,
        "rejected": [{"file": file, "level": _level(file, items), "reason": "; ".join(reasons)[:300]}
                     for file, reasons in sorted(report.rejected.items())],
        "warnings": warnings,
        "rejected_lists": [{"file": file, "reason": reason[:300]} for file, reason in sorted(registry.rejected.items())],
    }


def _build(args: argparse.Namespace) -> int:
    with run_lock(args.published):
        try:
            return _build_locked(args)
        except Exception as exc:  # any failure must show « en échec » on the page, not yesterday's date
            write_status(args.published, {
                "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "published": False, "documents": 0, "rejected": [], "warnings": 0, "rejected_lists": [],
                "error": f"{type(exc).__name__}: {exc}"[:300],
            })
            raise


def _build_locked(args: argparse.Namespace) -> int:
    profil = resolve_profil()
    items, warnings, global_blocking, ignored, overrides = _items(args)
    records_by_file: dict[str, list] = {}
    documents: dict[str, DocumentRecord] = {}
    all_chunks, stats = [], []
    for item in items:
        doc_stats = DocStats(file=item.file)
        stats.append(doc_stats)
        try:
            chunks, source, summary, doc_stats.pages, doc_warnings = _extract(args, item, overrides, profil)
            records_by_file[item.file] = [chunk.to_record() for chunk in chunks]
            documents[item.file] = DocumentRecord(
                file=source.file, title=source.title, reference=source.reference,
                published_at=source.published_at, classification=source.classification,
                summary=summary or "",
            )
        except Exception as exc:  # third-party parsers raise anything: set this PDF aside, keep going
            doc_stats.error = f"{type(exc).__name__}: {exc}"[:300]
            print(f"{item.file}: ÉCHEC {doc_stats.error}", file=sys.stderr)
            continue
        warnings += doc_warnings
        doc_stats.chunks = len(chunks)
        doc_stats.chars = sum(len(chunk.content) for chunk in chunks)
        doc_stats.summary = None if summary is None else len(summary)
        all_chunks += chunks
        print(f"{item.file}: {len(chunks)} morceaux", file=sys.stderr)

    registry = build_registry(args.inbox, previous_values(args.published)) if args.inbox else RegistryBuild()
    report = check(all_chunks, stats, profil)
    report.blocking[:0] = global_blocking
    report.warnings[:0] = warnings + registry.warnings
    report.rejected.update({path: [reason] for path, reason in ignored.items()})
    kept = [item for item in items if item.file in documents and item.file not in report.rejected]
    if not kept and (items or not registry.values) and not report.blocking:  # lists alone may be published
        report.blocking.append("aucun document publiable")
    args.reports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_path = args.reports / f"ingest-{stamp}-{args.variant}.json"
    report_path.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport : {report_path} ({len(report.blocking)} bloquant(s), {len(report.rejected)} écarté(s), "
          f"{len(report.warnings)} avertissement(s))", file=sys.stderr)
    for file, reasons in sorted(report.rejected.items()):
        print(f"ÉCARTÉ {file} : {reasons[0]}", file=sys.stderr)
    if report.blocking:
        for message in report.blocking[:20]:
            print(f"BLOQUANT {message}", file=sys.stderr)
        write_status(args.published, _status(False, 0, report, len(report.warnings), items, registry))
        return 1  # nothing published: the router keeps serving the previous release
    release(
        args.published,
        [record for item in kept for record in records_by_file[item.file]],
        [documents[item.file] for item in kept],
        {item.file: item.path for item in kept},
        values=registry.values,
        changes=registry.changes,
    )
    write_status(args.published, _status(True, len(kept), report, len(report.warnings), items, registry))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest", description="Pipeline d'ingestion des avis.")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="Télécharge les PDF du manifeste.")
    fetch.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    fetch.add_argument("--raw", type=Path, default=Path("data/raw"))
    build = commands.add_parser("build", help="Extrait, découpe et exporte le corpus.")
    build.add_argument("--variant", choices=("baseline", "docling"), default="docling")
    source = build.add_mutually_exclusive_group()
    source.add_argument("--inbox", type=Path, help="Boîte de dépôt : public/, interne/, admin/.")
    source.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    build.add_argument("--raw", type=Path, default=Path("data/raw"))
    build.add_argument("--cache", type=Path, default=Path("data/cache"))
    build.add_argument("--published", type=Path, default=Path("data/published"))
    build.add_argument("--reports", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            return _fetch(args)
        if args.inbox and args.variant != "docling":
            raise ValueError("--inbox demande la variante docling (titre, référence et date sont lus par Docling)")
        return _build(args)
    except AlreadyRunning as exc:
        print(f"Arrêt : {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
