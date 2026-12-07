"""RAG over the markdown runbooks in runbooks/.

1. Chunk: each runbook is split into its '## ' sections (title kept on every chunk).
2. Embed: TF-IDF vectors (scikit-learn), L2-normalised. Fully local, no model
   download, deterministic - good for CI. Swapping in a neural embedding model
   (e.g. sentence-transformers) only means changing `_embed`.
3. Index: FAISS IndexFlatIP. On normalised vectors inner product = cosine similarity.
4. Search: embed the question, take the top chunks, keep the best chunk per runbook.
"""

from dataclasses import dataclass
from functools import cache

import faiss
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from incident_triage import config


@dataclass
class Chunk:
    runbook_id: str
    title: str
    section: str
    text: str


@cache
def load_chunks() -> list[Chunk]:
    chunks = []
    for path in sorted(config.RUNBOOK_DIR.glob("*.md")):
        text = path.read_text()
        title = text.splitlines()[0].lstrip("# ").strip()
        for part in text.split("\n## ")[1:]:
            section, _, body = part.partition("\n")
            chunks.append(Chunk(path.stem, title, section.strip(), f"{title}. {body.strip()}"))
    return chunks


def mitigation(runbook_id: str) -> str:
    """The '## Mitigation' section of a runbook, as one line."""
    for chunk in load_chunks():
        if chunk.runbook_id == runbook_id and chunk.section == "Mitigation":
            body = chunk.text.split(". ", 1)[1]
            return " ".join(line.lstrip("- ").strip() for line in body.splitlines())
    return ""


class RunbookIndex:
    def __init__(self):
        self.chunks = load_chunks()
        self.vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True,
                                          ngram_range=(1, 2))
        self.vectorizer.fit([c.text for c in self.chunks])
        vectors = self._embed([c.text for c in self.chunks])
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def _embed(self, texts: list[str]) -> np.ndarray:
        vectors = self.vectorizer.transform(texts).toarray().astype("float32")
        faiss.normalize_L2(vectors)
        return vectors

    def search(self, question: str, k: int = 3) -> list[dict]:
        scores, ids = self.index.search(self._embed([question]), len(self.chunks))
        results, seen = [], set()
        for score, i in zip(scores[0], ids[0], strict=True):
            chunk = self.chunks[i]
            if chunk.runbook_id in seen:
                continue
            seen.add(chunk.runbook_id)
            results.append({
                "runbook_id": chunk.runbook_id,
                "title": chunk.title,
                "score": round(float(score), 3),
                "matched_section": chunk.section,
                "snippet": chunk.text[:300],
                "mitigation": mitigation(chunk.runbook_id),
            })
            if len(results) == k:
                break
        return results


@cache
def get_index() -> RunbookIndex:
    return RunbookIndex()


def search(question: str, k: int = 3) -> list[dict]:
    return get_index().search(question, k)
