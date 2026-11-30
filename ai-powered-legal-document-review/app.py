import json
import os
import sys
from collections import Counter
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
load_dotenv(PROJECT_ROOT / ".env")

from legal_review.documents import parse_documents
from legal_review.llm import AzureChat
from legal_review.workflow import (
    LegalReviewWorkflow,
    report_bundle_zip,
    report_dropdown_labels,
    report_to_markdown,
)

st.set_page_config(page_title="Legal Document Review", page_icon="L", layout="wide")
st.markdown(
    """
    <style>
    :root { --ink: #1e2b28; --muted: #64716d; --paper: #f5f7f5; --line: #dce3df;
            --teal: #167566; --coral: #bd563e; }
    .stApp { background: var(--paper); color: var(--ink); }
    [data-testid="stHeader"] { background: transparent; }
    h1, h2, h3 { color: var(--ink); letter-spacing: 0; }
    h1 { font-family: Georgia, 'Times New Roman', serif; font-weight: 500; }
    .eyebrow { color: var(--teal); font-size: .78rem; font-weight: 700; text-transform: uppercase; }
    .lede { color: var(--muted); max-width: 760px; }
    .agent-line { border-top: 1px solid var(--line); padding-top: .8rem; color: var(--muted); }
    div[data-testid="stMetric"] { background: white; border: 1px solid var(--line); border-radius: 6px; padding: 14px; }
    .stButton button[kind="primary"] { background: var(--teal); border-color: var(--teal); }
    .stButton button[kind="primary"]:hover { background: #115f54; border-color: #115f54; }
    .model-assessment { display: inline-block; margin: .15rem 0 .45rem; padding: .2rem .5rem; border: 1px solid; border-radius: 4px; font-size: .85rem; font-weight: 650; }
    .model-assessment--compliant { color: #176b3a; background: #e9f5ed; border-color: #9acbaa; }
    .model-assessment--non-compliant { color: #a1262e; background: #fae9e9; border-color: #e0a1a4; }
    .model-assessment--review { color: #765900; background: #fff5d8; border-color: #e3cf83; }
    .priority-marker { display: inline-block; margin: .15rem 0 .45rem; padding: .2rem .5rem; border: 1px solid #e0a1a4; border-radius: 4px; color: #a1262e; background: #fae9e9; font-size: .82rem; font-weight: 700; }
    div[data-testid="stDownloadButton"] button { border-color: var(--teal); color: var(--teal); }
    .disclaimer { border-left: 3px solid var(--coral); padding: .6rem .9rem; color: var(--muted); background: white; }
    </style>
    """,
    unsafe_allow_html=True,
)

