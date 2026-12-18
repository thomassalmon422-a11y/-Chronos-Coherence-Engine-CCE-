import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    api_token: str
    ledger_path: str
    ledger_hmac_key: str
    message_key: str
    allowed_origins: tuple[str, ...]
    min_coherence_score: float
    max_revision_attempts: int
    database_url: str | None = None

def get_settings() -> Settings:
    token = os.getenv("CCE_API_TOKEN", "")
    ledger_key = os.getenv("CCE_LEDGER_HMAC_KEY", "")
    message_key = os.getenv("CCE_MESSAGE_KEY", "")
    for name, value in (("CCE_API_TOKEN", token), ("CCE_LEDGER_HMAC_KEY", ledger_key), ("CCE_MESSAGE_KEY", message_key)):
        if len(value) < 24: raise RuntimeError(f"{name} must be set to at least 24 characters")
    origins = tuple(x.strip() for x in os.getenv("CCE_ALLOWED_ORIGINS", "").split(",") if x.strip())
    score = float(os.getenv("CCE_MIN_COHERENCE_SCORE", "0.72"))
    attempts = int(os.getenv("CCE_MAX_REVISION_ATTEMPTS", "2"))
    if not 0 <= score <= 1: raise RuntimeError("CCE_MIN_COHERENCE_SCORE must be between 0 and 1")
    if not 0 <= attempts <= 3: raise RuntimeError("CCE_MAX_REVISION_ATTEMPTS must be between 0 and 3")
    database_url = os.getenv("CCE_DATABASE_URL") or os.getenv("DATABASE_URL") or None
    return Settings(token, os.getenv("CCE_LEDGER_PATH", "./data/cce_ledger.sqlite3"), ledger_key, message_key, origins, score, attempts, database_url)
