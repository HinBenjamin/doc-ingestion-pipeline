import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from tables_eval import cell_ok, main, parse_markdown_table  # noqa: E402

MD = "| Substance | DJA (mg/kg pc/j) |\n|---|---|\n| Boscalid | 0,04 |\n| Fluopyram | 0,012 |"


def test_cell_ok_finds_row_and_column() -> None:
    grid = parse_markdown_table(MD)
    assert cell_ok(grid, "boscalid", 1, "0,04")
    assert not cell_ok(grid, "fluopyram", 1, "0,04")


def test_cell_ok_folds_accents_spaces_and_supports_contains() -> None:
    grid = parse_markdown_table("| Groupe | Valeur |\n|---|---|\n| Enfants (4 à   17 ans) | 0,03 mg.kg-1 Niveau |")
    assert cell_ok(grid, "enfants (4 a 17", 1, "0,03", "contains")
    assert not cell_ok(grid, "enfants (4 a 17", 1, "0,03")


def test_unknown_row_or_column_is_wrong() -> None:
    grid = parse_markdown_table(MD)
    assert not cell_ok(grid, "carboxin", 1, "1") and not cell_ok(grid, "boscalid", 5, "0,04")


def test_unflagged_wrong_table_is_counted(tmp_path: Path, capsys) -> None:
    tables = tmp_path / "tables.jsonl"
    tables.write_text(json.dumps({"id": "t", "group": "notation", "file": "a.pdf", "page": 3,
                                  "cells": [{"row": "Boscalid", "col": 1, "value": "9,99"}]}) + "\n", encoding="utf-8")
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(json.dumps({"doc_id": "a-p3-c1", "title": "A", "classification": "public", "content": MD,
                                  "source": "a.pdf#page=3", "updated_at": "2023"}) + "\n", encoding="utf-8")
    assert main(["--tables", str(tables), "--corpus", str(corpus), "--json-out", str(tmp_path / "out.json")]) == 0
    result = json.loads((tmp_path / "out.json").read_text())
    assert result["cells_ok"] == 0 and result["wrong_tables"] == ["t"] and result["wrong_unflagged"] == ["t"]


def test_table_chunk_with_caption_is_measured(tmp_path: Path) -> None:
    tables = tmp_path / "tables.jsonl"
    tables.write_text(json.dumps({"id": "t", "group": "reglage", "file": "a.pdf", "page": 3,
                                  "cells": [{"row": "Boscalid", "col": 1, "value": "0,04"}]}) + "\n", encoding="utf-8")
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(json.dumps({"doc_id": "a-p3-c1", "title": "A", "classification": "public",
                                  "content": "Tableau 2 : DJA\n\n" + MD, "source": "a.pdf#page=3",
                                  "updated_at": "2023"}) + "\n", encoding="utf-8")
    main(["--tables", str(tables), "--corpus", str(corpus), "--json-out", str(tmp_path / "out.json")])
    assert json.loads((tmp_path / "out.json").read_text())["cells_ok"] == 1
