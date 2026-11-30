import json
import zipfile
from io import BytesIO
from pathlib import Path

from legal_review.documents import parse_documents
from legal_review.workflow import (
    LegalReviewWorkflow,
    report_bundle_zip,
    report_dropdown_labels,
    report_to_markdown,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_workflow_extracts_clauses_and_cites_retrieved_rules():
    sample = PROJECT_ROOT / "data" / "sample_service_agreement.md"
    document = parse_documents(sample.name, sample.read_bytes())[0]
    workflow = LegalReviewWorkflow(PROJECT_ROOT / "data" / "fictional_rules.jsonl")

    report = workflow.review(document)
    findings = {item["topic"]: item for item in report["compliance_findings"]}

    assert "payment" in {item["name"] for item in report["clauses"]}
    assert report["document"]["source_filename"] == sample.name
    assert "governing_law" in report["missing_clauses"]
    assert findings["governing_law"]["references"][0]["id"] == "FR-005"
    assert "not legal advice" in report["disclaimer"].lower()
    assert "Fictional Governing Law Standard" in report_to_markdown(report)


def test_report_bundle_contains_sanitized_unique_markdown_and_json_files():
    report = {
        "document": {"title": "../../Agreement: One", "analyzed_type": "Synthetic"},
        "summary": "Synthetic summary.",
        "clauses": [],
        "missing_clauses": [],
        "compliance_findings": [],
        "unclear_clauses": [],
        "disclaimer": "Synthetic test only.",
    }
    bundle = report_bundle_zip([report, report])

    with zipfile.ZipFile(BytesIO(bundle)) as archive:
        names = archive.namelist()
        assert names == [
            "01-agreement-one.md",
            "01-agreement-one.json",
            "02-agreement-one.md",
            "02-agreement-one.json",
        ]
        assert "Synthetic summary." in archive.read(names[0]).decode("utf-8")
        assert json.loads(archive.read(names[1]))["document"]["title"] == "../../Agreement: One"


def test_report_bundle_supports_empty_title_and_empty_report_list():
    report = {
        "document": {"title": "", "analyzed_type": "Synthetic"},
        "summary": "Summary.",
        "clauses": [],
        "missing_clauses": [],
        "compliance_findings": [],
        "unclear_clauses": [],
        "disclaimer": "Synthetic test only.",
    }
    with zipfile.ZipFile(BytesIO(report_bundle_zip([report]))) as archive:
        assert archive.namelist() == ["01-document-1.md", "01-document-1.json"]
    with zipfile.ZipFile(BytesIO(report_bundle_zip([]))) as archive:
        assert archive.namelist() == []


def test_report_dropdown_labels_include_filename_and_legacy_id_fallback():
    reports = [
        {"document": {"id": "one", "title": "Agreement", "source_filename": "one.pdf"}},
        {"document": {"id": "two", "title": "Agreement", "source_filename": "two.pdf"}},
        {"document": {"id": "legacy", "title": "Old Agreement"}},
    ]

    assert report_dropdown_labels(reports) == [
        "Agreement · one.pdf",
        "Agreement · two.pdf",
        "Old Agreement · legacy",
    ]


def test_report_dropdown_labels_disambiguate_repeated_legacy_records():
    reports = [
        {"document": {"id": "same-1", "title": "Same", "source_filename": "batch.jsonl"}},
        {"document": {"id": "same-2", "title": "Same", "source_filename": "batch.jsonl"}},
        {"document": {"title": "", "source_filename": ""}},
    ]

    assert report_dropdown_labels(reports) == [
        "Same · batch.jsonl · Record same-1 (1)",
        "Same · batch.jsonl · Record same-2 (2)",
        "Untitled document · Unknown source",
    ]
