"""Conservative document-section classification for academic PDFs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from statistics import median
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from app.ingestion.pdf import ExtractedPage, PDFExtraction


class ContentType(StrEnum):
    MAIN_CONTENT = "MAIN_CONTENT"
    BIBLIOGRAPHY = "BIBLIOGRAPHY"
    UNKNOWN = "UNKNOWN"


BIBLIOGRAPHY_HEADINGS = frozenset(
    {"references", "bibliography", "works cited", "literature cited", "参考文献"}
)
_BIBLIOGRAPHY_DISPLAY_HEADINGS = {
    "references": "References",
    "bibliography": "Bibliography",
    "works cited": "Works Cited",
    "literature cited": "Literature Cited",
    "参考文献": "参考文献",
}
_BIBLIOGRAPHY_SQL_LABELS = tuple(sorted(BIBLIOGRAPHY_HEADINGS))
_SECTION_PREFIX = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*|[ivxlcdm]+|[a-z])\s*[.)\-:]\s*|"
    r"\d+(?:\.\d+)*\s+)(?P<heading>.+?)\s*$",
    re.IGNORECASE,
)
_REFERENCE_ENTRY_START = re.compile(r"^\s*(?:\[\s*\d{1,4}\s*\]|\d{1,4}[.)])\s+\S")
_REFERENCE_METADATA = re.compile(
    r"\b(?:doi\s*:|doi\.org/|vol\.?\s*\d|pp?\.\s*\d|19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)
_APPENDIX_HEADING = re.compile(
    r"^(?:appendix(?:\s+[a-z0-9]+)?|appendices|supplement(?:ary)?(?:\s+"
    r"(?:material|materials|information|appendix))?)$",
    re.IGNORECASE,
)
_BIBLIOGRAPHY_QUERY_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bwhich\s+(?:papers|publications|sources|references)\b.{0,100}\b(?:cite|cited|cites|references?)\b",
        r"\bwhat\s+(?:papers|publications|sources|references)\b.{0,100}\b(?:cite|cited|cites|references?)\b",
        r"\bwhat\s+(?:references|bibliography|sources)\s+(?:are|is)\s+(?:listed|included|provided)\b",
        r"\b(?:reference|bibliography)\s+list\b",
        r"\bwho\s+(?:does|did)\s+.+\s+cite\b",
        r"(?:引用|参考文献).{0,40}(?:哪些|什么|列出|列表)",
        r"(?:哪些|什么).{0,40}(?:论文|文献|出版物).{0,40}(?:引用|被引)",
    )
)


@dataclass(frozen=True)
class ExtractedLine:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    font_size: float
    bold: bool

    @property
    def width(self) -> float:
        return max(0.0, self.x1 - self.x0)


@dataclass(frozen=True)
class PageSegment:
    pdf_page_index: int
    pdf_page_number: int
    section_index: int
    section_heading: str | None
    content_type: ContentType
    text: str


def normalized_section_heading(text: str) -> str:
    """Normalize only a standalone heading; do not match prose occurrences."""
    value = " ".join(text.split()).strip(" .:-–—")
    match = _SECTION_PREFIX.fullmatch(value)
    if match:
        value = match.group("heading")
    return " ".join(value.strip(" .:-–—").split()).casefold()


def content_type_for_heading(heading: str | None) -> ContentType:
    if heading is None or not heading.strip():
        return ContentType.UNKNOWN
    if normalized_section_heading(heading) in BIBLIOGRAPHY_HEADINGS:
        return ContentType.BIBLIOGRAPHY
    return ContentType.MAIN_CONTENT


def is_bibliographic_query(question: str) -> bool:
    """Return true only for explicit requests about an article's cited sources."""
    return any(pattern.search(question) for pattern in _BIBLIOGRAPHY_QUERY_PATTERNS)


