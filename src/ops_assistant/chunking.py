"""Split a markdown runbook into chunks of about `size` characters.

1. Split on headings, so a chunk rarely cuts a section in half.
2. Pack neighbouring sections together until the next one would not fit.
   Tiny chunks (a heading and one line) match too easily and say too little.
3. Cut any section that is still too long, with an overlap so a sentence on
   the boundary can be found from both sides.
"""

import re

HEADING = re.compile(r"^#{1,6} ", re.MULTILINE)


def split_sections(markdown: str) -> list[str]:
    starts = [m.start() for m in HEADING.finditer(markdown)]
    if not starts or starts[0] != 0:
        starts = [0, *starts]
    sections = [markdown[a:b].strip() for a, b in zip(starts, [*starts[1:], len(markdown)])]
    return [s for s in sections if s]


def chunk_text(markdown: str, size: int = 800, overlap: int = 100) -> list[str]:
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")

    chunks: list[str] = []
    current = ""
    for section in split_sections(markdown):
        if len(section) <= size:
            if current and len(current) + 2 + len(section) > size:
                chunks.append(current)
                current = ""
            current = f"{current}\n\n{section}" if current else section
            continue
        if current:
            chunks.append(current)
            current = ""
        start = 0
        while start < len(section):
            end = min(start + size, len(section))
            # Prefer to cut at a line break or a space, not mid-word.
            if end < len(section):
                cut = max(section.rfind("\n", start, end), section.rfind(" ", start, end))
                if cut > start + size // 2:
                    end = cut
            chunks.append(section[start:end].strip())
            if end == len(section):
                break
            start = end - overlap
    if current:
        chunks.append(current)
    return [c for c in chunks if c]


def title_of(markdown: str, fallback: str) -> str:
    match = re.search(r"^# (.+)$", markdown, re.MULTILINE)
    return match.group(1).strip() if match else fallback
