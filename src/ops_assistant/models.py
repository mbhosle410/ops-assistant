"""Database tables.

runbooks          one row per markdown file
runbook_chunks    the file split into pieces, each with an embedding vector
questions         every /ask call, with how long it took
question_sources  which chunks each answer used (many-to-many)
"""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# The vector size is fixed in the schema. Both embedders produce this size.
EMBEDDING_DIM = 384


class Base(DeclarativeBase):
    pass


class Runbook(Base):
    __tablename__ = "runbooks"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    # Lets ingest skip files that haven't changed.
    content_hash: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    chunks: Mapped[list["RunbookChunk"]] = relationship(
        back_populates="runbook", cascade="all, delete-orphan", order_by="RunbookChunk.position"
    )


class RunbookChunk(Base):
    __tablename__ = "runbook_chunks"
    __table_args__ = (
        UniqueConstraint("runbook_id", "position", name="uq_chunk_position"),
        # Approximate nearest-neighbour index for cosine search (migration 0002).
        Index(
            "ix_runbook_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    runbook_id: Mapped[int] = mapped_column(ForeignKey("runbooks.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))

    runbook: Mapped[Runbook] = relationship(back_populates="chunks")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (CheckConstraint("latency_ms >= 0", name="ck_questions_latency_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    latency_ms: Mapped[float] = mapped_column(Float)
    llm_provider: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    sources: Mapped[list["QuestionSource"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class QuestionSource(Base):
    __tablename__ = "question_sources"

    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[int] = mapped_column(
        ForeignKey("runbook_chunks.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    score: Mapped[float] = mapped_column(Float)

    question: Mapped[Question] = relationship(back_populates="sources")
    chunk: Mapped[RunbookChunk] = relationship()
