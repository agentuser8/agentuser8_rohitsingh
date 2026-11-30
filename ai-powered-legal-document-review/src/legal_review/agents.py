from __future__ import annotations

import re

from legal_review.llm import AzureChat
from legal_review.models import LegalDocument
from legal_review.retrieval import ReferenceRetriever

CLAUSE_PATTERNS = {
    "confidentiality": r"confidential|non[- ]disclosure",
    "payment": r"payment|invoice|fee|compensation",
    "termination": r"terminat|end this agreement|expire|expiry",
    "liability": r"liabilit|damages|indemnif",
    "data_protection": r"personal data|data protection|security|privacy",
    "governing_law": r"governing law|jurisdiction|laws of",
    "renewal": r"renew|automatic extension",
    "notice": r"notice|notify",
}
EXPECTED_CLAUSES = ("confidentiality", "payment", "termination", "liability", "governing_law")
UNCLEAR_TERMS = ("reasonable", "promptly", "as applicable", "best efforts", "appropriate", "material")


def _sentences(text: str) -> list[str]:
    return [part.strip(" \t\r\n#*-") for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip(" \t\r\n#*-")]


class DocumentAnalysisAgent:
    """Identifies document type, clauses, omissions, and unclear language."""

    def __init__(self, llm: AzureChat | None = None):
        self.llm = llm

    def analyze(self, document: LegalDocument) -> dict:
        if self.llm:
            result = self.llm.ask_json(
                "You are a document analysis assistant, not a lawyer. Analyze only the supplied synthetic text. "
                "Return JSON keys: summary (string), document_type (string), clauses (array of {name,text}), "
                "missing_clauses (array of strings), unclear_clauses (array of strings). Do not invent text.",
                f"Document title: {document.title}\nDeclared type: {document.document_type}\n\n{document.content}",
            )
            return self._normalize_model_result(result, document)

        sentences = _sentences(document.content)
        clauses = []
        for name, pattern in CLAUSE_PATTERNS.items():
            matching = [sentence for sentence in sentences if re.search(pattern, sentence, flags=re.IGNORECASE)]
            if matching:
                clauses.append({"name": name, "text": " ".join(matching)[:1400]})
        present = {clause["name"] for clause in clauses}
        unclear = [
            sentence
            for sentence in sentences
            if any(term in sentence.lower() for term in UNCLEAR_TERMS)
        ]
        summary = " ".join(sentences[:2])[:700] or document.content[:700]
        return {
            "summary": summary,
            "document_type": document.document_type,
            "clauses": clauses,
            "missing_clauses": [name for name in EXPECTED_CLAUSES if name not in present],
            "unclear_clauses": unclear[:8],
        }

    @staticmethod
    def _normalize_model_result(result: dict, document: LegalDocument) -> dict:
        clauses = result.get("clauses", [])
        return {
            "summary": str(result.get("summary", "")),
            "document_type": str(result.get("document_type") or document.document_type),
            "clauses": [item for item in clauses if isinstance(item, dict) and item.get("name") and item.get("text")],
            "missing_clauses": [str(item) for item in result.get("missing_clauses", [])],
            "unclear_clauses": [str(item) for item in result.get("unclear_clauses", [])],
        }


class LegalComplianceAgent:
    """Compares extracted clause topics with retrieved fictional reference rules."""

    def __init__(self, retriever: ReferenceRetriever, llm: AzureChat | None = None):
        self.retriever = retriever
        self.llm = llm

    def evaluate(self, analysis: dict) -> list[dict]:
        clauses_by_name = {item["name"]: item["text"] for item in analysis["clauses"]}
        topics = list(dict.fromkeys([*clauses_by_name, *analysis["missing_clauses"]]))
        findings = []
        for topic in topics:
            clause_text = clauses_by_name.get(topic, "")
            references = self.retriever.retrieve(f"{topic.replace('_', ' ')} {clause_text}", top_k=2)
            reference = next((item for item in references if item.get("topic") == topic), None)
            if not reference and references:
                reference = references[0]
            if not reference:
                continue

            if self.llm:
                assessment = self.llm.ask_json(
                    "You are a compliance review assistant, not a lawyer. Use only the fictional reference provided. "
                    "Return JSON keys status, explanation, recommendation, risk. Do not claim legal compliance.",
                    f"Topic: {topic}\nClause text: {clause_text or '[No clause found]'}\n"
                    f"Fictional reference {reference['id']}: {reference['guidance']}",
                )
                status = str(assessment.get("status", "Needs human review"))
                explanation = str(assessment.get("explanation", "Compare the clause with the fictional reference."))
                recommendation = str(assessment.get("recommendation", reference["recommendation"]))
                risk = str(assessment.get("risk", "Review"))
            elif clause_text:
                status = "Present; verify scope"
                explanation = "A related clause was found. Its scope has not been legally validated."
                recommendation = reference["recommendation"]
                risk = "Review"
            else:
                status = "Potential gap"
                explanation = f"No {topic.replace('_', ' ')} clause was detected in the document."
                recommendation = reference["recommendation"]
                risk = "Elevated review priority"

            findings.append({
                "topic": topic,
                "status": status,
                "explanation": explanation,
                "risk": risk,
                "recommendation": recommendation,
                "references": [{"id": reference["id"], "title": reference["title"], "score": reference["score"]}],
            })
        return findings
