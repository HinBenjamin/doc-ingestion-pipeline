"""Measure of the nitrosamine registry (spec §6.4) on the lists deposited in an inbox.

uv run python eval/nitrosamines_eval.py --inbox data/inbox --key eval/nitrosamines_key.jsonl
Exit code 1 if a target is missed. Changes no announcement explains are listed for a person to review.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from ingest.contract import parse_number
from ingest.lists import fold_name, scan_lists
from ingest.reader_ema import read_ema
from ingest.reader_fda import FdaRevision, read_fda_revisions
from ingest.reader_sc import read_health_canada
from ingest.registry import build_registry

Change = tuple[str, str, str]  # (source, folded name, version)


def revisions_found(revisions: list[FdaRevision], changes: list[Change], first: str, last: str,
                    versions: Sequence[str] = ()) -> tuple[int, list[FdaRevision]]:
    """FDA revisions dated after `first` and up to `last`, found as a change on the same name in the first
    deposited version dated on or after the revision; (found, missed)."""
    deposited = sorted(set(versions) | {last})
    found, missed = 0, []
    for revision in revisions:
        if not revision.date or not first < revision.date <= last or revision.name.strip().lower() == "multiple":
            continue  # "Multiple": footnotes, durations, statements — no single substance to look for
        target = next(v for v in deposited if v >= revision.date)
        if ("FDA", fold_name(revision.name), target) in changes:
            found += 1
        else:
            missed.append(revision)
    return found, missed


def _unit(text: str) -> str:
    return "".join(text.lower().split())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--inbox", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    args = parser.parse_args(argv)

    build = build_registry(args.inbox, previous=None)
    for path, reason in sorted(build.rejected.items()):
        print(f"mise de côté : {path} : {reason}")
    changes = [(c.source, fold_name(c.substance), c.version) for c in build.changes]
    kept = {(v.source, v.version) for v in build.values}
    files = [f for f in scan_lists(args.inbox)[0] if (f.source, f.version) in kept]
    failed = False

    # announced changes: FDA revision table, Health Canada row dates, EMA row dates and marks
    announced: set[Change] = set()
    expected, missed_lines, linked_lines = 0, [], []
    fda = [f for f in files if f.source == "FDA"]
    if len(fda) > 1:
        revisions = read_fda_revisions(fda[-1].path)
        found, missed = revisions_found(revisions, changes, fda[0].version, fda[-1].version, [f.version for f in fda])
        expected += found + len(missed)
        missed_lines += [f"FDA révision {r.revision} ({r.date}) : {r.name} — {r.change}" for r in missed]
        for r in revisions:
            if r.name.strip().lower() == "multiple" and fda[0].version < r.date <= fda[-1].version:
                print(f"  non comptée (plusieurs substances) : FDA révision {r.revision} ({r.date}) — {r.change[:160]}")
        deposited = [f.version for f in fda]
        for r in revisions:
            if r.date and fda[0].version < r.date <= fda[-1].version:
                announced.add(("FDA", fold_name(r.name), next(v for v in deposited if v >= r.date)))
    sc = [f for f in files if f.source == "SC"]
    for before, after in zip(sc, sc[1:]):
        for row in read_health_canada(after.path)[0]:
            if before.version < row.row_date <= after.version:
                change = ("SC", fold_name(row.name), after.version)
                announced.add(change)
                expected += 1
                if change not in changes:
                    missed_lines.append(f"SC {after.version} : {row.name} (ligne datée du {row.row_date})")
    ema = [f for f in files if f.source == "EMA"]
    for before, after in zip(ema, ema[1:]):
        old_keys = {v.cle for v in build.values if v.source == "EMA" and v.version == before.version}
        new_keys = {fold_name(v.substance): v.cle for v in build.values if v.source == "EMA" and v.version == after.version}
        for row in read_ema(after.path)[0]:
            day, _, mark = row.row_date.partition(" (")
            dated = day[:4].isdigit() and before.version < day <= after.version
            if not ("new" in mark or "update" in mark or dated):
                continue
            change = ("EMA", fold_name(row.name), after.version)
            announced.add(change)
            expected += 1
            if change in changes:
                continue
            if new_keys.get(fold_name(row.name)) in old_keys:  # renamed, recognised by CAS, formula or alias
                linked_lines.append(f"EMA {after.version} : {row.name}")
            else:
                missed_lines.append(f"EMA {after.version} : {row.name} (ligne datée « {row.row_date} »)")
    print(f"Changements annoncés retrouvés : {expected - len(missed_lines)}/{expected} (cible 100 %)")
    for line in linked_lines:
        print(f"  renommage relié : {line}")
    for line in missed_lines:
        print(f"  manqué : {line}")
    failed |= bool(missed_lines)
    unexplained = [c for c in build.changes if (c.source, fold_name(c.substance), c.version) not in announced]
    hinted = sum(1 for c in unexplained if c.note)
    print(f"Changements sans annonce, à relire un par un (cible : 0 signalé à tort) : {len(unexplained)}"
          + (f", dont {hinted} avec l'avertissement « peut-être un renommage »" if hinted else ""))
    for c in unexplained:
        print(f"  {c.source} {c.version_avant} → {c.version} · {c.genre} · {c.substance} : {c.avant or '—'} → {c.apres or '—'}")
        if c.note:
            print(f"    {c.note}")

    # hand key
    key = [json.loads(line) for line in args.key.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not key:
        print("clé de contrôle vide : rien à mesurer")
        failed = True
    keys_by_name: dict[str, set[str]] = {}
    for v in build.values:
        keys_by_name.setdefault(fold_name(v.substance), set()).add(v.cle)
    carried = set(keys_by_name)
    for v in build.values:  # a name no row carries is found through the rows that cite it as another name
        for name in v.autres_noms:
            if fold_name(name) not in carried:
                keys_by_name.setdefault(fold_name(name), set()).add(v.cle)
    wrong, absent = [], []
    for item in (k for k in key if "valeur" in k):
        rows = [v for v in build.values if v.source == item["source"] and v.version == item["version"]
                and fold_name(v.substance) == fold_name(item["substance"])]
        number = parse_number(item["valeur"], item["source"])
        right = [v for v in rows if parse_number(v.valeur, v.source) == number and _unit(v.unite) == _unit(item["unite"])]
        if not rows:
            absent.append(item)
        elif not right and all(v.etat != "a_verifier" for v in rows):
            wrong.append((item, [f"{v.valeur} {v.unite}" for v in rows]))
    print(f"Clé : chiffres faux sans « à vérifier » : {len(wrong)} (cible 0) ; introuvables : {len(absent)}")
    for item, shown in wrong:
        print(f"  faux : {item['source']} {item['version']} {item['substance']} : clé {item['valeur']} {item['unite']}, affiché {shown}")
    for item in absent:
        print(f"  introuvable : {item['source']} {item['version']} {item['substance']}")
    failed |= bool(wrong or absent)

    def same(pair: list[str]) -> bool:
        return bool(keys_by_name.get(fold_name(pair[0]), set()) & keys_by_name.get(fold_name(pair[1]), set()))

    pairs = [k["meme"] for k in key if "meme" in k]
    joined = [p for p in pairs if same(p)]
    if pairs:
        print(f"Clé : même nitrosamine réunie : {len(joined)}/{len(pairs)} (cible ≥ 90 %)")
        for p in pairs:
            if p not in joined:
                print(f"  à part : {p[0]} / {p[1]}")
        failed |= len(joined) * 10 < len(pairs) * 9
    merged = [k["differentes"] for k in key if "differentes" in k and same(k["differentes"])]
    print(f"Clé : nitrosamines différentes fusionnées : {len(merged)} (cible 0)")
    for p in merged:
        print(f"  fusionnées : {p[0]} / {p[1]}")
    failed |= bool(merged)
    print("ÉCHEC : une cible est manquée" if failed else "OK : cibles atteintes")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
