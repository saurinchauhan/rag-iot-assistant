from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    url: str
    source: str
    max_pages: int = Field(default=10, ge=1, le=100)
