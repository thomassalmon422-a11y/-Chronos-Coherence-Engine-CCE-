import os, tempfile
os.environ.setdefault("CCE_API_TOKEN","test-api-token-which-is-long-enough")
os.environ.setdefault("CCE_LEDGER_HMAC_KEY","test-ledger-hmac-key-long-enough")
os.environ.setdefault("CCE_MESSAGE_KEY","test-message-key-long-enough")
os.environ.setdefault("CCE_LEDGER_PATH",tempfile.mktemp(suffix=".sqlite3"))
os.environ.setdefault("CCE_ALLOWED_ORIGINS","http://localhost:5173")
