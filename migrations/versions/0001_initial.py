"""Create runbooks, runbook_chunks, questions and question_sources.

Revision ID: 0001
"""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "runbooks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String(200), nullable=False, unique=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "runbook_chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("runbook_id", sa.Integer, sa.ForeignKey("runbooks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.UniqueConstraint("runbook_id", "position", name="uq_chunk_position"),
    )
    op.create_index("ix_runbook_chunks_runbook_id", "runbook_chunks", ["runbook_id"])

    op.create_table(
        "questions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("latency_ms", sa.Float, nullable=False),
        sa.Column("llm_provider", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("latency_ms >= 0", name="ck_questions_latency_positive"),
    )
    op.create_index("ix_questions_created_at", "questions", ["created_at"])

    op.create_table(
        "question_sources",
        sa.Column("question_id", sa.Integer, sa.ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("chunk_id", sa.Integer, sa.ForeignKey("runbook_chunks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("score", sa.Float, nullable=False),
    )
    op.create_index("ix_question_sources_chunk_id", "question_sources", ["chunk_id"])


def downgrade() -> None:
    op.drop_table("question_sources")
    op.drop_table("questions")
    op.drop_table("runbook_chunks")
    op.drop_table("runbooks")
