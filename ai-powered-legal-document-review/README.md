# AI-Powered Legal Document Review

A training capstone that analyzes synthetic legal documents, retrieves fictional reference rules, and produces a structured review report. It is an educational demonstration, not legal advice or a substitute for qualified legal review.

## Features

- Document Analysis Agent identifies document type, extracts clause topics, flags expected clauses not detected, and surfaces configured ambiguity signals.
- Legal Compliance Agent retrieves related fictional rules with local TF-IDF search and returns cited review findings.
- A two-agent workflow assembles summaries, clauses, potential gaps, risks, recommendations, and source references.
- Streamlit interface accepts `.md`, `.json`, `.jsonl`, `.pdf`, and `.docx`, and exports Markdown or JSON reports.
- Mixed uploads keep readable documents and show a warning for each file that could not be parsed.
- Multi-document reviews can be downloaded together as a ZIP containing a Markdown and JSON report per document.
- Batch report choices include the source filename; repeated titles from the same file are distinguished by record ID.
- Five built-in synthetic examples cover all supported formats: service agreement, mutual NDA, purchase terms, consulting agreement, and equipment services agreement.
- Local mode runs without credentials. Optional Azure mode uses the lab's `gpt-4.1-mini` deployment.

## Setup

Use Python 3.10 or later. In this lab repository, use the configured Python 3.12 environment; the machine's global `python` may point to an older version.

```powershell
cd capstone-projects\legal-document-review
$python = "..\..\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
```

For standalone use, create a Python 3.10+ virtual environment in this folder and install `requirements.txt` into it.

To enable Azure AI, copy `.env.example` to `.env` and set your own values. Never commit `.env`; it is ignored by Git. The app reads credentials only from this project's `.env` or process environment.

## Run

```powershell
& $python -m streamlit run app.py
```

The app opens in a browser. Choose one of the built-in samples or upload supported files, then select **Run review**. In a mixed upload, readable documents remain available while invalid files are listed with warnings. For multiple reviewed documents, use the ZIP download to export all reports together. The sample documents and the data under `data/` are synthetic. PDFs must contain selectable text; scanned/image-only PDFs need OCR before upload.

## Test

```powershell
& $python -m pytest -q
```

Tests run locally without Azure credentials and enforce 100% line and branch coverage for the Streamlit app and `legal_review` package. The 56 tests include parser, mixed-upload, filename-aware report selection, multi-report export, topic normalization, Azure status/risk normalization, and green/red/neutral UI badges.

## Build the presentation

```powershell
& $python presentation\build_deck.py
```

The nine-slide deck is written to `presentation/legal-document-review.pptx`.

## Architecture

```text
Upload -> Document Analysis Agent -> extracted clauses / gaps
                                  -> Legal Compliance Agent -> TF-IDF retrieval over fictional rules
                                  -> cited findings -> structured report / Markdown / JSON
```

Azure mode lets both agents call `gpt-4.1-mini`; retrieval remains local and every compliance finding is paired with a retrieved fictional reference. Local mode uses transparent, rule-based extraction and review labels so the demo remains runnable offline.

## Project layout

```text
app.py
src/legal_review/       agents, parsing, retrieval, workflow, models
data/                   synthetic documents and fictional references
tests/                  offline unit and workflow tests
presentation/           PowerPoint source and generated deck
screenshots/            application and VS Code screenshots
```

## Safety and limitations

- Use synthetic documents and fictional rules only; never upload confidential or real client documents.
- PDF parsing extracts selectable text only; OCR is not included.
- Retrieved rules are fictional training references, not statements of real law.
- Azure model assessments are labeled for human review, and findings are only emitted when a matching fictional reference is retrieved.
- AI assessment badges are color-coded; the priority metric counts normalized High/Critical risk values and local elevated-review findings.
- High-priority items are marked in the finding title and again inside the expanded review details.
- Automated extraction can miss clauses or misread context. Findings require qualified human review.
- The application does not provide legal advice or determine actual legal compliance.
- Do not place API keys in source code, screenshots, reports, or version control.