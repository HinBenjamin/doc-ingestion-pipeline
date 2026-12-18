"""Title, saisine number and signature date, read on the first pages of an avis."""

import re
import unicodedata

from docling_core.types.doc import ContentLayer, DoclingDocument, SectionHeaderItem, TextItem, TitleItem

from ingest.contract import SourceInfo
from ingest.inbox import InboxFile

UNDATED = "s.d."  # "sans date": the contract needs a non-empty value
_FIRST_PAGES = 3
_SAISINE = re.compile(r"\b(\d{4})\s*-\s*SA\s*-\s*(\d{4})\b", re.IGNORECASE)
_MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
           "septembre", "octobre", "novembre", "decembre")
_RELATIF = re.compile(r"\brelatif\b", re.IGNORECASE)
_MIN_TITLE = 10
_DATE = re.compile(r"\ble (1er|\d{1,2}) (" + "|".join(_MONTHS) + r") (\d{4})\b")


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def find_saisine(text: str) -> str:
    match = _SAISINE.search(text)
    return f"{match.group(1)}-SA-{match.group(2)}" if match else ""


def find_signature_date(text: str) -> str:
    match = _DATE.search(_fold(text))
    if not match:
        return ""
    day = 1 if match.group(1) == "1er" else int(match.group(1))
    if not 1 <= day <= 31:
        return ""
    return f"{match.group(3)}-{_MONTHS.index(match.group(2)) + 1:02d}-{day:02d}"


def pick_title(lines: list[tuple[str, str]]) -> str:
    """lines = (kind, text) in reading order, kind in title|heading|text. ANSES avis open with a bare
    "AVIS" heading followed by "... relatif à <objet>": that line is the title. "" if nothing fits."""
    after_avis = False
    for kind, text in lines:
        if kind in ("title", "heading") and _fold(re.sub(r"\W", "", text)) == "avis":
            after_avis = True
            continue
        if after_avis and (match := _RELATIF.search(text)):
            return "Avis " + text[match.start():].strip()
    for wanted in ("title", "heading"):
        for kind, text in lines:
            if kind == wanted and len(text.strip()) >= _MIN_TITLE and _fold(re.sub(r"\W", "", text)) != "avis":
                return text.strip()
    return ""


def describe(doc: DoclingDocument, item: InboxFile, overrides: dict[str, str]) -> tuple[SourceInfo, list[str]]:
    """Metadata from the first pages (page headers included: the saisine number often sits there),
    then manual overrides; missing fields become warnings."""
    texts: list[str] = []
    lines: list[tuple[str, str]] = []
    layers = {ContentLayer.BODY, ContentLayer.FURNITURE}
    for node, _level in doc.iterate_items(included_content_layers=layers):
        prov = getattr(node, "prov", None)
        if not prov or prov[0].page_no > _FIRST_PAGES or not isinstance(node, TextItem):
            continue
        texts.append(node.text)
        if node.content_layer == ContentLayer.BODY:
            kind = "title" if isinstance(node, TitleItem) else "heading" if isinstance(node, SectionHeaderItem) else "text"
            lines.append((kind, node.text))
    first_pages = "\n".join(texts)
    title = overrides.get("titre") or pick_title(lines) or item.file.rsplit(".", 1)[0]
    saisine = overrides.get("saisine") or find_saisine(first_pages)
    published_at = overrides.get("date") or find_signature_date(first_pages)
    warnings = []
    if not saisine:
        warnings.append(f"{item.file} : saisine introuvable")
    if not published_at:
        warnings.append(f"{item.file} : date introuvable")
        published_at = UNDATED
    return SourceInfo(file=item.file, title=title[:200], saisine=saisine[:40],
                      published_at=published_at, classification=item.classification), warnings
