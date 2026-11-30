import json
from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from docx import Document as WordDocument

from legal_review.documents import parse_documents

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def test_parse_markdown_upload():
    documents = parse_documents("agreement.md", b"# Sample Agreement\n\nPayment is due in 30 days.")
    assert documents[0].title == "Sample Agreement"
    assert documents[0].content.startswith("# Sample Agreement")
    assert documents[0].document_type == "Unspecified"


def test_parse_json_and_jsonl_uploads():
    payload = {"id": "a1", "title": "A", "type": "NDA", "content": "Confidential text."}
    json_documents = parse_documents("batch.json", json.dumps([payload]).encode())
    jsonl_documents = parse_documents("batch.jsonl", (json.dumps(payload) + "\n").encode())
    assert json_documents[0].document_id == jsonl_documents[0].document_id == "a1"
    batch = parse_documents("batch.jsonl", b'{"content":"one"}\n\n{"content":"two"}')
    assert [document.content for document in batch] == ["one", "two"]


def test_parse_json_sections_and_default_metadata():
    payload = {"sections": [{"text": "First section."}, "Second section."]}
    document = parse_documents("sectioned.json", json.dumps(payload).encode())[0]

    assert document.document_id == "sectioned-1"
    assert document.title == "Document 1"
    assert document.document_type == "Unspecified"
    assert document.content == "First section.\n\nSecond section."


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([42], "must be a JSON object"),
        ({"title": "No content"}, "must include non-empty"),
        ({"content": "  "}, "must include non-empty"),
    ],
)
def test_reject_invalid_json_document_shapes(payload, message):
    with pytest.raises(ValueError, match=message):
        parse_documents("invalid.json", json.dumps(payload).encode())


def test_reject_malformed_json_and_jsonl_with_line_number():
    with pytest.raises(json.JSONDecodeError):
        parse_documents("invalid.json", b"{")
    with pytest.raises(ValueError, match="line 2"):
        parse_documents("invalid.jsonl", b'{"content":"ok"}\n{bad json}')


def test_reject_empty_or_blank_uploads():
    with pytest.raises(ValueError, match="uploaded file is empty"):
        parse_documents("empty.md", b" \n")
    with pytest.raises(ValueError, match="uploaded file is empty"):
        parse_documents("blank.jsonl", b"\n \n")
    with pytest.raises(ValueError, match="uploaded file is empty"):
        parse_documents("bom.md", b"\xef\xbb\xbf")
    with pytest.raises(ValueError, match="contains no documents"):
        parse_documents("empty.json", b"[]")


def test_reject_unsupported_extension():
    with pytest.raises(ValueError, match="Supported formats"):
        parse_documents("agreement.txt", b"content")


def test_all_builtin_sample_documents_parse():
    sample_paths = sorted(DATA_DIR.glob("sample_*.*"))
    documents = [
        document
        for path in sample_paths
        for document in parse_documents(path.name, path.read_bytes())
    ]

    assert len(sample_paths) == 5
    assert len(documents) == 5
    assert {document.source_filename for document in documents} == {path.name for path in sample_paths}


def test_parse_pdf_upload():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Payment is due within 30 days.")
    raw = pdf.tobytes()
    pdf.close()

    documents = parse_documents("terms.pdf", raw)

    assert documents[0].title == "terms"
    assert "Payment is due" in documents[0].content


def test_reject_invalid_pdf_upload():
    with pytest.raises(ValueError, match="valid and not password-protected"):
        parse_documents("invalid.pdf", b"not a PDF")


def test_reject_scanned_pdf_without_extractable_text():
    pdf = pymupdf.open()
    pdf.new_page()
    raw = pdf.tobytes()
    pdf.close()

    with pytest.raises(ValueError, match="require OCR"):
        parse_documents("scan.pdf", raw)


def test_reject_invalid_and_empty_docx_uploads():
    with pytest.raises(ValueError, match="valid Word document"):
        parse_documents("invalid.docx", b"not a Word document")

    word_document = WordDocument()
    buffer = BytesIO()
    word_document.save(buffer)
    with pytest.raises(ValueError, match="No text was found"):
        parse_documents("empty.docx", buffer.getvalue())


def test_parse_docx_paragraphs_and_tables():
    word_document = WordDocument()
    word_document.core_properties.title = "Sample Word Agreement"
    word_document.add_paragraph("Confidentiality obligations continue for two years.")
    table = word_document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Invoice"
    table.cell(0, 1).text = "Due within 30 days"
    buffer = BytesIO()
    word_document.save(buffer)

    documents = parse_documents("terms.docx", buffer.getvalue())

    assert documents[0].title == "Sample Word Agreement"
    assert "Confidentiality obligations" in documents[0].content
    assert "Invoice | Due within 30 days" in documents[0].content


def test_parse_docx_without_properties_and_with_empty_table_cells():
    word_document = WordDocument()
    word_document.add_paragraph("A synthetic service clause.")
    table = word_document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Term"
    buffer = BytesIO()
    word_document.save(buffer)

    document = parse_documents("fallback-title.docx", buffer.getvalue())[0]

    assert document.title == "fallback-title"
    assert "Term" in document.content
