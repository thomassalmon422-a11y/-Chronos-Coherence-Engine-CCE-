import base64, hashlib, hmac, uuid
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from cryptography.exceptions import InvalidSignature, InvalidTag
from .config import get_settings
from .schemas import AnalyzeRequest, MessageSealRequest, AgentRegistrationRequest, AgentMessageRequest, ApprovalDecisionRequest
from .ledger import EventLedger
from .orchestrator import CCEOrchestrator
from .messaging import seal_message, verify_agent_signature, decrypt_agent_message, signed_message_bytes
settings = get_settings()
ledger = EventLedger(settings.ledger_path,settings.ledger_hmac_key,database_url=settings.database_url)
engine = CCEOrchestrator(ledger,settings.min_coherence_score,settings.max_revision_attempts)
app = FastAPI(title="Chronos Coherence Engine API",version="0.2.0")
if settings.allowed_origins:
    app.add_middleware(CORSMiddleware,allow_origins=list(settings.allowed_origins),allow_credentials=False,allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"])
def require_token(authorization: str|None=Header(default=None)):
    if not authorization or not hmac.compare_digest(authorization,f"Bearer {settings.api_token}"): raise HTTPException(status_code=401,detail="Unauthorized")
@app.get("/health")
def health(): return {"status":"ok","service":"cce-python-core","version":"0.2.0","ledger_backend":ledger.backend}
@app.post("/v1/analyze",dependencies=[Depends(require_token)])
def analyze(payload: AnalyzeRequest):
    result=engine.run(payload.model_dump())
    if result["status"]=="awaiting_human_approval":
        ledger.create_approval(result["request_id"],payload.requested_action,"api-token-caller")
    return result
@app.get("/v1/ledger/verify",dependencies=[Depends(require_token)])
def verify_ledger(): return ledger.verify()
@app.get("/v1/ledger/events",dependencies=[Depends(require_token)])
def list_events(limit: int=100): return {"events":ledger.list_events(limit)}
@app.post("/v1/messages/seal",dependencies=[Depends(require_token)])
def create_message(payload: MessageSealRequest):
    envelope=seal_message(payload.recipient_id,payload.message,settings.message_key)
    ledger.append(str(uuid.uuid4()),"message_sealed",{"recipient_id":payload.recipient_id,"algorithm":envelope["algorithm"]})
    return envelope
@app.post("/v1/agents/register",dependencies=[Depends(require_token)])
def register_agent(payload: AgentRegistrationRequest):
    try:
        raw=base64.b64decode(payload.public_key_b64,validate=True)
        if len(raw)!=32: raise ValueError("Ed25519 public key must be 32 bytes")
    except Exception as exc: raise HTTPException(status_code=422,detail="Invalid Ed25519 public key encoding") from exc
    ledger.register_agent(payload.agent_id,payload.public_key_b64)
    return {"registered":True,"agent_id":payload.agent_id,"signature_algorithm":"Ed25519"}
@app.post("/v1/agents/{agent_id}/revoke",dependencies=[Depends(require_token)])
def revoke_agent(agent_id: str):
    try: ledger.revoke_agent(agent_id)
    except ValueError as exc: raise HTTPException(status_code=404,detail=str(exc)) from exc
    return {"revoked":True,"agent_id":agent_id}
@app.post("/v1/messages/receive",dependencies=[Depends(require_token)])
def receive_message(payload: AgentMessageRequest):
    envelope=payload.model_dump()
    public_key=ledger.get_agent_key(payload.sender_id)
    if not public_key: raise HTTPException(status_code=401,detail="Unknown or inactive agent")
    try:
        verify_agent_signature(envelope,public_key)
        plaintext=decrypt_agent_message(envelope,settings.message_key)
    except (InvalidSignature,ValueError,InvalidTag) as exc:
        raise HTTPException(status_code=401,detail="Message signature or authenticated decryption failed") from exc
    except Exception as exc:
        raise HTTPException(status_code=400,detail="Malformed message envelope") from exc
    digest=hashlib.sha256(signed_message_bytes(envelope)).hexdigest()
    try: ledger.consume_message(payload.sender_id,payload.sequence,payload.message_id,digest)
    except ValueError as exc: raise HTTPException(status_code=409,detail=str(exc)) from exc
    return {"accepted":True,"sender_id":payload.sender_id,"recipient_id":payload.recipient_id,"sequence":payload.sequence,"message":plaintext}
@app.post("/v1/approvals/{request_id}/decision",dependencies=[Depends(require_token)])
def decide_approval(request_id: str,payload: ApprovalDecisionRequest):
    try: return ledger.decide_approval(request_id,payload.decision,payload.decided_by,payload.reason)
    except ValueError as exc: raise HTTPException(status_code=409,detail=str(exc)) from exc
@app.get("/v1/approvals/{request_id}",dependencies=[Depends(require_token)])
def get_approval(request_id: str):
    item=ledger.get_approval(request_id)
    if not item: raise HTTPException(status_code=404,detail="Approval not found")
    return item
