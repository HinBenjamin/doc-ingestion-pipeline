from pathlib import Path

import pytest

from ingest.manifest import load_manifest

HEADER = "file,url,title,saisine,published_at,classification\n"
GOOD = "avis.pdf,https://example.org/avis.pdf,Avis résidus,2021-SA-0123,2023-05-01,public\n"


def _manifest(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "manifest.csv"
    path.write_text(HEADER + "".join(rows), encoding="utf-8")
    return path


def test_loads_valid_manifest(tmp_path: Path) -> None:
    [entry] = load_manifest(_manifest(tmp_path, GOOD))
    assert (entry.file, entry.saisine, entry.classification) == (
        "avis.pdf", "2021-SA-0123", "public"
    )


@pytest.mark.parametrize(
    "row",
    [
        GOOD.replace("https://", "http://"),
        GOOD.replace("avis.pdf,", "../x.pdf,", 1),
        GOOD.replace("avis.pdf,", "a/b.pdf,", 1),
        GOOD.replace(",public", ",secret"),
        GOOD.replace("avis.pdf,", "avis.txt,", 1),
    ],
)
def test_rejects_bad_row_with_line_number(tmp_path: Path, row: str) -> None:
    with pytest.raises(ValueError, match="line 2"):
        load_manifest(_manifest(tmp_path, row))


def test_rejects_duplicate_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="line 3"):
        load_manifest(_manifest(tmp_path, GOOD, GOOD))
