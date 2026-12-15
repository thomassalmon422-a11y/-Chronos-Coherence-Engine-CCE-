import sqlite3, tempfile
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from cce.ledger import EventLedger
from cce.messaging import seal_message
from cce.validation import validate, policy_decision
from cce.main import app
client=TestClient(app); AUTH={"Authorization":"Bearer test-api-token-which-is-long-enough"}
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
