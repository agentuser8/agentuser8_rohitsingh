from pathlib import Path

from legal_review.documents import parse_documents
from legal_review.workflow import LegalReviewWorkflow, report_to_markdown

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_workflow_extracts_clauses_and_cites_retrieved_rules():
    sample = PROJECT_ROOT / "data" / "sample_service_agreement.md"
    document = parse_documents(sample.name, sample.read_bytes())[0]
    workflow = LegalReviewWorkflow(PROJECT_ROOT / "data" / "fictional_rules.jsonl")

    report = workflow.review(document)
    findings = {item["topic"]: item for item in report["compliance_findings"]}

    assert "payment" in {item["name"] for item in report["clauses"]}
    assert "governing_law" in report["missing_clauses"]
    assert findings["governing_law"]["references"][0]["id"] == "FR-005"
    assert "not legal advice" in report["disclaimer"].lower()
    assert "Fictional Governing Law Standard" in report_to_markdown(report)
