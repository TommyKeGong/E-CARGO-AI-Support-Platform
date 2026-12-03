"""PyMuPDF extraction with physical-page tracking and approximate word chunking."""

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

import pymupdf

from app.ingestion.sections import ContentType, ExtractedLine, classify_pdf_sections

TARGET_WORDS, OVERLAP_WORDS = 350, 50


class PDFIngestionError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedPage:
    pdf_page_index: int
    pdf_page_number: int
    text: str
    lines: tuple[ExtractedLine, ...] = ()
    width: float = 612.0
    height: float = 792.0


@dataclass(frozen=True)
class PDFExtraction:
    source_path: Path
    content_hash: str
    page_count: int
    pages: tuple[ExtractedPage, ...]
    empty_text_pages: tuple[int, ...]
    replacement_character_pages: tuple[int, ...]


class ClassifiedChunk(NamedTuple):
    pdf_page_index: int
    pdf_page_number: int
    text: str
    section_index: int
    section_heading: str | None
    content_type: ContentType


def clean_text(raw: str) -> str:
    return "\n".join(
        " ".join(line.split())
        for line in raw.replace("\x00", " ").replace("\r", "\n").splitlines()
        if line.strip()
    )


def extract_pdf(path: Path) -> PDFExtraction:
    try:
        doc = pymupdf.open(path)
    except Exception as error:
        raise PDFIngestionError(f"Unable to open PDF {path.name}: {error}") from error
    try:
        if not doc.page_count:
            raise PDFIngestionError(f"PDF has no pages: {path.name}")
        pages, empty, replaced = [], [], []
        for index, page in enumerate(doc):
            raw = page.get_text("text")
            text, number = clean_text(raw), index + 1
            layout = page.get_text("dict", sort=False)
            lines: list[ExtractedLine] = []
            for block in layout.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for raw_line in block.get("lines", []):
                    spans = raw_line.get("spans", [])
                    line_text = " ".join("".join(span.get("text", "") for span in spans).split())
                    if not line_text:
                        continue
                    bbox = raw_line.get("bbox", (0.0, 0.0, 0.0, 0.0))
                    lines.append(
                        ExtractedLine(
                            text=line_text,
                            x0=float(bbox[0]),
                            y0=float(bbox[1]),
                            x1=float(bbox[2]),
                            y1=float(bbox[3]),
                            font_size=max(
                                (float(span.get("size", 0.0)) for span in spans),
                                default=0.0,
                            ),
                            bold=any(
                                bool(int(span.get("flags", 0)) & 16)
                                or "bold" in str(span.get("font", "")).casefold()
                                for span in spans
                            ),
                        )
                    )
            if not text:
                empty.append(number)
            if "\ufffd" in raw:
                replaced.append(number)
            pages.append(
                ExtractedPage(
                    index,
                    number,
                    text,
                    tuple(lines),
                    float(page.rect.width),
                    float(page.rect.height),
                )
            )
    finally:
        doc.close()
    if not any(page.text for page in pages):
        raise PDFIngestionError(f"PDF has no extractable text: {path.name}")
    return PDFExtraction(
        path,
        sha256(path.read_bytes()).hexdigest(),
        len(pages),
        tuple(pages),
        tuple(empty),
        tuple(replaced),
    )


def chunk_extraction(
    extraction: PDFExtraction, target_words: int = TARGET_WORDS, overlap_words: int = OVERLAP_WORDS
) -> list[tuple[int, int, str]]:
    """Return page-bounded text chunks without exposing section metadata."""
    return [
        (chunk.pdf_page_index, chunk.pdf_page_number, chunk.text)
        for chunk in chunk_classified_extraction(extraction, target_words, overlap_words)
    ]


def chunk_classified_extraction(
    extraction: PDFExtraction,
    target_words: int = TARGET_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[ClassifiedChunk]:
    """Chunk within classified sections so no chunk straddles a bibliography boundary."""
    if target_words <= overlap_words or overlap_words < 0:
        raise ValueError("Require target_words > overlap_words >= 0")
    chunks: list[ClassifiedChunk] = []
    for segment in classify_pdf_sections(extraction):
        words, start = re.findall(r"\S+", segment.text), 0
        while start < len(words):
            end = min(start + target_words, len(words))
            chunks.append(
                ClassifiedChunk(
                    segment.pdf_page_index,
                    segment.pdf_page_number,
                    " ".join(words[start:end]),
                    segment.section_index,
                    segment.section_heading,
                    segment.content_type,
                )
            )
            if end == len(words):
                break
            start = end - overlap_words
    return chunks
