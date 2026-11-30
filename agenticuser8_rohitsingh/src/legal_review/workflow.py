from __future__ import annotations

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
