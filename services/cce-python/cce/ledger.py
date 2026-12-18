"""Hash-chained event ledger: SQLite by default, Postgres when durable.

If a database URL is supplied (CCE_DATABASE_URL / DATABASE_URL, wired in
cce.config) the ledger uses Postgres -- the durable option for serverless
deployments where the local filesystem, and thus a SQLite file, is ephemeral
and per-instance. Without one it falls back to the original SQLite file at
CCE_LEDGER_PATH (local dev/tests). Both backends share one API and record
format, so hash-chain verification behaves identically. Appends serialize
across instances (SQLite BEGIN IMMEDIATE; Postgres transaction advisory
lock) so two serverless instances cannot fork the chain.
"""
import hashlib, hmac, json, sqlite3, threading, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.RLock()
def canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
def utcnow(): return datetime.now(timezone.utc).isoformat()

_DDL = (
 "CREATE TABLE IF NOT EXISTS events (seq {t} PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL, hmac_hex TEXT NOT NULL)",
 "CREATE TABLE IF NOT EXISTS agent_keys (agent_id TEXT PRIMARY KEY, public_key_b64 TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)",
 "CREATE TABLE IF NOT EXISTS message_receipts (agent_id TEXT NOT NULL, sequence INTEGER NOT NULL, message_id TEXT NOT NULL UNIQUE, received_at TEXT NOT NULL, envelope_hash TEXT NOT NULL, PRIMARY KEY(agent_id, sequence))",
 "CREATE TABLE IF NOT EXISTS approvals (request_id TEXT PRIMARY KEY, action TEXT NOT NULL, status TEXT NOT NULL, requested_by TEXT NOT NULL, decided_by TEXT, reason TEXT, created_at TEXT NOT NULL, decided_at TEXT)",
)

