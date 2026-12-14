from pathlib import Path

import pytest

from app.ingestion.pdf import (
    ExtractedPage,
    PDFExtraction,
    chunk_classified_extraction,
)
from app.ingestion.sections import (
    ContentType,
    ExtractedLine,
    classify_pdf_sections,
    content_type_for_heading,
    is_bibliographic_query,
)


def line(
    text: str,
    y: float,
    *,
    x0: float = 60,
    x1: float = 550,
    bold: bool = False,
    size: float = 10,
) -> ExtractedLine:
    return ExtractedLine(text, x0, y, x1, y + 12, size, bold)


def extraction(*pages: tuple[ExtractedLine, ...]) -> PDFExtraction:
    return PDFExtraction(
        source_path=Path("fixture.pdf"),
        content_hash="a" * 64,
        page_count=len(pages),
        pages=tuple(ExtractedPage(i, i + 1, "", lines, 612, 792) for i, lines in enumerate(pages)),
        empty_text_pages=(),
        replacement_character_pages=(),
    )


def test_bibliography_start_midpage_continues_and_stops_at_appendix() -> None:
    parsed = extraction(
        (
            line("Role assignment balances agent qualifications and role requirements.", 100),
            line("REFERENCES", 350, x0=250, x1=360, bold=True),
            line("[1] Smith, A. (2020). Collaboration in teams. Journal, 4(2), 10-20.", 380),
        ),
        (line("[2] Lee, B. (2021). Role allocation. doi:10.1234/example", 100),),
        (
            line("APPENDIX A", 100, x0=250, x1=360, bold=True),
            line("Additional role-qualification tables.", 130),
        ),
    )

    segments = classify_pdf_sections(parsed)

    assert [(item.pdf_page_number, item.content_type) for item in segments] == [
        (1, ContentType.MAIN_CONTENT),
        (1, ContentType.BIBLIOGRAPHY),
        (2, ContentType.BIBLIOGRAPHY),
        (3, ContentType.MAIN_CONTENT),
    ]
    assert segments[0].text.startswith("Role assignment")
    assert segments[1].text.startswith("REFERENCES")
    assert segments[2].pdf_page_number == 2
    assert segments[3].section_heading == "Appendix"


def test_multicolumn_heading_and_entries_follow_reading_order() -> None:
    parsed = extraction(
        (
            line("Introduction to role allocation.", 80, x0=60, x1=260),
            line("The method supports cooperative work.", 120, x0=60, x1=260),
            line("REFERENCES", 300, x0=60, x1=180, bold=True),
            line("[1] Author A. (2020). First cited work.", 330, x0=60, x1=260),
            line("[2] Author B. (2021). Second cited work.", 360, x0=60, x1=260),
            line("[3] Author C. (2022). Third cited work.", 100, x0=330, x1=550),
            line("[4] Author D. (2023). Fourth cited work.", 140, x0=330, x1=550),
            line("[5] Author E. (2024). Fifth cited work.", 180, x0=330, x1=550),
        ),
    )

    segments = classify_pdf_sections(parsed)

    assert len(segments) == 2
    assert segments[0].content_type == ContentType.MAIN_CONTENT
    assert segments[1].content_type == ContentType.BIBLIOGRAPHY
    assert "[3] Author C." in segments[1].text
    assert segments[1].text.index("[1] Author A.") < segments[1].text.index("[3] Author C.")


def test_bibliography_heading_at_page_end_uses_next_page_entry_signal() -> None:
    parsed = extraction(
        (
            line("Discussion concludes here.", 690),
            line("REFERENCES", 740, x0=250, x1=360, bold=True),
        ),
        (line("[1] Author, A. (2023). A cited work. Journal, 4(1), 1-5.", 100),),
    )

    segments = classify_pdf_sections(parsed)

    assert segments[-2].content_type == ContentType.BIBLIOGRAPHY
    assert segments[-2].text == "REFERENCES"
    assert segments[-1].content_type == ContentType.BIBLIOGRAPHY


def test_contents_page_reference_row_does_not_start_bibliography() -> None:
    parsed = extraction(
        (
            line("Contents", 40, x0=60, x1=160, size=10),
            line("Chapter 1", 90, x0=60, x1=150, size=10),
            line("References", 150, x0=100, x1=170, size=10),
            line("2021 edition", 175, x0=100, x1=190, size=10),
            line("Index", 200, x0=60, x1=110, size=10),
        ),
        (line("Chapter text begins here.", 100),),
    )

    segments = classify_pdf_sections(parsed)

    assert segments
    assert all(segment.content_type == ContentType.MAIN_CONTENT for segment in segments)


