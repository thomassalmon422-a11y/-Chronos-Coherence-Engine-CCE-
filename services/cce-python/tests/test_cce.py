import base64, sqlite3, tempfile
from datetime import datetime, timezone, timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cce.ledger import EventLedger, canonical
from cce.messaging import seal_message, signed_message_bytes, verify_agent_signature, decrypt_agent_message
from cce.validation import validate, policy_decision
from cce.main import app
from fastapi.testclient import TestClient

client=TestClient(app)
AUTH={"Authorization":"Bearer test-api-token-which-is-long-enough"}

def test_health(): assert client.get("/health").json()["status"]=="ok"
def test_auth_required(): assert client.post("/v1/analyze",json={"query":"Explain market shifts"}).status_code==401
def test_no_sources_blocked():
    r=client.post("/v1/analyze",headers=AUTH,json={"query":"Analyze recent technology stock shifts"})
    assert r.status_code==200 and r.json()["status"]=="blocked" and r.json()["output"] is None
def test_stale_source_flagged():
    old=(datetime.now(timezone.utc)-timedelta(days=900)).isoformat()
    v=validate("technology market shifts","candidate",[{"source_id":"s1","content":"technology market shifts","observed_at":old,"verified":True}])
    assert any(x.startswith("stale_source") for x in v["issues"])
def test_unverified_source_flagged():
    now=datetime.now(timezone.utc).isoformat()
    v=validate("technology market shifts","candidate",[{"source_id":"s1","content":"technology market shifts","observed_at":now,"verified":False}])
    assert "no_caller_verified_sources" in v["issues"]
def test_human_approval_gate():
    d=policy_decision("financial"); assert d["requires_human_approval"] and not d["execution_enabled"]
def test_ledger_tamper_detection():
    path=tempfile.mktemp(suffix=".sqlite3"); l=EventLedger(path,"a sufficiently long ledger test secret")
    l.append("evt-1","test",{"value":"original"}); assert l.verify()["valid"]
    with sqlite3.connect(path) as db: db.execute("UPDATE events SET payload_json=? WHERE seq=1",('{"value":"tampered"}',))
    assert not l.verify()["valid"]
def test_message_encryption_randomized():
    a=seal_message("recipient","hello","a sufficiently long message key")
    b=seal_message("recipient","hello","a sufficiently long message key")
    assert a["ciphertext"]!=b["ciphertext"] and a["algorithm"]=="AES-256-GCM"
def test_high_impact_waits_for_human():
    now=datetime.now(timezone.utc).isoformat()
    r=client.post("/v1/analyze",headers=AUTH,json={"query":"technology market shifts","sources":[{"source_id":"s1","title":"Tech","content":"technology market shifts","observed_at":now,"verified":True}],"requested_action":"financial","revision_attempts":0})
    assert r.status_code==200 and r.json()["status"]=="awaiting_human_approval"

def test_agent_signature_and_authenticated_decryption():
    private=Ed25519PrivateKey.generate()
    public=private.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    public_b64=base64.b64encode(public).decode()
    key_material="a sufficiently long message key"
    recipient="agent-b"
    nonce=b"0123456789ab"
    aad=recipient.encode()
    ciphertext=AESGCM(__import__("hashlib").sha256(key_material.encode()).digest()).encrypt(nonce,b"hello",aad)
    envelope={"sender_id":"agent-a","recipient_id":recipient,"sequence":1,"message_id":"message-identifier-0001","algorithm":"AES-256-GCM","nonce":base64.b64encode(nonce).decode(),"ciphertext":base64.b64encode(ciphertext).decode(),"associated_data":base64.b64encode(aad).decode()}
    envelope["signature"]=base64.b64encode(private.sign(signed_message_bytes(envelope))).decode()
    verify_agent_signature(envelope,public_b64)
    assert decrypt_agent_message(envelope,key_material)=="hello"

def test_replay_and_sequence_gap_rejected():
    l=EventLedger(tempfile.mktemp(suffix=".sqlite3"),"a sufficiently long ledger test secret")
    l.consume_message("agent-a",1,"message-identifier-0001","a"*64)
    import pytest
    with pytest.raises(ValueError,match="message_sequence_rejected"):
        l.consume_message("agent-a",3,"message-identifier-0003","b"*64)
    with pytest.raises(ValueError,match="message_sequence_rejected"):
        l.consume_message("agent-a",1,"message-identifier-0002","c"*64)
    with pytest.raises(ValueError,match="message_replay_or_duplicate"):
        l.consume_message("agent-a",2,"message-identifier-0001","d"*64)

def test_approval_state_transition_is_one_time():
    l=EventLedger(tempfile.mktemp(suffix=".sqlite3"),"a sufficiently long ledger test secret")
    l.create_approval("req-1","financial","test-caller")
    assert l.get_approval("req-1")["status"]=="pending"
    assert l.decide_approval("req-1","approved","test-reviewer")["status"]=="approved"
    import pytest
    with pytest.raises(ValueError,match="approval_not_pending"):
        l.decide_approval("req-1","rejected","test-reviewer")
