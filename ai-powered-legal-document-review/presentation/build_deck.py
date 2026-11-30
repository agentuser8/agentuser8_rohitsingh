from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

OUTPUT = Path(__file__).with_name("legal-document-review.pptx")
INK = RGBColor(30, 43, 40)
TEAL = RGBColor(22, 117, 102)
CORAL = RGBColor(189, 86, 62)
PAPER = RGBColor(246, 248, 246)
MUTED = RGBColor(94, 109, 103)

SLIDES = [
    ("AI-Powered Legal Document Review", "A two-agent, retrieval-grounded workflow for synthetic legal documents.", ["Capstone project · VS Code · GitHub Copilot", "Human-reviewed output; not legal advice"]),
    ("Problem statement & proposed solution", "First-pass legal review needs to be faster, more consistent, and traceable.", ["Problem: manual review takes time and varies between reviewers.", "Risk: important terms may be missing, unclear, or hard to trace.", "Solution: a Document Analysis Agent extracts clauses and flags gaps.", "A Legal Compliance Agent retrieves fictional rules and checks those topics.", "Outcome: a cited, structured report that supports human review."]),
    ("Application architecture", "The Streamlit interface connects ingestion, two agents, local RAG, and report export.", ["UI: select a sample or upload .md, .json, .jsonl, .pdf, or .docx.", "Parser: extract text and normalize it into a document record.", "Agent 1: classify the document; extract clauses, gaps, and ambiguity signals.", "Agent 2: compare clause topics with retrieved fictional guidance.", "RAG: local TF-IDF index over six fictional JSONL reference records.", "Output: cited findings, risks, recommendations, Markdown, and JSON."]),
    ("AI agents & responsibilities", "The agents have separate roles and pass structured results from analysis to review.", ["Document Analysis Agent identifies document type and clause topics.", "It extracts clause text and flags expected omissions.", "It highlights configured ambiguous wording for human attention.", "Legal Compliance Agent searches the fictional reference corpus.", "It returns a review status, explanation, risk, and recommendation.", "Each finding retains the supporting reference ID and title."]),
    ("RAG & document retrieval", "A local TF-IDF retriever grounds compliance findings in the supplied fictional corpus.", ["Corpus: six fictional standards stored as JSONL records.", "Indexed fields: topic, title, guidance, and keywords.", "Query: clause topic plus extracted clause text, or the missing topic.", "Ranking: TF-IDF vectors scored with cosine similarity; up to two matches.", "The compliance agent prefers the matching topic and attaches its citation.", "No real statutes or confidential documents are used."]),
    ("Multi-agent workflow", "One report is assembled through a clear sequence of handoffs.", ["1. Parse one or more files into document records.", "2. Agent 1 extracts clauses, omissions, summary, and unclear passages.", "3. The workflow passes structured analysis to Agent 2.", "4. Agent 2 retrieves fictional rules and creates cited findings.", "5. The workflow assembles risks and deduplicated recommendations.", "6. Export one report as Markdown/JSON or a batch as a ZIP bundle."]),
    ("Technology stack & operating modes", "The same application works locally or with the lab's Azure deployment.", ["Python 3.10+ · Streamlit UI · scikit-learn TF-IDF retrieval.", "PyMuPDF and python-docx extract PDF and Word text.", "JSON, JSONL, and Markdown use Python's standard library.", "OpenAI SDK connects optionally to Azure AI gpt-4.1-mini.", "Local mode needs no API key; Azure mode adds model-assisted review.", "Project-local .env stores credentials; .env is excluded from Git."]),
    ("How GitHub Copilot supported development", "Copilot was used iteratively in VS Code across planning, implementation, and verification.", ["Planned agent boundaries, data flow, and project structure.", "Generated and refined parser, retrieval, agent, and Streamlit code.", "Created synthetic documents and fictional reference data.", "Used test failures and diagnostics to debug edge cases.", "Expanded tests across formats, Azure responses, UI states, and failures.", "Updated the presentation and checked the final generated deck."]),
    ("Application demonstration & testing", "The demo shows a missing-term finding grounded in a fictional source.", ["Load the Northstar synthetic service agreement in the UI.", "Review extracted clauses, ambiguity signals, and the missing governing-law topic.", "High-risk findings carry a red HIGH PRIORITY label; expand to inspect risk and citation.", "Batch report choices show filenames; multi-report batches export as ZIP.", "56 automated tests pass with 100% line and branch coverage for app.py and legal_review.", "AI assessments are color-coded but remain subject to human review."]),
]


def add_text(slide, text, x, y, width, height, size, color, bold=False, font="Aptos"):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.03)
    frame.margin_right = Inches(0.03)
    frame.margin_top = Inches(0.03)
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = font
    paragraph.font.size = Pt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color
    return box


def build():
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)
    for index, (title, subtitle, bullets) in enumerate(SLIDES, 1):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        background = slide.background.fill
        background.solid()
        background.fore_color.rgb = PAPER
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.16), Inches(7.5))
        bar.fill.solid()
        bar.fill.fore_color.rgb = TEAL
        bar.line.fill.background()
        add_text(slide, f"LEGAL REVIEW SYSTEM  /  CAPSTONE 02", 0.7, 0.48, 7.5, 0.28, 10, TEAL, True)
        add_text(slide, title, 0.7, 1.08, 11.8, 0.75, 30 if index != 1 else 34, INK, True, "Aptos Display")
        add_text(slide, subtitle, 0.72, 1.95, 11.7, 0.68, 17, MUTED)
        if index == 1:
            accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.72), Inches(3.1), Inches(1.05), Inches(0.08))
            accent.fill.solid()
            accent.fill.fore_color.rgb = CORAL
            accent.line.fill.background()
            add_text(slide, "DOCUMENT ANALYSIS  →  FICTIONAL RULE RETRIEVAL  →  CITED REVIEW", 0.72, 3.55, 11.7, 0.5, 16, TEAL, True)
            add_text(slide, "Training prototype. Not legal advice.", 0.72, 6.35, 7.0, 0.35, 13, MUTED)
        else:
            for bullet_index, bullet in enumerate(bullets):
                y = 2.85 + bullet_index * 0.67
                dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.82), Inches(y + 0.08), Inches(0.14), Inches(0.14))
                dot.fill.solid()
                dot.fill.fore_color.rgb = CORAL if bullet_index == 0 else TEAL
                dot.line.fill.background()
                add_text(slide, bullet, 1.15, y, 11.0, 0.5, 16, INK, bullet_index == 0)
        add_text(slide, f"{index:02d} / {len(SLIDES):02d}", 11.65, 7.05, 0.95, 0.25, 10, MUTED)
    presentation.save(OUTPUT)
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    build()