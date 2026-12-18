"""Table accuracy: cells read by hand on the rendered PDF (eval/tables.jsonl) against the corpus.

A table chunk is a chunk with a line starting with "|" (Docling puts the caption first). Every table chunk of the page is tried:
a cell is right if one of them has, on the first row whose first cell contains `row`, the value at
column index `col` (0 = first visual column). Comparison folds accents, case and spaces.

Usage: python eval/tables_eval.py --corpus data/published/current/corpus.jsonl [--group notation]
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

WARNING = "tableau_a_verifier"


def _norm(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", folded).strip()


def parse_markdown_table(md: str) -> list[list[str]]:
    rows = []
    for line in md.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells if cell):
            continue
        rows.append(cells)
    return rows


def cell_ok(grid: list[list[str]], row: str, col: int, value: str, match: str = "exact") -> bool:
    wanted_row, wanted = _norm(row), _norm(value)
    for cells in grid:
        if cells and wanted_row in _norm(cells[0]):
            if col >= len(cells):
                return False
            got = _norm(cells[col])
            return wanted in got if match == "contains" else got == wanted
    return False


def _table_chunks(corpus: Path) -> dict[tuple[str, int], list[dict]]:
    by_page: dict[tuple[str, int], list[dict]] = {}
    for line in corpus.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if not any(line.lstrip().startswith("|") for line in record["content"].splitlines()):
            continue
        file, _, page = record["source"].partition("#page=")
        by_page.setdefault((file, int(page)), []).append(record)
    return by_page


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tables", type=Path, default=Path("eval/tables.jsonl"))
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--group", choices=("reglage", "notation"))
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    chunks = _table_chunks(args.corpus)
    total = ok = 0
    wrong, unflagged = [], []
    for line in args.tables.read_text(encoding="utf-8").splitlines():
        table = json.loads(line)
        if args.group and table["group"] != args.group:
            continue
        candidates = chunks.get((table["file"], table["page"]), [])
        grids = [parse_markdown_table(record["content"]) for record in candidates]
        flagged = any(record.get("warning") == WARNING for record in candidates)
        table_ok = True
        for cell in table["cells"]:
            total += 1
            if any(cell_ok(grid, cell["row"], cell["col"], cell["value"], cell.get("match", "exact")) for grid in grids):
                ok += 1
            else:
                table_ok = False
        if not table_ok:
            wrong.append(table["id"])
            if not flagged:
                unflagged.append(table["id"])
    result = {"cells_total": total, "cells_ok": ok, "cells_ok_pct": round(100 * ok / total, 1) if total else 0.0,
              "wrong_tables": wrong, "wrong_unflagged": unflagged}
    print(f"Cellules exactes : {ok}/{total} ({result['cells_ok_pct']} %)")
    print(f"Tableaux faux : {len(wrong)} {wrong}")
    print(f"Tableaux faux non signalés : {len(unflagged)} {unflagged}")
    if args.json_out:
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
