from pydantic import BaseModel, Field
from typing import Literal

class EvidenceSource(BaseModel):
    source_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=12000)
    observed_at: str | None = None
    url: str | None = None
    verified: bool = False

class AnalyzeRequest(BaseModel):
    query: str = Field(min_length=3, max_length=4000)
    sources: list[EvidenceSource] = Field(default_factory=list, max_length=20)
    requested_action: Literal["none", "read_only", "external_write", "financial", "security_enforcement"] = "none"
    revision_attempts: int | None = Field(default=None, ge=0, le=3)

class MessageSealRequest(BaseModel):
    recipient_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=10000)

class AgentRegistrationRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128)
    public_key_b64: str = Field(min_length=40, max_length=256)

class AgentMessageRequest(BaseModel):
    sender_id: str = Field(min_length=1, max_length=128)
    recipient_id: str = Field(min_length=1, max_length=128)
    sequence: int = Field(ge=1)
    message_id: str = Field(min_length=16, max_length=128)
    algorithm: Literal["AES-256-GCM"]
    nonce: str = Field(min_length=16, max_length=32)
    ciphertext: str = Field(min_length=1, max_length=20000)
    associated_data: str = Field(min_length=1, max_length=256)
    signature: str = Field(min_length=80, max_length=256)

class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    decided_by: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=2000)
