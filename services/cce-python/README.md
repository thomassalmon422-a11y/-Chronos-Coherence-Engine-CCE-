# Chronos Coherence Engine — Python Core v0.2

FastAPI service designed to pair with the NexusRouter Base44 interface.

## Implemented
- Versioned analysis API and health endpoint.
- Explicit deterministic demo adapter; not a production LLM.
- Evidence checks for lexical support, source freshness and caller-declared provenance.
- Bounded revision loop; failed outputs remain blocked.
- G-SHIELD policy evaluation; high-impact actions require approval and remain non-executable.
- Event ledger with canonical JSON, SHA-256 hash chaining and HMAC. SQLite by default; Postgres (durable) when `CCE_DATABASE_URL`/`DATABASE_URL` is set.
- AES-256-GCM message encryption.
- Ed25519 agent public-key registry and signed message intake.
- Per-agent monotonic sequence enforcement and globally unique message IDs for replay/deduplication.
- Explicit approval records and approve/reject state transitions.
- Bearer-token API authentication and exact-origin CORS allowlist.

## Run
Install requirements and set unique secrets, then run:
`uvicorn cce.main:app --host 0.0.0.0 --port 8000`
Tests: `pytest -q`

## Environment
`CCE_API_TOKEN`, `CCE_LEDGER_HMAC_KEY`, and `CCE_MESSAGE_KEY` are required and must be distinct secrets of at least 24 characters. `CCE_LEDGER_PATH` sets SQLite storage. `CCE_DATABASE_URL` (or `DATABASE_URL`) switches the ledger to Postgres — required for durable storage on serverless hosts (e.g. Vercel) where the filesystem is ephemeral; `/health` reports `ledger_backend` so the active store is checkable without exposing the URL. Use the provider's pooled connection string (e.g. Neon/Supabase pooler) for serverless. `CCE_ALLOWED_ORIGINS` is a comma-separated exact-origin allowlist. `CCE_MIN_COHERENCE_SCORE` defaults to 0.72. `CCE_MAX_REVISION_ATTEMPTS` is 0–3. Only `CCE_MODEL_MODE=demo` is implemented.

## API
- `GET /health`
- `POST /v1/analyze`
- `GET /v1/ledger/verify`
- `GET /v1/ledger/events`
- `POST /v1/messages/seal`
- `POST /v1/agents/register`
- `POST /v1/messages/receive`
- `GET /v1/approvals/{request_id}`
- `POST /v1/approvals/{request_id}/decision`

All `/v1/*` endpoints require `Authorization: Bearer <CCE_API_TOKEN>`. The current API token is a shared service credential, not per-human authentication. Agent registration is an administrative operation protected by that same credential. The `decided_by` field is an audit label, not cryptographic proof of a human identity.

## Agent message protocol v0.2
1. An administrator registers an agent ID and its Ed25519 public key using `POST /v1/agents/register`.
2. The agent creates an AES-256-GCM envelope. The nonce must be freshly generated for every encryption under a given key. Associated data is the UTF-8 recipient ID.
3. The agent signs the canonical JSON fields `sender_id, recipient_id, sequence, message_id, algorithm, nonce, ciphertext, associated_data` with its Ed25519 private key.
4. The receiver verifies the signature against the registered public key, authenticates/decrypts the envelope, then atomically consumes the next sequence number and unique message ID.
5. A duplicate ID or sequence gap/replay is rejected with HTTP 409.

The server-side shared message key is currently used for AES-GCM. This is a prototype trust model: it does not provide per-agent confidentiality, forward secrecy, or independent recipient key agreement. Key rotation/revocation workflows and signed key-registration approvals remain future work. The simple `/v1/messages/seal` endpoint is a utility for trusted service callers, not a complete agent-authenticated send operation.

## Approval protocol
High-impact analysis creates a pending approval record. An authenticated caller may approve or reject it. This records a decision only; no external side-effect executor exists, so approval does not trigger external actions. The shared API token does not distinguish human approvers. Integrate a real Base44 user identity/role check before relying on this as human governance.

## Persistence and integrity limitations
The hash chain and HMAC detect many alterations, but cannot prevent deletion, rollback, host compromise, or key compromise. SQLite on an ephemeral Render filesystem is not durable authoritative storage. Use a managed persistent database or independent append-only witness before relying on audit retention. Current verification does not prove remote replication or trusted timestamps.

## Evidence limitations
The validator is a heuristic, not a truth oracle. It cannot authenticate publisher identity or independently establish source truth; `verified` is a caller-supplied assertion. A successful health check proves process availability only. No production model provider, external action executor, physical instrument, trading system, or autonomous agent runtime is connected.