def _heading_features(
    lines: Sequence[ExtractedLine],
    index: int,
    following_lines: Sequence[ExtractedLine] | None = None,
) -> tuple[str, bool, bool]:
    line = lines[index]
    normalized = normalized_section_heading(line.text)
    numbered = _SECTION_PREFIX.fullmatch(" ".join(line.text.split())) is not None
    following = (
        list(lines[index + 1 : index + 7]) if following_lines is None else list(following_lines)[:6]
    )
    has_entry_signal = any(
        _REFERENCE_ENTRY_START.search(item.text) or _REFERENCE_METADATA.search(item.text)
        for item in following
    )
    return normalized, numbered, has_entry_signal


def _looks_like_structural_heading(
    lines: Sequence[ExtractedLine],
    index: int,
    page_width: float,
    page_height: float,
    body_font_size: float,
    *,
    require_entry_signal: bool,
    following_lines: Sequence[ExtractedLine] | None = None,
) -> bool:
    line = lines[index]
    heading, numbered, has_entry_signal = _heading_features(lines, index, following_lines)
    is_reference = heading in BIBLIOGRAPHY_HEADINGS
    is_appendix = bool(_APPENDIX_HEADING.fullmatch(heading))
    if not (is_reference or is_appendix):
        return False

    text_letters = [character for character in line.text if character.isalpha()]
    uppercase = bool(text_letters) and all(character.isupper() for character in text_letters)
    larger_font = body_font_size > 0 and line.font_size >= body_font_size * 1.07
    centered = abs((line.x0 + line.x1) / 2 - page_width / 2) <= page_width * 0.08
    in_body_area = page_height * 0.035 <= line.y0 <= page_height * 0.97
    structural_signals = sum((line.bold, uppercase, larger_font, numbered, centered))
    entry_signal = is_reference and has_entry_signal

    # Exact heading text alone is not enough: require independent typographic or
    # bibliographic context so ordinary prose and repeated headers stay unclassified.
    score = 2 + structural_signals + int(entry_signal) + int(in_body_area)
    if require_entry_signal and not entry_signal:
        return False
    # Repeated running headers on bibliography pages are followed by reference
    # entries too. Require a visible heading cue so they cannot replace the real
    # section boundary during the document-wide final-heading scan.
    return score >= 4 and (not require_entry_signal or structural_signals > 0)


def _has_two_columns(lines: Sequence[ExtractedLine], page_width: float) -> bool:
    if page_width <= 0:
        return False
    narrow = [line for line in lines if line.width <= page_width * 0.56]
    left = [line for line in narrow if (line.x0 + line.x1) / 2 < page_width * 0.47]
    right = [line for line in narrow if (line.x0 + line.x1) / 2 > page_width * 0.53]
    return (
        len(left) >= 3
        and len(right) >= 3
        and median(line.width for line in narrow) < page_width * 0.48
    )


def _order_column_band(lines: Sequence[ExtractedLine], page_width: float) -> list[ExtractedLine]:
    if not _has_two_columns(lines, page_width):
        return sorted(lines, key=lambda line: (line.y0, line.x0))
    left = [line for line in lines if (line.x0 + line.x1) / 2 < page_width / 2]
    right = [line for line in lines if (line.x0 + line.x1) / 2 >= page_width / 2]
    return sorted(left, key=lambda line: (line.y0, line.x0)) + sorted(
        right, key=lambda line: (line.y0, line.x0)
    )


def ordered_page_lines(page: ExtractedPage) -> list[ExtractedLine]:
    """Order two-column text column-wise, using full-width blocks as band separators."""
    lines = list(page.lines)
    if not lines:
        return []
    full_width = [line for line in lines if line.width >= page.width * 0.70]
    if not full_width:
        return _order_column_band(lines, page.width)

    anchors = sorted(full_width, key=lambda line: (line.y0, line.x0))
    output: list[ExtractedLine] = []
    previous_y = float("-inf")
    remaining = [line for line in lines if line not in full_width]
    for anchor in anchors:
        band = [line for line in remaining if previous_y < line.y0 < anchor.y0]
        output.extend(_order_column_band(band, page.width))
        remaining = [line for line in remaining if line not in band]
        output.append(anchor)
        previous_y = anchor.y1
    output.extend(_order_column_band(remaining, page.width))
    return output


