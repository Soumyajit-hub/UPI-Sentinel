from collections import defaultdict
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.engine import run_detection
from app.generator import generate
from app.main import app


@pytest.fixture(scope="module")
def dataset():
    d = generate(seed=42, now=datetime(2026, 12, 18, 12, 0, 0))
    acc = {a["vpa"]: a for a in d["accounts"]}
    return d, run_detection(d["txns"], acc)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client, user="analyst"):
    r = client.post("/api/auth/login", json={"username": user, "password": "sentinel-demo"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_generator_is_deterministic():
    a = generate(seed=5, now=datetime(2026, 1, 1))
    b = generate(seed=5, now=datetime(2026, 1, 1))
    assert a["txns"] == b["txns"]


def test_every_score_is_traceable(dataset):
    _, res = dataset
    for r in res.values():
        assert r["raw_total"] == sum(x["points"] for x in r["reasons"])
        assert r["score"] == min(100, r["raw_total"])
        assert all(x["evidence"] for x in r["reasons"])


def test_all_planted_cases_flagged_and_precision_reasonable(dataset):
    d, res = dataset
    caught = defaultdict(bool)
    alerted = [t for t in d["txns"] if res[t["id"]]["score"] >= 40]
    for t in d["txns"]:
        if t["scenario_id"]:
            caught[t["scenario_id"]] |= res[t["id"]]["score"] >= 40
    assert sum(caught.values()) >= 0.85 * len(caught)
    assert sum(1 for t in alerted if t["scenario"]) / len(alerted) > 0.6


def test_merchants_never_flagged_as_mules(dataset):
    d, res = dataset
    merchants = {a["vpa"] for a in d["accounts"] if a["kind"] == "MERCHANT"}
    for t in d["txns"]:
        if t["payer"] in merchants:
            assert all(r["code"] != "mule_cashout" for r in res[t["id"]]["reasons"])


def test_no_future_leakage():
    """Scoring a transaction must not change when later transactions are removed."""
    d = generate(seed=3, now=datetime(2026, 12, 18))
    acc = {a["vpa"]: a for a in d["accounts"]}
    full = run_detection(d["txns"], acc)
    cut = d["txns"][: len(d["txns"]) // 2]
    part = run_detection(cut, acc)
    for t in cut[-300:]:
        f = [r for r in full[t["id"]]["reasons"] if r["code"] != "anomaly"]
        p = [r for r in part[t["id"]]["reasons"] if r["code"] != "anomaly"]
        assert f == p


def test_requires_login(client):
    assert client.get("/api/alerts").status_code == 401
    assert client.post("/api/auth/login", json={"username": "analyst", "password": "bad"}).status_code == 401


def test_case_workflow_and_audit_chain(client):
    h = login(client)
    items = client.get("/api/alerts?band=HIGH&status=NEW", headers=h).json()["items"]
    assert items and items[0]["score"] >= 70
    aid = items[0]["id"]

    detail = client.get(f"/api/alerts/{aid}", headers=h).json()
    assert detail["alert"]["reasons"] and "scenario" not in str(detail)   # ground truth never leaks to analysts
    assert detail["allowed"] == ["UNDER_REVIEW"]

    # cannot skip review, cannot close without a note
    assert client.post(f"/api/alerts/{aid}/transition", headers=h, json={"to": "CONFIRMED", "note": "x" * 30}).status_code == 409
    assert client.post(f"/api/alerts/{aid}/transition", headers=h, json={"to": "UNDER_REVIEW"}).status_code == 200
    assert client.post(f"/api/alerts/{aid}/transition", headers=h, json={"to": "CONFIRMED", "note": "short"}).status_code == 422
    assert client.post(f"/api/alerts/{aid}/transition", headers=h, json={"to": "ESCALATED", "note": "Large transfer at 2am on a new device; needs supervisor."}).status_code == 200

    # analyst cannot decide an escalated case; supervisor can
    assert client.post(f"/api/alerts/{aid}/transition", headers=h, json={"to": "CONFIRMED", "note": "Trying to close this myself."}).status_code == 403
    sup = login(client, "supervisor")
    assert client.post(f"/api/alerts/{aid}/transition", headers=sup, json={"to": "CONFIRMED", "note": "Customer confirmed they did not make these payments."}).status_code == 200
    assert client.post(f"/api/alerts/{aid}/transition", headers=sup, json={"to": "FALSE_POSITIVE", "note": "Changing my mind after closure."}).status_code == 409

    events = client.get(f"/api/audit?alert_id={aid}", headers=h).json()["items"]
    assert [e["detail"]["to"] for e in reversed(events)] == ["UNDER_REVIEW", "ESCALATED", "CONFIRMED"]
    assert client.get("/api/audit/verify", headers=h).json()["valid"] is True


def test_tampering_is_detected(client):
    h = login(client)
    from app.db import engine
    with engine.begin() as conn:     # bypass the ORM guard, as an attacker with DB access would
        conn.execute(text("UPDATE audit_log SET actor='someone.else' WHERE id = (SELECT MIN(id) + 1 FROM audit_log)"))
    v = client.get("/api/audit/verify", headers=h).json()
    assert v["valid"] is False and v["broken_at"] is not None


def test_orm_blocks_audit_edits(client):
    from app.db import SessionLocal
    from app.models import AuditEntry
    with SessionLocal() as s:
        e = s.query(AuditEntry).first()
        e.actor = "x"
        with pytest.raises(RuntimeError):
            s.flush()


def test_password_hint_only_after_wrong_password(client, monkeypatch):
    # no failed attempt yet for the supervisor: nothing is revealed
    assert client.post("/api/auth/hint", json={"username": "supervisor"}).status_code == 403
    assert client.post("/api/auth/login", json={"username": "supervisor", "password": "wrong"}).status_code == 401
    r = client.post("/api/auth/hint", json={"username": "supervisor"})
    assert r.status_code == 200 and r.json()["password"] == "sentinel-demo"
    assert client.post("/api/auth/login", json={"username": "supervisor", "password": r.json()["password"]}).status_code == 200
    h = login(client)
    assert "PASSWORD_HINT_SHOWN" in [e["action"] for e in client.get("/api/audit?limit=5", headers=h).json()["items"]]
    # can be switched off
    monkeypatch.setenv("SHOW_PASSWORD_HINT", "false")
    client.post("/api/auth/login", json={"username": "supervisor", "password": "wrong"})
    assert client.post("/api/auth/hint", json={"username": "supervisor"}).status_code == 403
