from datetime import datetime

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000, examples=["How do I purge the CDN cache?"])


class Source(BaseModel):
    chunk_id: int
    position: int
    runbook: str
    title: str
    score: float
    text: str


class AskResponse(BaseModel):
    question_id: int
    answer: str
    sources: list[Source]
    tool_calls: list[str]
    latency_ms: float
    llm: str


class RunbookOut(BaseModel):
    id: int
    slug: str
    title: str
    chunks: int


class RunbookPage(BaseModel):
    items: list[RunbookOut]
    next_after_id: int | None = Field(description="Pass as after_id to get the next page")


class QuestionOut(BaseModel):
    id: int
    question: str
    answer: str
    latency_ms: float
    created_at: datetime


class QuestionPage(BaseModel):
    items: list[QuestionOut]
    next_before_id: int | None = Field(description="Pass as before_id to get older questions")


class RunbookUsage(BaseModel):
    slug: str
    title: str
    questions: int
    rank: int
    share_pct: float


class DayCount(BaseModel):
    day: str
    questions: int


class Stats(BaseModel):
    days: int
    questions: int
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    questions_per_day: list[DayCount]
    top_runbooks: list[RunbookUsage]
