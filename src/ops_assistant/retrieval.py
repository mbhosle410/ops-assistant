"""Find the runbook chunks closest to a question."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .embeddings import Embedder
from .models import Runbook, RunbookChunk


@dataclass
class SearchHit:
    chunk_id: int
    position: int
    runbook_slug: str
    runbook_title: str
    text: str
    score: float  # cosine similarity, 1.0 means same direction

    def as_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "position": self.position,
            "runbook": self.runbook_slug,
            "title": self.runbook_title,
            "score": round(self.score, 4),
            "text": self.text,
        }


def search_runbooks(
    session: Session, embedder: Embedder, query: str, k: int = 3, min_score: float = 0.1
) -> list[SearchHit]:
    query_vector = embedder.embed([query])[0]
    # <=> is pgvector's cosine distance (0 = same, 2 = opposite).
    distance = RunbookChunk.embedding.cosine_distance(query_vector).label("distance")
    stmt = (
        select(RunbookChunk.id, RunbookChunk.position, RunbookChunk.text, Runbook.slug, Runbook.title, distance)
        .join(Runbook)
        .order_by(distance)
        .limit(k)
    )
    hits = [
        SearchHit(row.id, row.position, row.slug, row.title, row.text, 1.0 - row.distance)
        for row in session.execute(stmt)
    ]
    # Drop results that share almost nothing with the question. 0.1 was picked by
    # trying real and off-topic questions with the hashing embedder; a real
    # embedding model needs its own threshold.
    return [h for h in hits if h.score >= min_score]
