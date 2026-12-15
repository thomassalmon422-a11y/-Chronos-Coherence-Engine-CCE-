import hashlib, hmac, json, sqlite3, threading, uuid
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.RLock()
def canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
def utcnow(): return datetime.now(timezone.utc).isoformat()

class EventLedger:
    def __init__(self, path, key):
        self.path, self.key = path, key.encode()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL, hmac_hex TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS agent_keys (agent_id TEXT PRIMARY KEY, public_key_b64 TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS message_receipts (agent_id TEXT NOT NULL, sequence INTEGER NOT NULL, message_id TEXT NOT NULL UNIQUE, received_at TEXT NOT NULL, envelope_hash TEXT NOT NULL, PRIMARY KEY(agent_id, sequence))")
            db.execute("CREATE TABLE IF NOT EXISTS approvals (request_id TEXT PRIMARY KEY, action TEXT NOT NULL, status TEXT NOT NULL, requested_by TEXT NOT NULL, decided_by TEXT, reason TEXT, created_at TEXT NOT NULL, decided_at TEXT)")
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db
    def append(self, event_id, event_type, payload):
        with _lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            previous = last["event_hash"] if last else "GENESIS"
            created_at = utcnow()
            payload_json = canonical(payload)
            body = {"event_id":event_id,"created_at":created_at,"event_type":event_type,"payload_json":payload_json,"previous_hash":previous}
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            sig = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
            cur = db.execute("INSERT INTO events (event_id,created_at,event_type,payload_json,previous_hash,event_hash,hmac_hex) VALUES (?,?,?,?,?,?,?)", (event_id,created_at,event_type,payload_json,previous,digest,sig))
            db.commit()
            return {"seq":cur.lastrowid, **body, "event_hash":digest, "hmac_hex":sig}
    def register_agent(self, agent_id, public_key_b64):
        with self._connect() as db:
            db.execute("INSERT INTO agent_keys(agent_id,public_key_b64,active,created_at) VALUES(?,?,1,?) ON CONFLICT(agent_id) DO UPDATE SET public_key_b64=excluded.public_key_b64,active=1", (agent_id,public_key_b64,utcnow()))
        self.append(str(uuid.uuid4()),"agent_registered",{"agent_id":agent_id})
    def revoke_agent(self, agent_id):\n        with self._connect() as db:\n            cur=db.execute("UPDATE agent_keys SET active=0 WHERE agent_id=? AND active=1",(agent_id,))\n        if cur.rowcount != 1: raise ValueError("agent_not_active_or_not_found")\n        self.append(str(uuid.uuid4()),"agent_revoked",{"agent_id":agent_id})\n    def get_agent_key(self, agent_id):
        with self._connect() as db:
            row=db.execute("SELECT public_key_b64,active FROM agent_keys WHERE agent_id=?",(agent_id,)).fetchone()
        return row["public_key_b64"] if row and row["active"] else None
    def consume_message(self, agent_id, sequence, message_id, envelope_hash):
        with _lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            last=db.execute("SELECT COALESCE(MAX(sequence),0) AS n FROM message_receipts WHERE agent_id=?",(agent_id,)).fetchone()["n"]
            if sequence != last+1:
                db.rollback()
                raise ValueError("message_sequence_rejected")
            try:
                db.execute("INSERT INTO message_receipts(agent_id,sequence,message_id,received_at,envelope_hash) VALUES(?,?,?,?,?)",(agent_id,sequence,message_id,utcnow(),envelope_hash))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                raise ValueError("message_replay_or_duplicate")
        self.append("receipt-"+hashlib.sha256(message_id.encode()).hexdigest()[:24],"message_received",{"agent_id":agent_id,"sequence":sequence,"message_id":message_id,"envelope_hash":envelope_hash})
    def create_approval(self, request_id, action, requested_by):
        with self._connect() as db:
            db.execute("INSERT INTO approvals(request_id,action,status,requested_by,created_at) VALUES(?,?,'pending',?,?)",(request_id,action,requested_by,utcnow()))
        self.append("approval-"+hashlib.sha256(request_id.encode()).hexdigest()[:24],"approval_requested",{"request_id":request_id,"action":action,"requested_by":requested_by})
    def decide_approval(self, request_id, decision, decided_by, reason=None):
        if decision not in ("approved","rejected"): raise ValueError("invalid_decision")
        with self._connect() as db:
            cur=db.execute("UPDATE approvals SET status=?,decided_by=?,reason=?,decided_at=? WHERE request_id=? AND status='pending'",(decision,decided_by,reason,utcnow(),request_id))
            if cur.rowcount != 1: raise ValueError("approval_not_pending_or_not_found")
        self.append("decision-"+hashlib.sha256((request_id+decision).encode()).hexdigest()[:24],"approval_decided",{"request_id":request_id,"decision":decision,"decided_by":decided_by,"reason":reason})
        return self.get_approval(request_id)
    def get_approval(self, request_id):
        with self._connect() as db:
            row=db.execute("SELECT * FROM approvals WHERE request_id=?",(request_id,)).fetchone()
        return dict(row) if row else None
    def list_events(self, limit=100):
        with self._connect() as db:
            rows = db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT ?", (min(max(limit,1),500),)).fetchall()
            return [dict(r) for r in rows]
    def verify(self):
        with self._connect() as db: rows = db.execute("SELECT * FROM events ORDER BY seq ASC").fetchall()
        previous, errors = "GENESIS", []
        for seq, row in enumerate(rows, 1):
            body = {"event_id":row["event_id"],"created_at":row["created_at"],"event_type":row["event_type"],"payload_json":row["payload_json"],"previous_hash":row["previous_hash"]}
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            sig = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
            if row["seq"] != seq: errors.append(f"sequence_gap:{row['seq']}")
            if row["previous_hash"] != previous: errors.append(f"chain_mismatch:{row['seq']}")
            if not hmac.compare_digest(row["event_hash"],digest): errors.append(f"hash_mismatch:{row['seq']}")
            if not hmac.compare_digest(row["hmac_hex"],sig): errors.append(f"hmac_mismatch:{row['seq']}")
            previous = row["event_hash"]
        return {"valid":not errors,"events_checked":len(rows),"errors":errors}
