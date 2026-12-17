"""Command line: python -m ingest fetch | build."""

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest", description="Pipeline d'ingestion des avis.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="Télécharge les PDF du manifeste.")
    commands.add_parser("build", help="Extrait, découpe et exporte le corpus.")
    args = parser.parse_args(argv)
    print(f"{args.command} : pas encore implémenté.", file=sys.stderr)
    return 2
