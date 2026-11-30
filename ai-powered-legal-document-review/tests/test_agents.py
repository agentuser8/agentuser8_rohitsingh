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
    def __init__(self, references, retrieved=None):
        self.references = references
        self.results = references if retrieved is None else retrieved

    def retrieve(self, query, top_k=2):
        return self.results[:top_k]


class TopicRetriever(StubRetriever):
    def retrieve(self, query, top_k=2):
        return [
            reference
            for reference in self.results
            if reference["topic"].replace("_", " ") in query.lower()
        ][:top_k]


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


def test_compliance_skips_unknown_topics_instead_of_citing_unrelated_references():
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

    assert findings == []


def test_compliance_maps_known_model_topic_aliases_and_deduplicates():
    references = [
        {"id": "FR-001", "title": "Payment", "topic": "payment", "guidance": "Payment rule.", "recommendation": "Review payment terms.", "score": 0.8},
        {"id": "FR-005", "title": "Governing law", "topic": "governing_law", "guidance": "Dispute rule.", "recommendation": "Review jurisdiction.", "score": 0.7},
    ]
    agent = LegalComplianceAgent(StubRetriever(references))

    findings = agent.evaluate({
        "clauses": [{"name": "Fees And Payment", "text": "Invoices are due monthly."}],
        "missing_clauses": ["Payment Terms", "Dispute Resolution", "Service Schedule"],
    })

    assert [finding["topic"] for finding in findings] == ["payment", "governing_law"]
    assert [finding["references"][0]["id"] for finding in findings] == ["FR-001", "FR-005"]


def test_compliance_skips_topics_without_references():
    reference = {
        "id": "FR-001", "title": "Payment", "topic": "payment",
        "guidance": "Payment guidance.", "recommendation": "Review terms.", "score": 0.1,
    }
    agent = LegalComplianceAgent(StubRetriever([reference], retrieved=[]))
    findings = agent.evaluate({"clauses": [{"name": "payment", "text": "Payment terms."}], "missing_clauses": []})
    assert findings == []


def test_model_compliance_uses_model_fields_and_defaults():
    reference = {
        "id": "FR-X", "title": "Fictional Payment Rule", "topic": "payment",
        "guidance": "A fictional payment requirement.", "recommendation": "Set payment terms.", "score": 0.8,
    }
    agent = LegalComplianceAgent(
        StubRetriever([reference]),
        StubLLM({"status": "Non-compliant", "explanation": "Model explanation.", "recommendation": "Model action.", "risk": "High"}),
    )
    findings = agent.evaluate({"clauses": [{"name": "payment", "text": "Payment is due."}], "missing_clauses": []})
    assert findings[0]["status"] == "Needs human review"
    assert findings[0]["model_assessment"] == "Non-compliant"
    assert findings[0]["explanation"] == "Model explanation."
    assert findings[0]["recommendation"] == "Model action."
    assert findings[0]["risk"] == "High"

    defaults = LegalComplianceAgent(StubRetriever([reference]), StubLLM({})).evaluate(
        {"clauses": [{"name": "payment", "text": "Payment is due."}], "missing_clauses": []}
    )[0]
    assert defaults["status"] == "Needs human review"
    assert defaults["model_assessment"] == "Needs human review"
    assert defaults["explanation"] == "Compare the clause with the fictional reference."
    assert defaults["recommendation"] == reference["recommendation"]
    assert defaults["risk"] == "Review"


def test_model_assessments_and_risks_are_normalized():
    references = [
        {"id": "FR-001", "title": "Payment", "topic": "payment", "guidance": "Payment.", "recommendation": "Review payment.", "score": 0.9},
        {"id": "FR-004", "title": "Liability", "topic": "liability", "guidance": "Liability.", "recommendation": "Review liability.", "score": 0.8},
        {"id": "FR-005", "title": "Governing law", "topic": "governing_law", "guidance": "Governing law.", "recommendation": "Review law.", "score": 0.7},
        {"id": "FR-006", "title": "Data protection", "topic": "data_protection", "guidance": "Data.", "recommendation": "Review data.", "score": 0.6},
    ]
    llm = StubLLM(
        {"status": "Compliant", "risk": "Medium"},
        {"status": "non-compliant", "risk": "Critical"},
        {"status": "Partial compliance", "risk": "Low"},
        {"status": "unclear", "risk": "Unspecified"},
    )
    agent = LegalComplianceAgent(TopicRetriever(references), llm)
    findings = agent.evaluate({
        "clauses": [
            {"name": "payment", "text": "Pay within 30 days."},
            {"name": "liability", "text": "Liability is limited."},
            {"name": "governing_law", "text": "Cedar District law applies."},
            {"name": "data_protection", "text": "Data is protected."},
        ],
        "missing_clauses": [],
    })

    assert [finding["model_assessment"] for finding in findings] == [
        "Compliant", "Non-compliant", "Needs human review", "Needs human review",
    ]
    assert [finding["status"] for finding in findings] == ["Needs human review"] * 4
    assert [finding["risk"] for finding in findings] == ["Medium", "High", "Low", "Review"]


def test_real_retriever_returns_no_results_for_unrelated_query():
    retriever = ReferenceRetriever(PROJECT_ROOT / "data" / "fictional_rules.jsonl")
    assert retriever.retrieve("xyzzy quux blorp", top_k=2) == []