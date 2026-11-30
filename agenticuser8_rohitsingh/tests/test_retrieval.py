import pytest

from legal_review.retrieval import ReferenceRetriever


def test_retriever_rejects_empty_corpus(tmp_path):
    empty_corpus = tmp_path / "empty.jsonl"
    empty_corpus.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="corpus is empty"):
        ReferenceRetriever(empty_corpus)


def test_retriever_ranks_relevant_reference_and_respects_top_k(tmp_path):
    corpus = tmp_path / "rules.jsonl"
    corpus.write_text(
        '{"id":"R1","topic":"payment","title":"Payment terms",'
        '"guidance":"Invoice deadline and payment due date.","keywords":["invoice"]}\n'
        '{"id":"R2","topic":"termination","title":"Termination terms",'
        '"guidance":"Notice period for ending an agreement.","keywords":["notice"]}\n',
        encoding="utf-8",
    )
    retriever = ReferenceRetriever(corpus)

    results = retriever.retrieve("payment invoice deadline", top_k=1)

    assert len(results) == 1
    assert results[0]["id"] == "R1"
    assert 0 < results[0]["score"] <= 1
    assert retriever.retrieve("payment", top_k=0) == []