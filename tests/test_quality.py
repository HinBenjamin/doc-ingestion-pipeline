import json
from pathlib import Path

from ingest.cli import main
from ingest.contract import Chunk
from ingest.quality import DocStats, check


def _chunk(content: str = "Texte.", kind: str = "text", page: int = 1, last_page: int | None = None) -> Chunk:
    return Chunk(
        file="avis.pdf", page=page, n=1, kind=kind, doc_title="Avis", section="",
        content=content, classification="public", updated_at="2023", last_page=last_page,
    )


def _stats(**overrides) -> DocStats:
    values = dict(file="avis.pdf", pages=1, chunks=1, chars=2000, summary=500)
    values.update(overrides)
    return DocStats(**values)


def test_empty_chunk_rejects_the_document() -> None:
    report = check([_chunk("   ")], [_stats()])
    assert any("vide" in message for message in report.rejected["avis.pdf"]) and report.blocking == []


def test_ragged_table_rejects_the_document() -> None:
    table = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 |"
    report = check([_chunk(table, kind="table")], [_stats()])
    assert any("colonnes" in message for message in report.rejected["avis.pdf"])


def test_truncated_table_row_is_not_ragged() -> None:
    table = "| A | B |\n|---|---|\n| 1 | très long […]"
    assert check([_chunk(table, kind="table")], [_stats()]).rejected == {}


def test_multi_page_table_is_warning() -> None:
    table = "| A |\n|---|\n| 1 |"
    report = check([_chunk(table, kind="table", last_page=2)], [_stats(pages=2)])
    assert report.blocking == []
    assert any("plusieurs pages" in message for message in report.warnings)


def test_missing_conclusions_is_warning() -> None:
    from ingest.profil import load_profil

    report = check([_chunk()], [_stats(summary=0)], load_profil("anses"))
    assert report.blocking == []
    assert "avis.pdf : conclusions introuvables" in report.warnings
    assert "avis.pdf : résumé introuvable" in check([_chunk()], [_stats(summary=0)]).warnings


def test_corrupt_pdf_recorded_others_processed(avis_pdf: Path, tmp_path: Path) -> None:
    (tmp_path / "casse.pdf").write_bytes(b"%PDF-1.4 ceci n'est pas un PDF")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "file,url,title,saisine,published_at,classification\n"
        "avis.pdf,https://example.org/a.pdf,Avis,,2023,public\n"
        "casse.pdf,https://example.org/c.pdf,Cassé,,2023,public\n",
        encoding="utf-8",
    )
    code = main(["build", "--variant", "baseline", "--manifest", str(manifest), "--raw", str(tmp_path),
                 "--published", str(tmp_path / "pub"), "--reports", str(tmp_path / "reports")])
    assert code == 0  # the broken PDF is set aside, the others are published
    [report_file] = (tmp_path / "reports").glob("ingest-*-baseline.json")
    report = json.loads(report_file.read_text())
    stats = {doc["file"]: doc for doc in report["docs"]}
    assert stats["casse.pdf"]["error"] and list(report["rejected"]) == ["casse.pdf"]
    assert stats["avis.pdf"]["chunks"] > 0 and not stats["avis.pdf"]["error"]
    published = (tmp_path / "pub" / "current" / "corpus.jsonl").read_text()
    assert "avis.pdf" in published and "casse.pdf" not in published


def test_merged_numbers_in_single_value_column_is_suspect() -> None:
    from ingest.quality import table_suspect

    md = "| Année | Ventes (t) |\n|---|---|\n| 2019 | 70,1 |\n| 2020 | 75,4 81,2 |\n| 2021 | 80,0 |"
    assert table_suspect(md)


def test_row_collapsed_into_first_cell_is_suspect() -> None:
    from ingest.quality import table_suspect

    md = "| Effet | Dose | UF | DJA |\n|---|---|---|---|\n| gain de poids (étude 2 ans) 4,9 100 0,05 |  |  |  |"
    assert table_suspect(md)


def test_sparse_row_with_a_label_is_not_suspect() -> None:
    from ingest.quality import table_suspect

    md = ("| Groupe | BNM | RNP | LSS | BNM | RNP | BNM | RNP |\n|---|---|---|---|---|---|---|---|\n"
          "| Nourrissons de moins de 6 mois |  | 350* |  |  | 0,3 |  |  |\n"
          "| Enfants de 1 à 3 ans | 205 | 250 | 800 | 0,5 | 0,6 | 1,3 | 1,6 |")
    assert not table_suspect(md)


def test_cells_mixing_values_and_text_are_not_suspect() -> None:
    from ingest.quality import table_suspect

    md = ("| Toxine | DL50 | DMT |\n|---|---|---|\n| PnTX E | 2800 IC95 : 2380-3000 | 600 |\n"
          "| PnTX F | 25 IC95 : 19,1-35,1 29,9 IC95 : 25-32 | 9,9 |\n| PnTX G | 150 | 75 |")
    assert not table_suspect(md)


def test_clean_table_is_not_suspect() -> None:
    from ingest.quality import table_suspect

    assert not table_suspect("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |")


def test_label_column_moved_to_the_end_is_suspect() -> None:
    from ingest.quality import table_suspect

    md = ("| Substance | 2018 | 2019 | 2020 |\n|---|---|---|---|\n"
          "| - | 66231 | 37009 | Benzovindiflupyr |\n| 665 | 96351 | 65978 | Bixafen |")
    assert table_suspect(md)
    assert not table_suspect("| Année | Ventes | Commentaire |\n|---|---|---|\n| 2019 | 12 | stable |\n| 2020 | 15 | hausse |")
