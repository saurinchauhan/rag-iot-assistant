from pydantic import BaseModel, Field


class Citation(BaseModel):
    ref: int
    title: str
    url: str
    section: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    k: int = Field(default=5, ge=1, le=20)
    stream: bool = False
    source_filter: str | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    chunks_retrieved: int
    latency_ms: int
