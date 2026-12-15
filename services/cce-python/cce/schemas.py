from pydantic import BaseModel, Field, HttpUrl
from typing import Literal

class EvidenceSource(BaseModel):
    source_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=12000)
    observed_at: str | None = None
    url: HttpUrl | None = None
    verified: bool = False

class AnalyzeRequest(BaseModel):
    query: str = Field(min_length=3, max_length=4000)
    sources: list[EvidenceSource] = Field(default_factory=list, max_length=20)
    requested_action: Literal["none", "read_only", "external_write", "financial", "security_enforcement"] = "none"
    revision_attempts: int | None = Field(default=None, ge=0, le=3)

class MessageSealRequest(BaseModel):
    recipient_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=10000)
