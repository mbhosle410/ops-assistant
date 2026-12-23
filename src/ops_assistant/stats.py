"""Usage analytics, written in plain SQL so the queries are easy to read and tune."""

from sqlalchemy import text
from sqlalchemy.orm import Session

QUESTIONS_PER_DAY = text("""
    SELECT date_trunc('day', created_at)::date AS day, count(*) AS questions
    FROM questions
    WHERE created_at >= now() - make_interval(days => :days)
    GROUP BY 1
    ORDER BY 1
""")

LATENCY = text("""
    SELECT count(*)                                                  AS questions,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY latency_ms) AS p50_ms,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_ms
    FROM questions
    WHERE created_at >= now() - make_interval(days => :days)
""")

# Counts each question once per runbook, even if it used several chunks of it.
TOP_RUNBOOKS = text("""
    WITH usage AS (
        SELECT r.slug, r.title, count(DISTINCT q.id) AS questions
        FROM question_sources qs
        JOIN questions q      ON q.id = qs.question_id
        JOIN runbook_chunks c ON c.id = qs.chunk_id
        JOIN runbooks r       ON r.id = c.runbook_id
        WHERE q.created_at >= now() - make_interval(days => :days)
        GROUP BY r.slug, r.title
    )
    SELECT slug, title, questions,
           RANK() OVER (ORDER BY questions DESC)                       AS rank,
           round(100.0 * questions / sum(questions) OVER (), 1)::float AS share_pct
    FROM usage
    ORDER BY rank, slug
    LIMIT :limit
""")


def usage_stats(session: Session, days: int = 30, limit: int = 5) -> dict:
    latency = session.execute(LATENCY, {"days": days}).one()
    return {
        "days": days,
        "questions": latency.questions,
        "p50_latency_ms": round(latency.p50_ms, 2) if latency.p50_ms is not None else None,
        "p95_latency_ms": round(latency.p95_ms, 2) if latency.p95_ms is not None else None,
        "questions_per_day": [
            {"day": row.day.isoformat(), "questions": row.questions}
            for row in session.execute(QUESTIONS_PER_DAY, {"days": days})
        ],
        "top_runbooks": [
            dict(row._mapping) for row in session.execute(TOP_RUNBOOKS, {"days": days, "limit": limit})
        ],
    }
