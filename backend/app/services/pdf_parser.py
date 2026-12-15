import asyncio
from dataclasses import dataclass
from pathlib import Path
import re
from statistics import median
from typing import List, Optional
import fitz  # PyMuPDF


HEADING_PATTERN = re.compile(
    r"^(?:(?:\d+\.)+\d*\s+|[A-Z][A-Z0-9\s\-/&]{3,60}$|Section\s+\d+)",
    re.IGNORECASE,
)


@dataclass
class ParsedChunk:
    """Single structure-aware text chunk extracted from a PDF."""
    chunk_index: int
    section_title: str
    content: str
    page_start: int
    page_end: int


@dataclass
class ParsedDocument:
    """Complete extraction result returned by the PDF parser."""
    page_count: int
    raw_text: str
    chunks: List[ParsedChunk]
    sections_detected: List[str]


def _normalize_whitespace(text: str) -> str:
    """Collapse noisy line breaks and extra spaces while preserving paragraph breaks."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _detect_body_font_size(doc: fitz.Document) -> float:
    """Estimate typical body font size using the median span size across sampled pages."""
    sizes: List[float] = []
    for page_idx in range(min(len(doc), 10)):
        page_dict = doc[page_idx].get_text("dict")
        for block in page_dict.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("text", "").strip():
                        sizes.append(float(span.get("size", 11.0)))
    return median(sizes) if sizes else 11.0


def _split_with_overlap(text: str, max_chars: int, overlap_chars: int) -> List[str]:
    """Split long section text cleanly on word boundaries with overlap."""
    if len(text) <= max_chars:
        return [text]

    slices: List[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + max_chars, text_len)
        if end < text_len:
            # Prefer breaking on paragraph or sentence/word boundary
            break_pos = max(
                text.rfind("\n\n", start, end),
                text.rfind(". ", start, end),
                text.rfind(" ", start, end),
            )
            if break_pos > start + (max_chars // 2):
                end = break_pos + 1

        chunk = text[start:end].strip()
        if chunk:
            slices.append(chunk)

        if end >= text_len:
            break
        start = max(end - overlap_chars, start + 1)

    return slices


def parse_pdf_sync(
    file_path: str | Path,
    max_chunk_chars: int = 2400,
    chunk_overlap_chars: int = 250,
) -> ParsedDocument:
    """
    Synchronously parse a PDF using PyMuPDF (fitz) into section-aware chunks.
    Uses font-size heuristics relative to median body text + numbering patterns
    to preserve heading context across multi-page RFPs.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF file not found: {path}")

    with fitz.open(path) as doc:
        page_count = len(doc)
        body_font_size = _detect_body_font_size(doc)
        heading_threshold = body_font_size * 1.15

        sections: List[dict] = []
        current_title = "Document Overview"
        current_lines: List[str] = []
        current_page_start = 1
        current_page_end = 1
        full_pages_text: List[str] = []

        for page_num, page in enumerate(doc, start=1):
            page_dict = page.get_text("dict")
            page_text_parts: List[str] = []

            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:  # 0 = text block
                    continue

                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_text = "".join(s.get("text", "") for s in spans).strip()
                    if not line_text:
                        continue

                    page_text_parts.append(line_text)
                    max_span_size = max((float(s.get("size", body_font_size)) for s in spans), default=body_font_size)
                    is_bold = any(bool(s.get("flags", 0) & 16) for s in spans)

                    is_heading = (
                        len(line_text) <= 90
                        and (
                            max_span_size >= heading_threshold
                            or (is_bold and bool(HEADING_PATTERN.match(line_text)))
                        )
                    )

                    if is_heading and current_lines:
                        sections.append(
                            {
                                "title": current_title,
                                "text": _normalize_whitespace("\n".join(current_lines)),
                                "page_start": current_page_start,
                                "page_end": current_page_end,
                            }
                        )
                        current_title = line_text
                        current_lines = []
                        current_page_start = page_num
                        current_page_end = page_num
                    elif is_heading and not current_lines:
                        current_title = line_text
                        current_page_start = page_num
                        current_page_end = page_num
                    else:
                        current_lines.append(line_text)
                        current_page_end = page_num

            if page_text_parts:
                full_pages_text.append(f"--- Page {page_num} ---\n" + "\n".join(page_text_parts))

        if current_lines:
            sections.append(
                {
                    "title": current_title,
                    "text": _normalize_whitespace("\n".join(current_lines)),
                    "page_start": current_page_start,
                    "page_end": current_page_end,
                }
            )

        chunks: List[ParsedChunk] = []
        sections_detected: List[str] = []
        chunk_idx = 0

        for sec in sections:
            sec_text: Optional[str] = sec["text"]
            if not sec_text:
                continue

            sections_detected.append(sec["title"])
            for part in _split_with_overlap(sec_text, max_chunk_chars, chunk_overlap_chars):
                chunks.append(
                    ParsedChunk(
                        chunk_index=chunk_idx,
                        section_title=sec["title"],
                        content=part,
                        page_start=sec["page_start"],
                        page_end=sec["page_end"],
                    )
                )
                chunk_idx += 1

        return ParsedDocument(
            page_count=page_count,
            raw_text="\n\n".join(full_pages_text),
            chunks=chunks,
            sections_detected=sections_detected,
        )


async def parse_pdf(
    file_path: str | Path,
    max_chunk_chars: int = 2400,
    chunk_overlap_chars: int = 250,
) -> ParsedDocument:
    """
    Async wrapper around PyMuPDF parsing.
    Offloads CPU/disk-bound PDF decoding to a worker thread so FastAPI's
    asyncio event loop remains non-blocked during 50-page uploads.
    """
    return await asyncio.to_thread(
        parse_pdf_sync,
        file_path,
        max_chunk_chars,
        chunk_overlap_chars,
    )