def classify_pdf_sections(extraction: PDFExtraction) -> list[PageSegment]:
    """Split pages at the final high-confidence bibliography and appendix headings.

    Books can contain chapter-level reference lists and a contents page that names
    the final References page. Only the final structurally supported References
    heading starts the document-level bibliography exclusion. Unknown or legacy
    unlinked chunks remain usable by retrieval; only confirmed bibliography
    sections are filtered.
    """
    segments: list[PageSegment] = []
    current_type = ContentType.MAIN_CONTENT
    section_index = 0
    section_heading = "Main Content"

    ordered_lines_by_page = [ordered_page_lines(page) for page in extraction.pages]

    def following_lines(page_index: int, line_index: int) -> list[ExtractedLine]:
        lines = ordered_lines_by_page[page_index]
        following = list(lines[line_index + 1 : line_index + 7])
        for next_page_lines in ordered_lines_by_page[page_index + 1 : page_index + 3]:
            if len(following) >= 6:
                break
            following.extend(next_page_lines[: 6 - len(following)])
        return following

    reference_boundary: tuple[int, int] | None = None
    for page_index, page in enumerate(extraction.pages):
        lines = ordered_lines_by_page[page_index]
        is_contents_page = any(
            line.y0 <= page.height * 0.20
            and re.search(r"\bcontents\b", line.text, re.IGNORECASE)
            for line in lines
        )
        if is_contents_page:
            continue
        positive_sizes = [line.font_size for line in lines if line.font_size > 0]
        body_font_size = median(positive_sizes) if positive_sizes else 0.0
        for line_index, line in enumerate(lines):
            if normalized_section_heading(line.text) not in BIBLIOGRAPHY_HEADINGS:
                continue
            if _looks_like_structural_heading(
                lines,
                line_index,
                page.width,
                page.height,
                body_font_size,
                require_entry_signal=True,
                following_lines=following_lines(page_index, line_index),
            ):
                reference_boundary = (page_index, line_index)

    for page_index, page in enumerate(extraction.pages):
        lines = ordered_lines_by_page[page_index]
        if not lines:
            if page.text:
                segments.append(
                    PageSegment(
                        pdf_page_index=page.pdf_page_index,
                        pdf_page_number=page.pdf_page_number,
                        section_index=section_index,
                        section_heading=None,
                        content_type=ContentType.UNKNOWN,
                        text=page.text,
                    )
                )
                section_index += 1
            continue
        positive_sizes = [line.font_size for line in lines if line.font_size > 0]
        body_font_size = median(positive_sizes) if positive_sizes else 0.0
        active_lines: list[str] = []

        def flush() -> None:
            text = " ".join(" ".join(active_lines).split())
            if text:
                segments.append(
                    PageSegment(
                        pdf_page_index=page.pdf_page_index,
                        pdf_page_number=page.pdf_page_number,
                        section_index=section_index,
                        section_heading=section_heading,
                        content_type=current_type,
                        text=text,
                    )
                )
            active_lines.clear()

        for index, line in enumerate(lines):
            is_reference = reference_boundary == (page_index, index)
            is_appendix = (
                current_type == ContentType.BIBLIOGRAPHY
                and _looks_like_structural_heading(
                    lines,
                    index,
                    page.width,
                    page.height,
                    body_font_size,
                    require_entry_signal=False,
                    following_lines=following_lines(page_index, index),
                )
                and bool(_APPENDIX_HEADING.fullmatch(normalized_section_heading(line.text)))
            )
            if is_reference and current_type != ContentType.BIBLIOGRAPHY:
                flush()
                section_index += 1
                current_type = ContentType.BIBLIOGRAPHY
                section_heading = _BIBLIOGRAPHY_DISPLAY_HEADINGS[
                    normalized_section_heading(line.text)
                ]
            elif is_appendix:
                flush()
                section_index += 1
                current_type = ContentType.MAIN_CONTENT
                section_heading = "Appendix"
            active_lines.append(line.text)
        flush()
    return segments


def bibliography_sql_labels() -> tuple[str, ...]:
    """Return canonical lowercase headings used in existing `paper_sections` rows."""
    return _BIBLIOGRAPHY_SQL_LABELS
