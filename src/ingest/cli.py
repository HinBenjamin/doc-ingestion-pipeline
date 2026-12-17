"""Command line: python -m ingest fetch | build."""

import argparse
import sys
from pathlib import Path

from ingest.fetch import fetch_all
from ingest.manifest import load_manifest


def _fetch(args: argparse.Namespace) -> int:
    hashes = fetch_all(load_manifest(args.manifest), args.raw)
    for file, digest in hashes.items():
        print(f"{digest[:12]}  {file}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest", description="Pipeline d'ingestion des avis.")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="Télécharge les PDF du manifeste.")
    fetch.add_argument("--manifest", type=Path, default=Path("manifest.csv"))
    fetch.add_argument("--raw", type=Path, default=Path("data/raw"))
    commands.add_parser("build", help="Extrait, découpe et exporte le corpus.")
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            return _fetch(args)
    except (OSError, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    print(f"{args.command} : pas encore implémenté.", file=sys.stderr)
    return 2
