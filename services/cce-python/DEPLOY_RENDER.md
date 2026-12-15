# Free prototype deployment notes — Render

This is an operator checklist, not a claim that the service has been deployed.

## Create the service
1. In Render, create a new **Web Service** and connect this repository.
2. Select branch: `cce-python-backend-deploy`.
3. Set **Root Directory** to `services/cce-python`.
4. Select the native **Python** runtime.
5. Build command: `pip install -r requirements.txt`
6. Start command: `uvicorn cce.main:app --host 0.0.0.0 --port $PORT`
7. Choose the Free instance type if it is offered for the selected service.

## Required environment variables
Generate three different random secrets, each at least 24 characters:
- `CCE_API_TOKEN`
- `CCE_LEDGER_HMAC_KEY`
- `CCE_MESSAGE_KEY`

Also set:
- `CCE_LEDGER_PATH=./data/cce_ledger.sqlite3`
- `CCE_ALLOWED_ORIGINS` to the exact deployed Base44 app origin (no path or trailing slash)
- `CCE_MIN_COHERENCE_SCORE=0.72`
- `CCE_MAX_REVISION_ATTEMPTS=2`
- `CCE_MODEL_MODE=demo`

Never commit real secrets or expose `CCE_API_TOKEN` in browser code.

## Free-tier limitations and evidence status
- Free web services may sleep when idle and have cold-start latency.
- Free service filesystems are ephemeral. The SQLite ledger can be lost on restart/redeploy; it is suitable only for a prototype smoke test, not as the authoritative durable audit store.
- Before relying on event history, connect a persistent store (for example, the Base44 audit entity through an authenticated server-side gateway) and verify read/write/retention behavior.
- This deployment uses the deterministic demo adapter. It is not a production LLM.
- A successful `GET /health` proves process availability only. It does not prove Base44 integration, durable storage, source truth, or autonomous execution.

## Smoke test
After deployment, visit `https://YOUR-SERVICE.onrender.com/health`. Expected JSON includes `"status":"ok"`. Do not send authenticated API requests from a browser until a server-side proxy is configured.
