"""Page-aware recursive text chunking."""

from collections.abc import Iterable

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
STRATEGY = "recursive-character-page-aware"


def _split_piece(text: str, limit: int) -> list[str]:
    """Recursively split text at increasingly smaller natural separators."""
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []

    for separator in ("\n\n", "\n", ". ", " "):
        parts = text.split(separator)
        if len(parts) == 1:
            continue
        result: list[str] = []
        current = ""
        for part in parts:
            candidate = f"{current}{separator if current else ''}{part}".strip()
            if len(candidate) <= limit:
                current = candidate
            else:
                if current:
                    result.extend(_split_piece(current, limit))
                current = part
        if current:
            result.extend(_split_piece(current, limit))
        return result

    return [text[start : start + limit] for start in range(0, len(text), limit)]


def chunk_pages(pages: Iterable[tuple[int, str]]) -> list[dict[str, int | str]]:
    """Return max-size chunks with page numbers and bounded overlap."""
    chunks: list[dict[str, int | str]] = []
    for page_number, raw_text in pages:
        pieces = _split_piece(raw_text, CHUNK_SIZE)
        previous = ""
        for piece in pieces:
            prefix = previous[-CHUNK_OVERLAP:] if previous else ""
            text = f"{prefix}{piece}" if prefix else piece
            text = text[:CHUNK_SIZE].strip()
            if text:
                chunks.append({"page_number": page_number, "chunk_text": text})
            previous = piece
    return chunks
