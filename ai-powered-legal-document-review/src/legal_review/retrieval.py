import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class ReferenceRetriever:
    """Small local TF-IDF index over the capstone's fictional reference set."""

    def __init__(self, path: Path):
        self.references = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not self.references:
            raise ValueError("The fictional reference corpus is empty.")
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.matrix = self.vectorizer.fit_transform(
            " ".join(
                [item.get("topic", ""), item.get("title", ""), item.get("guidance", "")]
                + item.get("keywords", [])
            )
            for item in self.references
        )

    def retrieve(self, query: str, top_k: int = 2) -> list[dict]:
        query_vector = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vector, self.matrix).ravel()
        ranked = sorted(enumerate(scores), key=lambda pair: pair[1], reverse=True)
        return [
            {**self.references[index], "score": round(float(score), 4)}
            for index, score in ranked[:top_k]
            if score > 0
        ]
