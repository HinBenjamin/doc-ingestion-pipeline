"""Command line: python -m ingest fetch | build."""

import argparse
import sys
from pathlib import Path

from ingest.contract import DocumentRecord, write_jsonl
from ingest.fetch import fetch_all
from ingest.manifest import load_manifest


def _fetch(args: argparse.Namespace) -> int:
    hashes = fetch_all(load_manifest(args.manifest), args.raw)
    for file, digest in hashes.items():
        print(f"{digest[:12]}  {file}")
    return 0


def _build(args: argparse.Namespace) -> int:
    records, documents = [], []
    for entry in load_manifest(args.manifest):
        pdf = args.raw / entry.file
        conclusions = ""
        if args.variant == "baseline":
            from ingest.baseline import baseline_chunks

            chunks = baseline_chunks(pdf, entry)
        else:
            from ingest.docling_extract import docling_chunks, extract_conclusions, parse_cached

            doc = parse_cached(pdf, args.cache)
            chunks = docling_chunks(doc, entry)
            conclusions = extract_conclusions(doc)
        records += [chunk.to_record() for chunk in chunks]
        documents.append(DocumentRecord(
            file=entry.file, title=entry.title, saisine=entry.saisine,
            published_at=entry.published_at, classification=entry.classification,
            conclusions=conclusions,
        ))
        print(f"{entry.file}: {len(chunks)} morceaux", file=sys.stderr)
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
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            return _fetch(args)
        args.out = args.out or Path("data") / args.variant
        return _build(args)
    except (OSError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
