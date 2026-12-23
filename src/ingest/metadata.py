"""Title, reference number and signature date, read on the first pages of a document (rules from the profile)."""

import re
import unicodedata

from docling_core.types.doc import ContentLayer, DoclingDocument, SectionHeaderItem, TextItem, TitleItem

from ingest.contract import SourceInfo
from ingest.inbox import InboxFile
from ingest.profil import Profil

UNDATED = "s.d."  # "sans date": the contract needs a non-empty value
_FIRST_PAGES = 3
_MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
           "septembre", "octobre", "novembre", "decembre")
_MIN_TITLE = 10
_DATE = re.compile(r"\ble (1er|\d{1,2}) (" + "|".join(_MONTHS) + r") (\d{4})\b")


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def find_reference(text: str, profil: Profil) -> str:
    """First match of the profile's pattern, written with its format ({1}, {2}… = groups); "" if none."""
    match = profil.reference_motif.search(text) if profil.reference_motif else None
    if not match:
        return ""
    return re.sub(r"\{(\d+)\}", lambda g: match.group(int(g.group(1))) or "", profil.reference_format) or match.group()


def find_signature_date(text: str) -> str:
    match = _DATE.search(_fold(text))
    if not match:
        return ""
    day = 1 if match.group(1) == "1er" else int(match.group(1))
    if not 1 <= day <= 31:
        return ""
    return f"{match.group(3)}-{_MONTHS.index(match.group(2)) + 1:02d}-{day:02d}"


def pick_title(lines: list[tuple[str, str]], profil: Profil) -> str:
    """lines = (kind, text) in reading order, kind in title|heading|text. With an anchor (Anses: a bare
    "AVIS" heading followed by "... relatif à <objet>"), the marker line is the title; else the first
    long title, then heading. "" if nothing fits."""
    anchor = profil.titre_ancre
    marker = re.compile(rf"\b{re.escape(profil.titre_marqueur)}\b", re.IGNORECASE) if profil.titre_marqueur else None
    after_anchor = False
    for kind, text in lines:
        if not anchor:
            break
        if kind in ("title", "heading") and _fold(re.sub(r"\W", "", text)) == anchor:
            after_anchor = True
            continue
        if after_anchor and marker and (match := marker.search(text)):
            return profil.titre_prefixe + text[match.start():].strip()
    for wanted in ("title", "heading"):
        for kind, text in lines:
            if kind == wanted and len(text.strip()) >= _MIN_TITLE and (not anchor or _fold(re.sub(r"\W", "", text)) != anchor):
                return text.strip()
    return ""


def describe(doc: DoclingDocument, item: InboxFile, overrides: dict[str, str],
             profil: Profil) -> tuple[SourceInfo, list[str]]:
    """Metadata from the first pages (page headers included: the reference number often sits there),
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
    title = overrides.get("titre") or pick_title(lines, profil) or item.file.rsplit(".", 1)[0]
    reference = overrides.get("reference") or find_reference(first_pages, profil)
    published_at = overrides.get("date") or find_signature_date(first_pages)
    warnings = []
    if not reference and profil.reference_motif:
        warnings.append(f"{item.file} : {profil.reference_introuvable}")
    if not published_at:
        warnings.append(f"{item.file} : date introuvable")
        published_at = UNDATED
    return SourceInfo(file=item.file, title=title[:200], reference=reference[:40],
                      published_at=published_at, classification=item.classification), warnings