def test_only_final_book_references_are_excluded() -> None:
    parsed = extraction(
        (
            line("Chapter 1", 60, bold=True, size=14),
            line("Chapter one body text.", 100),
            line("References", 350, x0=250, x1=360, bold=True, size=14),
            line("[1] First chapter source (2020). Journal, 1(2), 1-8.", 380),
        ),
        (
            line("Exercises", 100, x0=250, x1=360, bold=True, size=14),
            line("Chapter two content.", 130),
        ),
        (
            line("Chapter 2", 60, bold=True, size=14),
            line("Chapter two body text.", 100),
            line("References", 350, x0=250, x1=360, bold=True, size=14),
            line("[2] Final book source (2021). Journal, 2(3), 9-16.", 380),
        ),
    )

    segments = classify_pdf_sections(parsed)

    assert [(item.pdf_page_number, item.content_type) for item in segments] == [
        (1, ContentType.MAIN_CONTENT),
        (2, ContentType.MAIN_CONTENT),
        (3, ContentType.MAIN_CONTENT),
        (3, ContentType.BIBLIOGRAPHY),
    ]


def test_pages_without_layout_metadata_are_preserved_as_unknown() -> None:
    parsed = PDFExtraction(
        source_path=Path("legacy.pdf"),
        content_hash="b" * 64,
        page_count=1,
        pages=(ExtractedPage(0, 1, "Legacy extracted text without layout lines."),),
        empty_text_pages=(),
        replacement_character_pages=(),
    )

    segments = classify_pdf_sections(parsed)
    chunks = chunk_classified_extraction(parsed)

    assert segments[0].content_type == ContentType.UNKNOWN
    assert chunks[0].content_type == ContentType.UNKNOWN
    assert chunks[0].text == "Legacy extracted text without layout lines."


@pytest.mark.parametrize(
    "heading,expected",
    [
        ("2. References", "references"),
        ("Bibliography", "bibliography"),
        ("Works Cited", "works cited"),
        ("Literature Cited", "literature cited"),
        ("参考文献", "参考文献"),
    ],
)
def test_supported_heading_labels_are_classified(heading: str, expected: str) -> None:
    assert content_type_for_heading(heading) == ContentType.BIBLIOGRAPHY
    assert expected


def test_references_in_prose_or_unstyled_heading_are_not_bibliography() -> None:
    prose = extraction(
        (
            line("References to role requirements appear throughout this discussion.", 100),
            line("A short body paragraph follows.", 130),
        ),
    )
    unstyled = extraction(
        (
            line("Main text before the heading.", 100),
            line("References", 300, x0=60, x1=145),
            line("A regular sentence that merely follows that word.", 330),
        ),
    )

    assert all(
        item.content_type == ContentType.MAIN_CONTENT for item in classify_pdf_sections(prose)
    )
    assert all(
        item.content_type == ContentType.MAIN_CONTENT for item in classify_pdf_sections(unstyled)
    )


def test_chunking_never_mixes_main_and_bibliography_and_keeps_pages() -> None:
    parsed = extraction(
        (
            line("body " * 360, 100, x0=60, x1=550),
            line("REFERENCES", 500, x0=250, x1=360, bold=True),
            line("[1] Author, A. (2022). A long citation. Journal, 10(1), 1-9.", 530),
        ),
        (line("[2] Author, B. (2023). Another citation. Journal, 11(1), 1-9.", 100),),
    )

    chunks = chunk_classified_extraction(parsed, target_words=100, overlap_words=10)

    assert {item.content_type for item in chunks} == {
        ContentType.MAIN_CONTENT,
        ContentType.BIBLIOGRAPHY,
    }
    assert all(item.pdf_page_number in {1, 2} for item in chunks)
    assert all(
        item.section_index == 0 for item in chunks if item.content_type == ContentType.MAIN_CONTENT
    )
    assert all(
        item.section_index == 1 for item in chunks if item.content_type == ContentType.BIBLIOGRAPHY
    )


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Which papers does this article cite?", True),
        ("What references are listed in this paper?", True),
        ("Which papers discuss applications of E-CARGO?", False),
        ("What does Group Role Assignment mean?", False),
        ("这篇论文引用了哪些文献？", True),
    ],
)
def test_only_explicit_bibliography_questions_enable_reference_search(
    question: str, expected: bool
) -> None:
    assert is_bibliographic_query(question) is expected
