"""Story ingestion: TXT, Markdown, DOCX and PDF, with clear failures."""

from __future__ import annotations

import pytest

from comic_factory.inputs import InputError, read_document


def test_reads_utf8_text_and_derives_a_title(tmp_path):
    path = tmp_path / "the_test_tale.txt"
    path.write_text("Once upon a time.\n\nThere was a test.", encoding="utf-8")
    text, title = read_document(path)
    assert "Once upon a time." in text
    assert title == "The Test Tale"


def test_reads_windows_1252(tmp_path):
    path = tmp_path / "quoted.txt"
    path.write_bytes("“Curly quotes” and café".encode("cp1252"))
    text, _title = read_document(path)
    assert "Curly quotes" in text and "café" in text


def test_reads_docx_paragraphs(tmp_path):
    from docx import Document

    path = tmp_path / "story.docx"
    document = Document()
    document.add_paragraph("The first paragraph.")
    document.add_paragraph("The second paragraph.")
    document.save(path)
    text, title = read_document(path)
    assert "The first paragraph." in text and "The second paragraph." in text
    assert title == "Story"


def test_empty_pdf_reports_no_extractable_text(tmp_path):
    from pypdf import PdfWriter

    path = tmp_path / "scanned.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(InputError, match="no extractable text"):
        read_document(path)


def test_unsupported_suffix_is_refused(tmp_path):
    path = tmp_path / "story.rtf"
    path.write_text("hello", encoding="utf-8")
    with pytest.raises(InputError, match="unsupported file type"):
        read_document(path)


def test_empty_file_is_refused(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("   \n", encoding="utf-8")
    with pytest.raises(InputError, match="is empty"):
        read_document(path)
