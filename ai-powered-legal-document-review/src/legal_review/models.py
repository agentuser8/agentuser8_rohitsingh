from dataclasses import dataclass


@dataclass(frozen=True)
class LegalDocument:
    document_id: str
    title: str
    document_type: str
    content: str
    source_filename: str = ""