references_path = PROJECT_ROOT / "data" / "fictional_rules.jsonl"
PRIORITY_RISKS = {"High", "Critical", "Elevated review priority"}
sample_documents = {
    "Service agreement (.md)": "sample_service_agreement.md",
    "Mutual NDA (.json)": "sample_nda.json",
    "Purchase terms (.jsonl)": "sample_documents.jsonl",
    "Consulting agreement (.pdf)": "sample_consulting_agreement.pdf",
    "Equipment services agreement (.docx)": "sample_equipment_services.docx",
}
has_azure = bool(
    (os.getenv("AZURE_OPENAI_ENDPOINT") or os.getenv("AZURE_AI_ENDPOINT"))
    and (os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_AI_KEY"))
    and not (os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_AI_KEY", "")).startswith("<")
)

st.markdown('<p class="eyebrow">Synthetic contract review workspace</p>', unsafe_allow_html=True)
st.title("Legal Document Review")
st.markdown(
    '<p class="lede">Extract clauses, check them against fictional reference rules, and assemble a cited review report.</p>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.subheader("Analysis mode")
    use_azure = st.toggle(
        "Use Azure AI",
        value=has_azure,
        disabled=not has_azure,
        on_change=lambda: st.session_state.pop("reports", None),
    )
    if has_azure:
        st.caption("Model: gpt-4.1-mini · Retrieval: local fictional rules")
    else:
        st.caption("Local analysis and retrieval are active. Add project credentials to enable Azure AI.")
    st.markdown("---")
    st.caption("Synthetic training content only. Human review is required.")

st.markdown("### 1. Select documents")
source = st.segmented_control(
    "Document source",
    ["Built-in sample", "Upload files"],
    default="Built-in sample",
    key="document_source",
    on_change=lambda: st.session_state.pop("reports", None),
)
documents = []
if source == "Built-in sample":
    sample_choice = st.selectbox(
        "Synthetic sample",
        list(sample_documents),
        key="sample_choice",
        on_change=lambda: st.session_state.pop("reports", None),
    )
    sample_path = PROJECT_ROOT / "data" / sample_documents[sample_choice]
    documents = parse_documents(sample_path.name, sample_path.read_bytes())
    st.caption(f"Loaded synthetic sample: {documents[0].title}")
else:
    uploads = st.file_uploader(
        "Choose one or more legal documents",
        type=["md", "json", "jsonl", "pdf", "docx"],
        accept_multiple_files=True,
        on_change=lambda: st.session_state.pop("reports", None),
    )
    upload_errors = []
    for upload in uploads or []:
        try:
            documents.extend(parse_documents(upload.name, upload.getvalue()))
        except ValueError as error:
            upload_errors.append((upload.name, str(error)))
    for filename, error in upload_errors:
        st.warning(f"Skipped {filename}: {error}")
    if documents:
        st.caption(f"{len(documents)} document(s) ready for review.")

if documents:
    st.markdown("#### Document preview")
    preview_index = 0
    if len(documents) > 1:
        preview_reports = [
            {
                "document": {
                    "id": document.document_id,
                    "title": document.title,
                    "source_filename": document.source_filename,
                }
            }
            for document in documents
        ]
        preview_labels = report_dropdown_labels(preview_reports)
        selected_preview = st.selectbox("Preview document", preview_labels)
        preview_index = preview_labels.index(selected_preview)
    preview_document = documents[preview_index]
    st.caption(f"{preview_document.source_filename} · {preview_document.document_type}")
    st.text_area(
        "Extracted document text",
        value=preview_document.content[:5000],
        height=220,
        disabled=True,
    )
    if len(preview_document.content) > 5000:
        st.caption("Preview truncated at 5,000 characters. The full extracted text will be reviewed.")

st.markdown("### 2. Run analysis")
if st.button("Run review", type="primary", disabled=not documents):
    try:
        llm = AzureChat.from_env() if use_azure else None
        workflow = LegalReviewWorkflow(references_path, llm=llm)
        with st.spinner("The document and compliance agents are reviewing your files..."):
            st.session_state["reports"] = [workflow.review(document) for document in documents]
        st.session_state["review_mode"] = "Azure AI + local RAG" if llm else "Local analysis + local RAG"
    except Exception as error:
        st.error(f"Review could not be completed: {error}")

reports = st.session_state.get("reports", [])
if reports:
    st.markdown("### 3. Review findings")
    st.success(f"Review complete for {len(reports)} document(s).")
    st.markdown(f'<p class="agent-line">Workflow: Document Analysis Agent → Legal Compliance Agent · {st.session_state["review_mode"]}</p>', unsafe_allow_html=True)
    report_index = 0
    if len(reports) > 1:
        report_labels = report_dropdown_labels(reports)
        selected_report = st.selectbox("Report", report_labels)
        report_index = report_labels.index(selected_report)
    report = reports[report_index]
    findings = report["compliance_findings"]
    high_priority = sum(item["risk"] in PRIORITY_RISKS for item in findings)
    metrics = st.columns(4)
    metrics[0].metric("Clauses found", len(report["clauses"]))
    metrics[1].metric("Potential gaps", len(report["missing_clauses"]))
    metrics[2].metric("Unclear passages", len(report["unclear_clauses"]))
    metrics[3].metric("Priority reviews", high_priority)

    st.subheader(report["document"]["title"])
    st.write(report["summary"])
    left, right = st.columns([1.15, 1])
    with left:
        st.markdown("#### Extracted clauses")
        if report["clauses"]:
            for clause in report["clauses"]:
                with st.expander(clause["name"].replace("_", " ").title(), expanded=False):
                    st.write(clause["text"])
        else:
            st.info("No recognized clauses were found.")
        st.markdown("#### Unclear language")
        if report["unclear_clauses"]:
            for passage in report["unclear_clauses"]:
                st.markdown(f"- {passage}")
        else:
            st.write("No configured ambiguity signals were detected.")
    with right:
        st.markdown("#### Compliance review")
        if findings:
            for item in findings:
                is_priority = item["risk"] in PRIORITY_RISKS
                priority_label = "[HIGH PRIORITY] " if is_priority else ""
                label = f"{priority_label}{item['topic'].replace('_', ' ').title()} · {item['status']}"
                with st.expander(label, expanded=item["status"] == "Potential gap"):
                    if is_priority:
                        st.markdown(
                            '<span class="priority-marker">HIGH PRIORITY REVIEW</span>',
                            unsafe_allow_html=True,
                        )
                    if item.get("model_assessment"):
                        assessment_class = {
                            "Compliant": "compliant",
                            "Non-compliant": "non-compliant",
                        }.get(item["model_assessment"], "review")
                        st.markdown(
                            f'<span class="model-assessment model-assessment--{assessment_class}">'
                            f'AI assessment: {item["model_assessment"]}</span>',
                            unsafe_allow_html=True,
                        )
                    st.write(item["explanation"])
                    st.markdown(f"**Risk:** {item['risk']}")
                    st.markdown(f"**Recommendation:** {item['recommendation']}")
                    st.caption("Fictional references: " + ", ".join(ref["id"] + " · " + ref["title"] for ref in item["references"]))
        if report["missing_clauses"]:
            st.markdown("**Missing clause topics:** " + ", ".join(topic.replace("_", " ") for topic in report["missing_clauses"]))

    export_columns = st.columns(3 if len(reports) > 1 else 2)
    markdown_report = report_to_markdown(report)
    with export_columns[0]:
        st.download_button("Download Markdown report", markdown_report, file_name="legal-review-report.md", mime="text/markdown")
    with export_columns[1]:
        st.download_button("Download JSON report", json.dumps(report, indent=2), file_name="legal-review-report.json", mime="application/json")
    if len(reports) > 1:
        with export_columns[2]:
            st.download_button(
                "Download all reports (.zip)",
                report_bundle_zip(reports),
                file_name="legal-review-reports.zip",
                mime="application/zip",
            )
    st.markdown(f'<p class="disclaimer">{report["disclaimer"]}</p>', unsafe_allow_html=True)
else:
    st.info("Choose a built-in sample or upload synthetic legal documents, then run the review.")