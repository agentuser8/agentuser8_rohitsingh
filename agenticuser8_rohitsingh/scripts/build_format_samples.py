from pathlib import Path

import pymupdf
from docx import Document

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def build_pdf_sample():
    title = "Synthetic Consulting Services Agreement"
    sections = [
        "Document type: Synthetic consulting agreement",
        "Services: Alder Works will provide quarterly planning support to Meadow Foods.",
        "Payment: The customer will pay 1200 credits within 30 days of receiving an invoice.",
        "Confidentiality: Each party will protect confidential information during the agreement and for two years after it ends.",
        "Termination: Either party may terminate with 30 days written notice.",
        "Liability: Each party is responsible for direct losses caused by its deliberate misconduct.",
        "Governing law: This agreement is governed by the laws of the fictional Pine District.",
    ]
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(
        pymupdf.Rect(54, 54, 558, 750),
        title + "\n\n" + "\n\n".join(sections),
        fontsize=11,
        fontname="helv",
    )
    document.set_metadata({"title": title})
    document.save(DATA_DIR / "sample_consulting_agreement.pdf")
    document.close()


def build_docx_sample():
    document = Document()
    document.core_properties.title = "Synthetic Equipment Services Agreement"
    document.add_heading(document.core_properties.title, 0)
    document.add_paragraph("Document type: Synthetic equipment services agreement")
    for heading, text in [
        ("Service", "Birch Field Systems will maintain fictional laboratory equipment for Cedar Bay Studio."),
        ("Confidentiality", "Each party will protect confidential information and use it only to perform this agreement."),
        ("Termination", "Either party may terminate this agreement with 45 days written notice."),
        ("Liability", "Each party will be responsible for its own direct damages, subject to agreed exceptions."),
    ]:
        document.add_heading(heading, level=1)
        document.add_paragraph(text)
    document.add_heading("Service schedule", level=1)
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Service"
    table.rows[0].cells[1].text = "Response target"
    row = table.add_row().cells
    row[0].text = "Routine maintenance"
    row[1].text = "Within five business days"
    document.save(DATA_DIR / "sample_equipment_services.docx")


if __name__ == "__main__":
    build_pdf_sample()
    build_docx_sample()
    print("Created synthetic PDF and DOCX samples in data/.")