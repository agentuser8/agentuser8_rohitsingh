from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document as WordDocument

from legal_review.models import LegalDocument


def _document_from_payload(payload: Any, index: int, filename: str) -> LegalDocument:
    if not isinstance(payload, dict):
        raise ValueError(f"Document {index} must be a JSON object.")

    content = payload.get("content") or payload.get("text")
    if not content and isinstance(payload.get("sections"), list):
        content = "\n\n".join(
            str(section.get("text", "")) if isinstance(section, dict) else str(section)
            for section in payload["sections"]
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError(f"Document {index} must include non-empty 'content' or 'text'.")

    title = str(payload.get("title") or payload.get("name") or f"Document {index}")
    document_id = str(payload.get("document_id") or payload.get("id") or f"{Path(filename).stem}-{index}")
    document_type = str(payload.get("document_type") or payload.get("type") or "Unspecified")
    return LegalDocument(document_id, title, document_type, content.strip(), filename)


def _parse_pdf(filename: str, raw: bytes) -> LegalDocument:
    try:
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            content = "\n\n".join(page.get_text("text").strip() for page in pdf).strip()
            metadata = pdf.metadata or {}
            title = str(metadata.get("title") or "").strip() or Path(filename).stem
    except Exception as error:
        raise ValueError("Could not read the PDF. Verify that it is valid and not password-protected.") from error

    if not content:
        raise ValueError("No selectable text was found in the PDF. Scanned or image-only PDFs require OCR.")
    return LegalDocument(Path(filename).stem, title, "Unspecified", content, filename)


def _parse_docx(filename: str, raw: bytes) -> LegalDocument:
    try:
        document = WordDocument(BytesIO(raw))
        paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
        table_rows = [
            " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            for table in document.tables
            for row in table.rows
        ]
        content = "\n".join([*paragraphs, *[row for row in table_rows if row]]).strip()
        title = str(document.core_properties.title or "").strip() or Path(filename).stem
    except Exception as error:
        raise ValueError("Could not read the DOCX. Verify that it is a valid Word document.") from error

    if not content:
        raise ValueError("No text was found in the DOCX document.")
    return LegalDocument(Path(filename).stem, title, "Unspecified", content, filename)


def parse_documents(filename: str, raw: bytes) -> list[LegalDocument]:
    """Parse one supported legal document upload into LegalDocument records."""
    suffix = Path(filename).suffix.lower()
    if not raw.strip():
        raise ValueError("The uploaded file is empty.")
    if suffix == ".pdf":
        return [_parse_pdf(filename, raw)]
    if suffix == ".docx":
        return [_parse_docx(filename, raw)]

    text = raw.decode("utf-8-sig").strip()
    if not text:
        raise ValueError("The uploaded file is empty.")

    if suffix == ".md":
        match = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
        type_match = re.search(r"^Document type:\s*(.+)$", text, flags=re.IGNORECASE | re.MULTILINE)
        title = match.group(1).strip() if match else Path(filename).stem
        document_type = type_match.group(1).strip() if type_match else "Unspecified"
        return [LegalDocument(Path(filename).stem, title, document_type, text, filename)]

    if suffix == ".json":
        payload = json.loads(text)
        payloads = payload if isinstance(payload, list) else [payload]
    elif suffix == ".jsonl":
        payloads = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                payloads.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSON on line {line_number}: {error.msg}.") from error
    else:
        raise ValueError("Supported formats are .md, .json, .jsonl, .pdf, and .docx.")

    if not payloads:
        raise ValueError("The file contains no documents.")
    return [_document_from_payload(payload, index, filename) for index, payload in enumerate(payloads, 1)]
