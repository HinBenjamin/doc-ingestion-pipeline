"""Pure splitting helpers: no chunk ever crosses a page or exceeds its size."""

import re

_TRUNCATED = " […]"


def pieces(text: str, size: int) -> list[str]:
    """Split on whitespace into parts of at most ``size`` chars (hard cut for one huge word)."""
    parts: list[str] = []
    current = ""
    for word in text.split():
        while len(word) > size:
            if current:
                parts.append(current)
                current = ""
            parts.append(word[:size])
            word = word[size:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) > size:
            parts.append(current)
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def split_by_page(items: list[tuple[int, str]], max_chars: int) -> list[tuple[int, str]]:
    """Merge consecutive texts of the same page up to ``max_chars``; never across pages."""
    out: list[tuple[int, str]] = []
    for page, text in items:
        for part in pieces(text, max_chars) if len(text) > max_chars else [text.strip()]:
            if not part:
                continue
            if out and out[-1][0] == page and len(out[-1][1]) + 2 + len(part) <= max_chars:
                out[-1] = (page, out[-1][1] + "\n\n" + part)
            else:
                out.append((page, part))
    return out


def split_table_markdown(md: str, max_chars: int) -> list[str]:
    """Split a markdown table into parts of at most ``max_chars``, repeating its header."""
    # Docling pads cells to align columns: squeeze the padding, cell text is unchanged.
    md = re.sub(r"-{3,}", "---", re.sub(r" {2,}", " ", md))
    lines = md.strip().splitlines()
    if not lines:
        return []  # Docling sometimes detects a table with no cells
    header = "\n".join(lines[:2])
    if len(header) > max_chars // 2:
        header = header[: max_chars // 2 - len(_TRUNCATED)] + _TRUNCATED
    room = max_chars - len(header) - 1
    parts: list[str] = []
    body: list[str] = []
    for row in lines[2:]:
        if len(row) > room:
            row = row[: room - len(_TRUNCATED)] + _TRUNCATED  # row longer than a whole part
        if body and len("\n".join(body + [row])) > room:
            parts.append(header + "\n" + "\n".join(body))
            body = []
        body.append(row)
    parts.append(header + ("\n" + "\n".join(body) if body else ""))
    return parts
