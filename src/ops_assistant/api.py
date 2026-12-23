"""HTTP API.

POST /ask        answer a question, log it, return the sources used
GET  /runbooks   list runbooks (keyset pagination)
GET  /questions  recent questions, newest first (keyset pagination)
GET  /stats      usage analytics
GET  /health     checks the database connection
"""

import logging
import time
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .agent import run_agent
from .config import get_settings
from .db import get_session, get_sessionmaker
from .embeddings import Embedder, get_embedder
from .llm import LLM, get_llm
from .models import Question, QuestionSource, Runbook, RunbookChunk
from .schemas import AskRequest, AskResponse, QuestionPage, RunbookPage, Stats
from .stats import usage_stats
from .tools import ToolBox

log = logging.getLogger(__name__)
app = FastAPI(title="Ops assistant", version="0.1.0")

SessionDep = Annotated[Session, Depends(get_session)]


@lru_cache
def embedder_dep() -> Embedder:
    return get_embedder()


@lru_cache
def llm_dep() -> LLM:
    return get_llm()


def toolbox_dep(embedder: Annotated[Embedder, Depends(embedder_dep)]) -> ToolBox:
    return ToolBox(get_sessionmaker(), embedder, get_settings())


@app.get("/health")
def health(session: SessionDep) -> dict:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "database unavailable") from exc
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    session: SessionDep,
    llm: Annotated[LLM, Depends(llm_dep)],
    toolbox: Annotated[ToolBox, Depends(toolbox_dep)],
) -> AskResponse:
    started = time.perf_counter()
    try:
        result = run_agent(body.question, llm, toolbox)
    except Exception as exc:  # the model provider failed or timed out
        log.exception("agent failed")
        raise HTTPException(502, "the language model call failed") from exc
    latency_ms = (time.perf_counter() - started) * 1000

    # One question can pull the same chunk twice (two searches); keep the best score.
    best: dict[int, dict] = {}
    for source in result.sources:
        if source["chunk_id"] not in best or source["score"] > best[source["chunk_id"]]["score"]:
            best[source["chunk_id"]] = source

    question = Question(
        question=body.question, answer=result.answer, latency_ms=latency_ms, llm_provider=llm.name
    )
    question.sources = [QuestionSource(chunk_id=s["chunk_id"], score=s["score"]) for s in best.values()]
    session.add(question)
    session.commit()

    return AskResponse(
        question_id=question.id,
        answer=result.answer,
        sources=list(best.values()),
        tool_calls=result.tool_calls,
        latency_ms=round(latency_ms, 2),
        llm=llm.name,
    )


@app.get("/runbooks", response_model=RunbookPage)
def list_runbooks(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    after_id: int | None = None,
) -> RunbookPage:
    # Keyset pagination: "WHERE id > last seen id" stays fast on deep pages,
    # unlike OFFSET, which has to read and skip every earlier row.
    stmt = (
        select(Runbook.id, Runbook.slug, Runbook.title, func.count(RunbookChunk.id).label("chunks"))
        .outerjoin(RunbookChunk)
        .group_by(Runbook.id)
        .order_by(Runbook.id)
        .limit(limit + 1)  # one extra row tells us if there is a next page
    )
    if after_id is not None:
        stmt = stmt.where(Runbook.id > after_id)
    rows = session.execute(stmt).all()
    items = [dict(r._mapping) for r in rows[:limit]]
    return RunbookPage(items=items, next_after_id=items[-1]["id"] if len(rows) > limit else None)


@app.get("/questions", response_model=QuestionPage)
def list_questions(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before_id: int | None = None,
) -> QuestionPage:
    stmt = select(Question).order_by(Question.id.desc()).limit(limit + 1)
    if before_id is not None:
        stmt = stmt.where(Question.id < before_id)
    rows = session.scalars(stmt).all()
    items = rows[:limit]
    return QuestionPage(
        items=[
            {
                "id": q.id,
                "question": q.question,
                "answer": q.answer,
                "latency_ms": q.latency_ms,
                "created_at": q.created_at,
            }
            for q in items
        ],
        next_before_id=items[-1].id if len(rows) > limit else None,
    )


@app.get("/stats", response_model=Stats)
def stats(
    session: SessionDep,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
) -> Stats:
    return usage_stats(session, days, limit)
