import hashlib, hmac, json, sqlite3, threading
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.RLock()
def canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

class EventLedger:
    def __init__(self, path, key):
        self.path, self.key = path, key.encode()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL, hmac_hex TEXT NOT NULL)")
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10); db.row_factory = sqlite3.Row; return db
    def append(self, event_id, event_type, payload):
        with _lock, self._connect() as db:
            last = db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            previous = last["event_hash"] if last else "GENESIS"
            created_at = datetime.now(timezone.utc).isoformat()
            payload_json = canonical(payload)
            body = {"event_id":event_id,"created_at":created_at,"event_type":event_type,"payload_json":payload_json,"previous_hash":previous}
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            sig = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
            cur = db.execute("INSERT INTO events (event_id,created_at,event_type,payload_json,previous_hash,event_hash,hmac_hex) VALUES (?,?,?,?,?,?,?)", (event_id,created_at,event_type,payload_json,previous,digest,sig))
            return {"seq":cur.lastrowid, **body, "event_hash":digest, "hmac_hex":sig}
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
