"""Ledger backend tests: SQLite default + Postgres selection/SQL dialect.

Postgres integration runs only when CCE_TEST_DATABASE_URL points at a
throwaway database; otherwise dialect/placeholder behavior is unit-tested
without a server.
"""
import os, tempfile
import pytest
from cce.ledger import EventLedger

KEY = "a sufficiently long ledger test secret"


def make_sqlite():
    return EventLedger(tempfile.mktemp(suffix=".sqlite3"), KEY)


def exercise(ledger):
    assert ledger.append("e1", "test_event", {"n": 1})["seq"] == 1
    assert ledger.append("e2", "test_event", {"n": 2})["seq"] == 2
    ledger.register_agent("agent-a", "a2V5")
    assert ledger.get_agent_key("agent-a") == "a2V5"
    ledger.consume_message("agent-a", 1, "msg-1", "hash1")
    with pytest.raises(ValueError):
        ledger.consume_message("agent-a", 1, "msg-1b", "hash2")  # replay/sequence
    ledger.create_approval("req-1", "do_thing", "tester")
    assert ledger.decide_approval("req-1", "approved", "thomas")["status"] == "approved"
    ledger.revoke_agent("agent-a")
    assert ledger.get_agent_key("agent-a") is None
    result = ledger.verify()
    assert result["valid"] and result["events_checked"] >= 6
    assert ledger.list_events(2)[0]["seq"] == result["events_checked"]


def test_sqlite_default_backend():
    ledger = make_sqlite()
    assert ledger.backend == "sqlite"
    exercise(ledger)


def test_sqlite_survives_reopen():
    path = tempfile.mktemp(suffix=".sqlite3")
    EventLedger(path, KEY).append("e1", "test_event", {})
    reopened = EventLedger(path, KEY)
    assert reopened.append("e2", "test_event", {})["seq"] == 2
    assert reopened.verify()["valid"]


def test_postgres_dialect_placeholders():
    ledger = EventLedger.__new__(EventLedger)
    ledger.backend = "postgres"
    assert ledger._q("SELECT * FROM t WHERE a=? AND b=?") == "SELECT * FROM t WHERE a=%s AND b=%s"
    ledger.backend = "sqlite"
    assert ledger._q("SELECT * FROM t WHERE a=?") == "SELECT * FROM t WHERE a=?"


@pytest.mark.skipif(not os.getenv("CCE_TEST_DATABASE_URL"),
                    reason="set CCE_TEST_DATABASE_URL to a throwaway Postgres to run")
def test_postgres_backend_integration():
    ledger = EventLedger("./unused.sqlite3", KEY, database_url=os.environ["CCE_TEST_DATABASE_URL"])
    assert ledger.backend == "postgres"
    exercise(ledger)
