"""Fast vs accurate on the answer-key pages only (page_range), same converter as the pipeline.

Usage: DOCLING_ARTIFACTS_PATH=data/models python eval/table_modes.py fast   (then: ... accurate)
One mode per process: Docling keeps the first TableFormer model it loads.
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, "eval")
from tables_eval import cell_ok, parse_markdown_table
from ingest.quality import table_suspect

from docling_core.types.doc import TableItem
from ingest.docling_extract import _converter

tables = [json.loads(l) for l in open("eval/tables.jsonl")]
result = {}
for mode in sys.argv[1:]:  # one mode per process: Docling keeps the first TableFormer it loads
    os.environ["TABLE_MODE"] = mode
    conv = _converter()
    total = ok = 0; wrong = []; unflagged = []; flagged_ok = []
    for t in tables:
        pdf = next(Path("data/inbox").glob(f"*/{t['file']}"))
        doc = conv.convert(pdf, page_range=(t["page"], t["page"])).document
        mds = [it.export_to_markdown(doc) for it, _ in doc.iterate_items() if isinstance(it, TableItem)]
        grids = [parse_markdown_table(m) for m in mds]
        flagged = any(table_suspect(m) for m in mds)
        good = True
        for c in t["cells"]:
            total += 1
            if any(cell_ok(g, c["row"], c["col"], c["value"], c.get("match", "exact")) for g in grids): ok += 1
            else: good = False
        if not good:
            wrong.append(t["id"]); (None if flagged else unflagged.append(t["id"]))
        elif flagged:
            flagged_ok.append(t["id"])
    result[mode] = {"cells": f"{ok}/{total}", "pct": round(100 * ok / total, 1), "wrong": wrong,
                    "wrong_unflagged": unflagged, "flagged_but_right": flagged_ok}
    print(mode, result[mode], flush=True)
Path(f"reports/tables-{sys.argv[1]}-pages.json").write_text(json.dumps(result, indent=2))
