from __future__ import annotations

import io
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

from legal_review.agents import DocumentAnalysisAgent, LegalComplianceAgent
from legal_review.llm import AzureChat
from legal_review.models import LegalDocument
from legal_review.retrieval import ReferenceRetriever


class LegalReviewWorkflow:
    """Runs document analysis, grounded compliance review, and report assembly."""

    def __init__(self, references_path: Path, llm: AzureChat | None = None):
        self.analysis_agent = DocumentAnalysisAgent(llm)
        self.compliance_agent = LegalComplianceAgent(ReferenceRetriever(references_path), llm)

    def review(self, document: LegalDocument) -> dict:
        analysis = self.analysis_agent.analyze(document)
        findings = self.compliance_agent.evaluate(analysis)
        return {
            "document": {
                "id": document.document_id,
                "title": document.title,
                "declared_type": document.document_type,
                "analyzed_type": analysis["document_type"],
                "source_filename": document.source_filename or document.document_id,
            },
            "summary": analysis["summary"],
            "clauses": analysis["clauses"],
            "missing_clauses": analysis["missing_clauses"],
            "unclear_clauses": analysis["unclear_clauses"],
            "compliance_findings": findings,
            "recommendations": list(dict.fromkeys(item["recommendation"] for item in findings)),
            "disclaimer": "Training demonstration using synthetic documents and fictional references. Not legal advice.",
        }


def report_to_markdown(report: dict) -> str:
    document = report["document"]
    lines = [
        f"# Legal review: {document['title']}",
        "",
        f"**Document type:** {document['analyzed_type']}",
        "",
        "## Summary",
        report["summary"],
        "",
        "## Extracted clauses",
    ]
    lines.extend(f"- **{item['name'].replace('_', ' ').title()}:** {item['text']}" for item in report["clauses"])
    lines.extend(["", "## Potential gaps", ""])
    lines.extend(f"- {topic.replace('_', ' ').title()}" for topic in report["missing_clauses"])
    lines.extend(["", "## Compliance review", ""])
    for item in report["compliance_findings"]:
        citations = ", ".join(f"{ref['id']} - {ref['title']}" for ref in item["references"])
        lines.append(f"- **{item['topic'].replace('_', ' ').title()} - {item['status']}** ({citations}): {item['explanation']} {item['recommendation']}")
    lines.extend(["", "## Unclear language", ""])
    lines.extend(f"- {text}" for text in report["unclear_clauses"])
    lines.extend(["", f"> {report['disclaimer']}"])
    return "\n".join(lines).strip() + "\n"


def report_bundle_zip(reports: list[dict]) -> bytes:
    """Return Markdown and JSON exports for each report in a safe ZIP archive."""
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for index, report in enumerate(reports, start=1):
            title = str(report["document"].get("title") or "").lower()
            slug = re.sub(r"[^a-z0-9]+", "-", title).strip("-") or f"document-{index}"
            stem = f"{index:02d}-{slug}"
            archive.writestr(f"{stem}.md", report_to_markdown(report))
            archive.writestr(
                f"{stem}.json",
                json.dumps(report, indent=2, ensure_ascii=False),
            )
    return bundle.getvalue()


def report_dropdown_labels(reports: list[dict]) -> list[str]:
    base_labels = []
    for report in reports:
        document = report["document"]
        title = str(document.get("title") or document.get("id") or "Untitled document")
        source_filename = str(document.get("source_filename") or document.get("id") or "Unknown source")
        base_labels.append(f"{title} · {source_filename}")

    label_counts = Counter(base_labels)
    return [
        f"{label} · Record {reports[index]['document'].get('id') or index + 1} ({index + 1})"
        if label_counts[label] > 1
        else label
        for index, label in enumerate(base_labels)
    ]
