# Chronos Coherence Engine — Python Core v0.1

FastAPI service designed to pair with the existing NexusRouter Base44 interface.

## Implemented
- Versioned analysis API, health endpoint, ledger verification/listing, authenticated message sealing.
- Replaceable model adapter with an explicitly labeled deterministic demo adapter.
- Evidence checks for lexical support, source freshness and caller-declared provenance.
- Bounded revision loop; failed outputs remain blocked.
- G-SHIELD policy evaluation only; high-impact actions require human approval. No external side-effect executor.
- SQLite event ledger with canonical JSON, SHA-256 hash chaining and HMAC.
- AES-256-GCM encrypted message envelope helper.
- Bearer-token auth, request bounds, exact-origin CORS allowlist and adversarial tests.

## Run
Copy `.env.example` to `.env`, replace all secrets with unique random values, install `requirements.txt`, then run:
`uvicorn cce.main:app --host 0.0.0.0 --port 8000`
Tests: `pytest -q`

## Environment
`CCE_API_TOKEN`, `CCE_LEDGER_HMAC_KEY`, `CCE_MESSAGE_KEY` are required and must be distinct secrets of at least 24 characters. `CCE_LEDGER_PATH` sets SQLite storage. `CCE_ALLOWED_ORIGINS` is a comma-separated exact-origin allowlist. `CCE_MIN_COHERENCE_SCORE` defaults to 0.72. `CCE_MAX_REVISION_ATTEMPTS` is 0–3. Only `CCE_MODEL_MODE=demo` is implemented.

## API
- `GET /health`
- `POST /v1/analyze`
- `GET /v1/ledger/verify`
- `GET /v1/ledger/events`
- `POST /v1/messages/seal`
All `/v1/*` endpoints require `Authorization: Bearer <CCE_API_TOKEN>`.

## Base44 connection
Preferred path: Base44 backend function → Python API, with `CCE_API_URL` and `CCE_API_TOKEN` stored as Base44 server secrets. Never expose the token in browser code, localStorage, query strings or entity records. Use HTTPS in production.

## Evidence limitations
The demo validator is a heuristic, not a truth oracle. It cannot authenticate publisher identity or independently establish source truth; `verified` is a caller-supplied assertion. Hash chaining detects many alterations but does not prevent deletion, rollback, host compromise or key compromise. SQLite is not WORM storage, and host timestamps are not trusted timestamps. The demo adapter is not the user's fine-tuned Llama model. No real model provider, firewall, trading system, physical instrument or autonomous side-effect executor is connected.
