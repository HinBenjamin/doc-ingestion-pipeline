"""Command line: python -m ingest fetch | build."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from ingest.contract import DocumentRecord, write_jsonl
from ingest.fetch import fetch_all
from ingest.manifest import load_manifest
from ingest.quality import DocStats, check


def _fetch(args: argparse.Namespace) -> int:
    hashes = fetch_all(load_manifest(args.manifest), args.raw)
    for file, digest in hashes.items():
        print(f"{digest[:12]}  {file}")
    return 0


def _extract(args: argparse.Namespace, entry) -> tuple[list, str | None, int]:
    """Return (chunks, conclusions or None, page count) for one PDF."""
    pdf = args.raw / entry.file
    if args.variant == "baseline":
        from pypdf import PdfReader

        from ingest.baseline import baseline_chunks

        return baseline_chunks(pdf, entry), None, len(PdfReader(pdf).pages)
    from ingest.docling_extract import docling_chunks, extract_conclusions, parse_cached

    doc = parse_cached(pdf, args.cache)
    return docling_chunks(doc, entry), extract_conclusions(doc), len(doc.pages)


def _build(args: argparse.Namespace) -> int:
    records, documents, all_chunks, stats = [], [], [], []
    for entry in load_manifest(args.manifest):
        doc_stats = DocStats(file=entry.file)
        stats.append(doc_stats)
        try:
            chunks, conclusions, doc_stats.pages = _extract(args, entry)
            doc_records = [chunk.to_record() for chunk in chunks]
            document = DocumentRecord(
                file=entry.file, title=entry.title, saisine=entry.saisine,
                published_at=entry.published_at, classification=entry.classification,
                conclusions=conclusions or "",
            )
        except Exception as exc:  # third-party parsers raise anything: record it, keep going
            doc_stats.error = f"{type(exc).__name__}: {exc}"[:300]
            print(f"{entry.file}: ÉCHEC {doc_stats.error}", file=sys.stderr)
            continue
        doc_stats.chunks = len(chunks)
        doc_stats.chars = sum(len(chunk.content) for chunk in chunks)
        doc_stats.conclusions = None if conclusions is None else len(conclusions)
        all_chunks += chunks
        records += doc_records
        documents.append(document)
        print(f"{entry.file}: {len(chunks)} morceaux", file=sys.stderr)

    report = check(all_chunks, stats)
    args.reports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_path = args.reports / f"ingest-{stamp}-{args.variant}.json"
    report_path.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport : {report_path} ({len(report.blocking)} bloquant(s), {len(report.warnings)} avertissement(s))",
          file=sys.stderr)
    if report.blocking:
        for message in report.blocking[:20]:
            print(f"BLOQUANT {message}", file=sys.stderr)
        return 1  # the corpus is not written: the router keeps serving the previous one
    write_jsonl(records, args.out / "corpus.jsonl")
    write_jsonl(documents, args.out / "documents.jsonl")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest", description="Pipeline d'ingestion des avis.")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="Télécharge les PDF du manifeste.")
    fetch.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    fetch.add_argument("--raw", type=Path, default=Path("data/raw"))
    build = commands.add_parser("build", help="Extrait, découpe et exporte le corpus.")
    build.add_argument("--variant", choices=("baseline", "docling"), default="docling")
    build.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    build.add_argument("--raw", type=Path, default=Path("data/raw"))
    build.add_argument("--cache", type=Path, default=Path("data/cache"))
    build.add_argument("--out", type=Path)
    build.add_argument("--reports", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            return _fetch(args)
        args.out = args.out or Path("data") / args.variant
        return _build(args)
    except (OSError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
