import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_PATH = PROJECT_ROOT / "app.py"
DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_FILES = [
    ("sample_service_agreement.md", "text/markdown"),
    ("sample_nda.json", "application/json"),
    ("sample_documents.jsonl", "application/jsonl"),
    ("sample_consulting_agreement.pdf", "application/pdf"),
    ("sample_equipment_services.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
]


@pytest.fixture
def app(monkeypatch):
    for name in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "<test-endpoint>")
    monkeypatch.setenv("AZURE_AI_KEY", "<test-key>")
    return AppTest.from_file(str(APP_PATH)).run(timeout=30)


def test_app_initial_state_shows_all_samples_and_empty_review(app):
    assert not app.exception
    assert app.segmented_control[0].value == "Built-in sample"
    assert app.selectbox[0].options == [
        "Service agreement (.md)",
        "Mutual NDA (.json)",
        "Purchase terms (.jsonl)",
        "Consulting agreement (.pdf)",
        "Equipment services agreement (.docx)",
    ]
    assert len(app.info) == 1


@pytest.mark.parametrize("filename, mime_type", SAMPLE_FILES)
def test_app_uploads_and_reviews_each_supported_format(app, filename, mime_type):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    app.file_uploader[0].upload(filename, (DATA_DIR / filename).read_bytes(), mime_type).run(timeout=30)

    assert any("1 document(s) ready for review." in caption.value for caption in app.caption)
    app.button[0].click().run(timeout=30)
    assert any("Review complete for 1 document(s)." in status.value for status in app.success)
    assert not app.exception


def test_app_handles_empty_and_invalid_uploads(app):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    assert app.button[0].disabled
    assert len(app.info) == 1

    app.file_uploader[0].upload("broken.pdf", b"not a PDF", "application/pdf").run(timeout=30)
    assert any("Skipped broken.pdf" in item.value for item in app.warning)
    assert app.button[0].disabled


def test_app_keeps_valid_files_when_another_upload_is_invalid(app):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    app.file_uploader[0].set_value([
        ("broken.pdf", b"not a PDF", "application/pdf"),
        ("valid.md", b"# Valid synthetic agreement\n\nPayment is due in 30 days.", "text/markdown"),
    ]).run(timeout=30)

    assert any("Skipped broken.pdf" in item.value for item in app.warning)
    assert any("1 document(s) ready for review." in item.value for item in app.caption)
    assert app.text_area[0].value.startswith("# Valid synthetic agreement")
    assert not app.button[0].disabled
    app.button[0].click().run(timeout=30)
    assert any("Review complete for 1 document(s)." in item.value for item in app.success)


def test_app_selects_between_multiple_uploaded_documents(app):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    first = {"title": "Same agreement", "content": "Payment is due within 30 days."}
    second = {"title": "Same agreement", "content": "Confidential information must be protected."}
    app.file_uploader[0].set_value([
        ("payment.json", json.dumps(first).encode(), "application/json"),
        ("confidentiality.json", json.dumps(second).encode(), "application/json"),
    ]).run(timeout=30)
    assert app.selectbox[0].options == [
        "Same agreement · payment.json",
        "Same agreement · confidentiality.json",
    ]
    app.selectbox[0].set_value("Same agreement · confidentiality.json").run(timeout=30)
    assert "Confidential information" in app.text_area[0].value
    assert "Payment is due" not in app.text_area[0].value
    app.button[0].click().run(timeout=30)

    assert any("Review complete for 2 document(s)." in status.value for status in app.success)
    assert len(app.selectbox) == 2
    assert any(button.label == "Download all reports (.zip)" for button in app.download_button)
    assert app.selectbox[1].options == [
        "Same agreement · payment.json",
        "Same agreement · confidentiality.json",
    ]
    app.selectbox[1].set_value("Same agreement · confidentiality.json").run(timeout=30)
    assert app.selectbox[1].value == "Same agreement · confidentiality.json"


