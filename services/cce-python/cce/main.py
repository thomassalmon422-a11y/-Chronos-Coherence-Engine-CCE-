import hmac, uuid
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .schemas import AnalyzeRequest, MessageSealRequest
from .ledger import EventLedger
from .orchestrator import CCEOrchestrator
from .messaging import seal_message
settings = get_settings()
ledger = EventLedger(settings.ledger_path,settings.ledger_hmac_key)
engine = CCEOrchestrator(ledger,settings.min_coherence_score,settings.max_revision_attempts)
app = FastAPI(title="Chronos Coherence Engine API",version="0.1.0")
if settings.allowed_origins:
    app.add_middleware(CORSMiddleware,allow_origins=list(settings.allowed_origins),allow_credentials=False,allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"])
def require_token(authorization: str|None=Header(default=None)):
    if not authorization or not hmac.compare_digest(authorization,f"Bearer {settings.api_token}"): raise HTTPException(status_code=401,detail="Unauthorized")
@app.get("/health")
def health(): return {"status":"ok","service":"cce-python-core","version":"0.1.0"}
@app.post("/v1/analyze",dependencies=[Depends(require_token)])
def analyze(payload: AnalyzeRequest): return engine.run(payload.model_dump())
@app.get("/v1/ledger/verify",dependencies=[Depends(require_token)])
def verify_ledger(): return ledger.verify()
@app.get("/v1/ledger/events",dependencies=[Depends(require_token)])
def list_events(limit: int=100): return {"events":ledger.list_events(limit)}
@app.post("/v1/messages/seal",dependencies=[Depends(require_token)])
def create_message(payload: MessageSealRequest):
    envelope=seal_message(payload.recipient_id,payload.message,settings.message_key)
    ledger.append(str(uuid.uuid4()),"message_sealed",{"recipient_id":payload.recipient_id,"algorithm":envelope["algorithm"]})
    return envelope
