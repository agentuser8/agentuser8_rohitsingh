from pathlib import Path

from legal_review.agents import DocumentAnalysisAgent, LegalComplianceAgent
from legal_review.models import LegalDocument
from legal_review.retrieval import ReferenceRetriever

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class StubLLM:
    def __init__(self, *responses):
        self.responses = iter(responses)

    def ask_json(self, system_prompt, user_prompt):
        return next(self.responses)


class StubRetriever:
    def __init__(self, references):
        self.references = references

    def retrieve(self, query, top_k=2):
        return self.references[:top_k]


def test_local_analysis_detects_clause_topics_and_ambiguity_signals():
    content = (
        "Confidentiality applies. Payment is due monthly. Termination requires notice. "
        "Liability includes damages. Personal data remains secure. The governing law is Cedar District. "
        "The agreement renews automatically. Written notice is required. "
        "Reasonable efforts apply. Act promptly. As applicable, use best efforts and appropriate safeguards. "
        "Material changes require review."
    )
    document = LegalDocument("id", "Agreement", "Synthetic agreement", content)

    result = DocumentAnalysisAgent().analyze(document)

    assert {clause["name"] for clause in result["clauses"]} == {
        "confidentiality", "payment", "termination", "liability", "data_protection",
        "governing_law", "renewal", "notice",
    }
    assert result["missing_clauses"] == []
    assert len(result["unclear_clauses"]) == 4


def test_local_analysis_handles_no_matches_and_limits_output_lengths():
    empty_result = DocumentAnalysisAgent().analyze(LegalDocument("id", "Empty", "Unknown", ""))
    assert empty_result["summary"] == ""
    assert empty_result["clauses"] == []
    assert len(empty_result["missing_clauses"]) == 5

    long_document = LegalDocument("id", "Long", "Unknown", "Payment " + "x" * 1600 + ".")
    long_result = DocumentAnalysisAgent().analyze(long_document)
    assert len(long_result["summary"]) == 700
    assert len(long_result["clauses"][0]["text"]) == 1400

    ambiguous = " ".join(f"Reasonable term {index}." for index in range(10))
    assert len(DocumentAnalysisAgent().analyze(LegalDocument("id", "A", "T", ambiguous))["unclear_clauses"]) == 8


def test_model_analysis_normalizes_optional_and_invalid_fields():
    model_result = {
        "summary": 42,
        "document_type": "",
        "clauses": [
            {"name": "payment", "text": "Pay within 30 days."},
            {"name": "missing-text"},
            {"text": "missing-name"},
            "not a clause object",
        ],
        "missing_clauses": ["termination", 7],
        "unclear_clauses": ["promptly"],
    }
    result = DocumentAnalysisAgent(StubLLM(model_result)).analyze(
        LegalDocument("id", "Agreement", "Declared type", "Payment clause.")
    )

    assert result == {
        "summary": "42",
        "document_type": "Declared type",
        "clauses": [{"name": "payment", "text": "Pay within 30 days."}],
        "missing_clauses": ["termination", "7"],
        "unclear_clauses": ["promptly"],
    }


def test_model_analysis_defaults_missing_fields():
    result = DocumentAnalysisAgent(StubLLM({})).analyze(LegalDocument("id", "A", "Type", "Text"))
    assert result == {
        "summary": "",
        "document_type": "Type",
        "clauses": [],
        "missing_clauses": [],
        "unclear_clauses": [],
    }


def test_compliance_fallback_uses_first_reference_for_unknown_topic():
    reference = {
        "id": "FR-X", "title": "Fictional General Rule", "topic": "other_topic",
        "guidance": "Test guidance.", "recommendation": "Review the wording.", "score": 0.3,
    }
    agent = LegalComplianceAgent(StubRetriever([reference]))
    analysis = {
        "clauses": [{"name": "custom_topic", "text": "A present clause."}],
        "missing_clauses": ["missing_topic"],
    }

    findings = agent.evaluate(analysis)

    assert [finding["status"] for finding in findings] == ["Present; verify scope", "Potential gap"]
    assert all(finding["references"][0]["id"] == "FR-X" for finding in findings)


def test_compliance_skips_topics_without_references():
    agent = LegalComplianceAgent(StubRetriever([]))
    findings = agent.evaluate({"clauses": [{"name": "unknown", "text": "Text."}], "missing_clauses": []})
    assert findings == []


def test_model_compliance_uses_model_fields_and_defaults():
    reference = {
        "id": "FR-X", "title": "Fictional Payment Rule", "topic": "payment",
        "guidance": "A fictional payment requirement.", "recommendation": "Set payment terms.", "score": 0.8,
    }
    agent = LegalComplianceAgent(
        StubRetriever([reference]),
        StubLLM({"status": "Flagged", "explanation": "Model explanation.", "recommendation": "Model action.", "risk": "High"}),
    )
    findings = agent.evaluate({"clauses": [{"name": "payment", "text": "Payment is due."}], "missing_clauses": []})
    assert findings[0]["status"] == "Flagged"
    assert findings[0]["explanation"] == "Model explanation."
    assert findings[0]["recommendation"] == "Model action."
    assert findings[0]["risk"] == "High"

    defaults = LegalComplianceAgent(StubRetriever([reference]), StubLLM({})).evaluate(
        {"clauses": [{"name": "payment", "text": "Payment is due."}], "missing_clauses": []}
    )[0]
    assert defaults["status"] == "Needs human review"
    assert defaults["explanation"] == "Compare the clause with the fictional reference."
    assert defaults["recommendation"] == reference["recommendation"]
    assert defaults["risk"] == "Review"


def test_real_retriever_returns_no_results_for_unrelated_query():
    retriever = ReferenceRetriever(PROJECT_ROOT / "data" / "fictional_rules.jsonl")
    assert retriever.retrieve("xyzzy quux blorp", top_k=2) == []