def test_app_disambiguates_repeated_titles_from_same_file(app):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    records = [
        {"title": "Repeated agreement", "content": "Payment is due within 30 days."},
        {"title": "Repeated agreement", "content": "Termination requires written notice."},
    ]
    content = "\n".join(json.dumps(record) for record in records).encode()
    app.file_uploader[0].upload("records.jsonl", content, "application/jsonl").run(timeout=30)
    app.button[0].click().run(timeout=30)

    assert app.selectbox[0].options == [
        "Repeated agreement · records.jsonl · Record records-1 (1)",
        "Repeated agreement · records.jsonl · Record records-2 (2)",
    ]


def test_app_truncates_long_document_preview(app):
    app.segmented_control[0].set_value("Upload files").run(timeout=30)
    content = ("# Long synthetic agreement\n\n" + "Long sample clause. " * 400).encode()
    app.file_uploader[0].upload("long.md", content, "text/markdown").run(timeout=30)

    assert any("Preview truncated" in caption.value for caption in app.caption)
    assert len(app.text_area[0].value) == 5000


@pytest.mark.parametrize(
    ("model_status", "expected_class"),
    [
        ("Compliant", "compliant"),
        ("Non-compliant", "non-compliant"),
        ("Unclear", "review"),
    ],
)
def test_app_uses_azure_mode_with_mocked_model(monkeypatch, model_status, expected_class):
    class FakeAzureChat:
        def ask_json(self, system_prompt, user_prompt):
            if "document analysis assistant" in system_prompt:
                return {
                    "summary": "Model summary.",
                    "document_type": "Synthetic contract",
                    "clauses": [],
                    "missing_clauses": ["payment"],
                    "unclear_clauses": [],
                }
            return {"status": model_status, "explanation": "Grounded explanation.", "risk": "High"}

    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "")
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("AZURE_AI_KEY", "test-key")
    monkeypatch.setattr("legal_review.llm.AzureChat.from_env", classmethod(lambda cls: FakeAzureChat()))

    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)
    app.button[0].click().run(timeout=30)

    assert any("Review complete" in item.value for item in app.success)
    assert any("Azure AI + local RAG" in item.value for item in app.markdown)
    assert any("No recognized clauses" in item.value for item in app.info)
    assert any(metric.label == "Priority reviews" and str(metric.value) == "1" for metric in app.metric)
    assert any(f"model-assessment--{expected_class}" in item.value for item in app.markdown)
    assert any(expander.label.startswith("[HIGH PRIORITY]") for expander in app.expander)
    assert any("priority-marker" in item.value for item in app.markdown)
    assert not app.exception


def test_app_handles_review_with_no_grounded_findings(monkeypatch):
    class NoFindingAzureChat:
        def ask_json(self, system_prompt, user_prompt):
            if "document analysis assistant" in system_prompt:
                return {
                    "summary": "Synthetic document summary.",
                    "document_type": "Synthetic memo",
                    "clauses": [],
                    "missing_clauses": [],
                    "unclear_clauses": [],
                }
            raise AssertionError("No compliance call is expected without a supported topic.")

    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "")
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("AZURE_AI_KEY", "test-key")
    monkeypatch.setattr("legal_review.llm.AzureChat.from_env", classmethod(lambda cls: NoFindingAzureChat()))

    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)
    app.button[0].click().run(timeout=30)

    assert any("Review complete" in item.value for item in app.success)
    assert any("No recognized clauses" in item.value for item in app.info)
    assert not app.exception


def test_app_clears_review_when_analysis_mode_changes(monkeypatch):
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("AZURE_AI_KEY", "test-key")
    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)
    app.toggle[0].set_value(False).run(timeout=30)
    app.button[0].click().run(timeout=30)
    assert app.success

    app.toggle[0].set_value(True).run(timeout=30)

    assert not app.success
    assert not app.exception


def test_app_reports_review_failures(monkeypatch, app):
    class FailingWorkflow:
        def __init__(self, *args, **kwargs):
            pass

        def review(self, document):
            raise RuntimeError("controlled review failure")

    monkeypatch.setattr("legal_review.workflow.LegalReviewWorkflow", FailingWorkflow)
    app.button[0].click().run(timeout=30)

    assert any("controlled review failure" in item.value for item in app.error)