class EventLedger:
    def __init__(self, path, key, database_url=None):
        self.path, self.key = path, key.encode()
        self.database_url = database_url or None
        self.backend = "postgres" if self.database_url else "sqlite"
        if self.backend == "sqlite":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            for stmt in _DDL:
                db.execute(stmt.format(t="BIGINT" if self.backend == "postgres" else "INTEGER"))

    @contextmanager
    def _connect(self):
        if self.backend == "postgres":
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError("CCE_DATABASE_URL is set but psycopg is not installed; add psycopg[binary] to dependencies") from exc
            db = psycopg.connect(self.database_url, row_factory=dict_row, connect_timeout=10)
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback(); raise
            finally:
                db.close()
        else:
            db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
            db.row_factory = sqlite3.Row
            try:
                yield db
            finally:
                db.close()

    def _q(self, sql):
        return sql.replace("?", "%s") if self.backend == "postgres" else sql

    def _begin_serialized(self, db):
        if self.backend == "postgres":
            db.execute("SELECT pg_advisory_xact_lock(hashtext('cce_event_ledger'))")
        else:
            db.execute("BEGIN IMMEDIATE")

    def append(self, event_id, event_type, payload):
        with _lock, self._connect() as db:
            self._begin_serialized(db)
            last = db.execute("SELECT seq, event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            previous = last["event_hash"] if last else "GENESIS"
            seq = (last["seq"] + 1) if last else 1
            created_at, payload_json = utcnow(), canonical(payload)
            body = {"event_id": event_id, "created_at": created_at, "event_type": event_type, "payload_json": payload_json, "previous_hash": previous}
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            sig = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
            db.execute(self._q("INSERT INTO events (seq,event_id,created_at,event_type,payload_json,previous_hash,event_hash,hmac_hex) VALUES (?,?,?,?,?,?,?,?)"),
                       (seq, event_id, created_at, event_type, payload_json, previous, digest, sig))
            if self.backend == "sqlite": db.commit()
            return {"seq": seq, **body, "event_hash": digest, "hmac_hex": sig}

    def register_agent(self, agent_id, public_key_b64):
        with self._connect() as db:
            db.execute(self._q("INSERT INTO agent_keys(agent_id,public_key_b64,active,created_at) VALUES(?,?,1,?) ON CONFLICT(agent_id) DO UPDATE SET public_key_b64=excluded.public_key_b64,active=1"),
                       (agent_id, public_key_b64, utcnow()))
        self.append(str(uuid.uuid4()), "agent_registered", {"agent_id": agent_id})

    def revoke_agent(self, agent_id):
        with self._connect() as db:
            rowcount = db.execute(self._q("UPDATE agent_keys SET active=0 WHERE agent_id=? AND active=1"), (agent_id,)).rowcount
        if rowcount != 1: raise ValueError("agent_not_active_or_not_found")
        self.append(str(uuid.uuid4()), "agent_revoked", {"agent_id": agent_id})

    def get_agent_key(self, agent_id):
        with self._connect() as db:
            row = db.execute(self._q("SELECT public_key_b64,active FROM agent_keys WHERE agent_id=?"), (agent_id,)).fetchone()
        return row["public_key_b64"] if row and row["active"] else None

    def consume_message(self, agent_id, sequence, message_id, envelope_hash):
        with _lock, self._connect() as db:
            self._begin_serialized(db)
            last = db.execute(self._q("SELECT COALESCE(MAX(sequence),0) AS n FROM message_receipts WHERE agent_id=?"), (agent_id,)).fetchone()["n"]
            if sequence != last + 1:
                if self.backend == "sqlite": db.rollback()
                raise ValueError("message_sequence_rejected")
            try:
                db.execute(self._q("INSERT INTO message_receipts(agent_id,sequence,message_id,received_at,envelope_hash) VALUES(?,?,?,?,?)"),
                           (agent_id, sequence, message_id, utcnow(), envelope_hash))
                if self.backend == "sqlite": db.commit()
            except Exception as exc:
                if self.backend == "sqlite": db.rollback()
                if exc.__class__.__name__ in ("IntegrityError", "UniqueViolation"):
                    raise ValueError("message_replay_or_duplicate") from exc
                raise
        self.append("receipt-" + hashlib.sha256(message_id.encode()).hexdigest()[:24], "message_received",
                    {"agent_id": agent_id, "sequence": sequence, "message_id": message_id, "envelope_hash": envelope_hash})

    def create_approval(self, request_id, action, requested_by):
        with self._connect() as db:
            db.execute(self._q("INSERT INTO approvals(request_id,action,status,requested_by,created_at) VALUES(?,?,'pending',?,?)"),
                       (request_id, action, requested_by, utcnow()))
        self.append("approval-" + hashlib.sha256(request_id.encode()).hexdigest()[:24], "approval_requested",
                    {"request_id": request_id, "action": action, "requested_by": requested_by})

    def decide_approval(self, request_id, decision, decided_by, reason=None):
        if decision not in ("approved", "rejected"): raise ValueError("invalid_decision")
        with self._connect() as db:
            rowcount = db.execute(self._q("UPDATE approvals SET status=?,decided_by=?,reason=?,decided_at=? WHERE request_id=? AND status='pending'"),
                                  (decision, decided_by, reason, utcnow(), request_id)).rowcount
        if rowcount != 1: raise ValueError("approval_not_pending_or_not_found")
        self.append("decision-" + hashlib.sha256((request_id + decision).encode()).hexdigest()[:24], "approval_decided",
                    {"request_id": request_id, "decision": decision, "decided_by": decided_by, "reason": reason})
        return self.get_approval(request_id)

    def get_approval(self, request_id):
        with self._connect() as db:
            row = db.execute(self._q("SELECT * FROM approvals WHERE request_id=?"), (request_id,)).fetchone()
        return dict(row) if row else None

    def list_events(self, limit=100):
        with self._connect() as db:
            rows = db.execute(self._q("SELECT * FROM events ORDER BY seq DESC LIMIT ?"), (min(max(limit, 1), 500),)).fetchall()
            return [dict(r) for r in rows]

    def verify(self):
        with self._connect() as db:
            rows = db.execute("SELECT * FROM events ORDER BY seq ASC").fetchall()
        previous, errors = "GENESIS", []
        for seq, row in enumerate(rows, 1):
            body = {"event_id": row["event_id"], "created_at": row["created_at"], "event_type": row["event_type"], "payload_json": row["payload_json"], "previous_hash": row["previous_hash"]}
            digest = hashlib.sha256(canonical(body).encode()).hexdigest()
            sig = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
            if row["seq"] != seq: errors.append(f"sequence_gap:{row['seq']}")
            if row["previous_hash"] != previous: errors.append(f"chain_mismatch:{row['seq']}")
            if not hmac.compare_digest(row["event_hash"], digest): errors.append(f"hash_mismatch:{row['seq']}")
            if not hmac.compare_digest(row["hmac_hex"], sig): errors.append(f"hmac_mismatch:{row['seq']}")
            previous = row["event_hash"]
        return {"valid": not errors, "events_checked": len(rows), "errors": errors}
