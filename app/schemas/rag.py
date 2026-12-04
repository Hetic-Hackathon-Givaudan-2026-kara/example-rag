"""Questions, passages et réponses du RAG."""

from pydantic import BaseModel, Field

from app.core.config import get_settings


class Source(BaseModel):
    id: str
    section: str
    source: str
    score: float


class Question(BaseModel):
    question: str = Field(..., min_length=1, examples=["Quel arôme pêche résiste à un traitement UHT ?"])
    top_k: int = Field(get_settings().top_k, ge=1, le=12)


class Answer(BaseModel):
    answer: str
    model: str
    sources: list[Source]


class Passage(Source):
    doc_type: str
    ref_code: str | None
    content: str
