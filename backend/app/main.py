import os
import statistics
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import audit, auth
from .config import (ALERT_THRESHOLD, CLOSING_STATES, MIN_NOTE_LENGTH, RULE_CATALOGUE, RULE_VERSION)
from .db import Base, SessionLocal, engine, get_session
from .models import Account, Alert, AuditEntry, Txn
from .pipeline import ensure_seeded, load_dataset

STATUSES = ["NEW", "UNDER_REVIEW", "ESCALATED", "CONFIRMED", "FALSE_POSITIVE"]
TRANSITIONS = {
    "NEW": {"UNDER_REVIEW"},
    "UNDER_REVIEW": {"CONFIRMED", "FALSE_POSITIVE", "ESCALATED"},
    "ESCALATED": {"CONFIRMED", "FALSE_POSITIVE"},
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        ensure_seeded(s)
    yield


app = FastAPI(title="UPI Sentinel", version="1.0", lifespan=lifespan)


# ---------- helpers ------------------------------------------------------------
def iso(d):
    return d.isoformat() if d else None


def txn_dict(t: Txn):
    return {"id": t.id, "ts": iso(t.ts), "payer": t.payer, "payee": t.payee, "amount": t.amount,
            "kind": t.kind, "device_id": t.device_id, "city": t.city, "status": t.status,
            "score": t.score, "band": t.band}


def alert_row(a: Alert, t: Txn):
    return {"id": a.id, "txn_id": a.txn_id, "ts": iso(t.ts), "payer": t.payer, "payee": t.payee,
            "amount": t.amount, "kind": t.kind, "score": a.score, "band": a.band, "status": a.status,
            "assignee": a.assignee, "reasons": [r["label"] for r in a.reasons if r["points"] > 0][:3]}


def get_alert(s: Session, alert_id: int) -> Alert:
    a = s.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, "Alert not found.")
    return a


def audit_dict(e: AuditEntry):
    return {"id": e.id, "ts": e.ts, "actor": e.actor, "role": e.role, "action": e.action,
            "alert_id": e.alert_id, "detail": e.detail, "rule_version": e.rule_version,
            "prev_hash": e.prev_hash, "hash": e.hash}


# ---------- public ---------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"ok": True, "rule_version": RULE_VERSION}


class LoginIn(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(body: LoginIn, s: Session = Depends(get_session)):
    return auth.login(s, body.username.strip(), body.password)


class HintIn(BaseModel):
    username: str


@app.post("/api/auth/hint")
def password_hint(body: HintIn, s: Session = Depends(get_session)):
    return auth.password_hint(s, body.username.strip())


@app.get("/api/me")
def me(user: dict = Depends(auth.current_user)):
    return user


# ---------- alerts ---------------------------------------------------------------
@app.get("/api/alerts")
def list_alerts(status: str | None = None, band: str | None = None, q: str | None = None,
                limit: int = Query(100, le=500), offset: int = 0,
                user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    stmt = select(Alert, Txn).join(Txn, Txn.id == Alert.txn_id)
    if status:
        stmt = stmt.where(Alert.status == status)
    if band:
        stmt = stmt.where(Alert.band == band)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where((Txn.payer.ilike(like)) | (Txn.payee.ilike(like)) | (Txn.id.ilike(like)))
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = s.execute(stmt.order_by(Alert.score.desc(), Txn.ts.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [alert_row(a, t) for a, t in rows]}


def account_profile(s: Session, payer: str, before: datetime):
    hist = s.execute(select(Txn).where(Txn.payer == payer, Txn.ts < before).order_by(Txn.ts)).scalars().all()
    if not hist:
        return {"history_count": 0}
    amounts = sorted(h.amount for h in hist)
    hours = Counter(h.ts.hour for h in hist)
    acct = s.get(Account, payer)
    return {
        "history_count": len(hist),
        "median_amount": statistics.median(amounts),
        "p95_amount": amounts[int(0.95 * (len(amounts) - 1))],
        "max_amount": amounts[-1],
        "known_payees": len({h.payee for h in hist if h.status == "SUCCESS"}),
        "devices": sorted({h.device_id for h in hist}),
        "cities": sorted({h.city for h in hist}),
        "busiest_hours": [h for h, _ in hours.most_common(3)],
        "account_age_days": (before - acct.opened_at).days if acct else None,
    }


def linked_accounts(s: Session, t: Txn):
    links = []
    same_dev = s.execute(select(Txn.payer, func.count()).where(Txn.device_id == t.device_id, Txn.payer != t.payer)
                         .group_by(Txn.payer)).all()
    links += [{"vpa": v, "relation": "Used the same device", "count": c} for v, c in same_dev]
    same_payee = s.execute(select(Txn.payer, func.count()).where(
        Txn.payee == t.payee, Txn.payer != t.payer, Txn.ts >= t.ts - timedelta(hours=24), Txn.ts <= t.ts)
        .group_by(Txn.payer).limit(15)).all()
    links += [{"vpa": v, "relation": "Also paid this payee within 24h", "count": c} for v, c in same_payee]
    outflow = s.execute(select(Txn.payee, func.count()).where(
        Txn.payer == t.payee, Txn.ts >= t.ts, Txn.ts <= t.ts + timedelta(hours=24))
        .group_by(Txn.payee).limit(10)).all()
    links += [{"vpa": v, "relation": "Payee sent money on to this account", "count": c} for v, c in outflow]
    if t.kind == "COLLECT":
        others = s.execute(select(Txn.payer, func.count()).where(Txn.payee == t.payee, Txn.kind == "COLLECT", Txn.payer != t.payer)
                           .group_by(Txn.payer).limit(10)).all()
        links += [{"vpa": v, "relation": "Also received collect requests from this requester", "count": c} for v, c in others]
    return links


@app.get("/api/alerts/{alert_id}")
def alert_detail(alert_id: int, user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    a = get_alert(s, alert_id)
    t = s.get(Txn, a.txn_id)
    recent = s.execute(select(Txn).where(Txn.payer == t.payer, Txn.ts <= t.ts, Txn.ts >= t.ts - timedelta(hours=48))
                       .order_by(Txn.ts.desc()).limit(15)).scalars().all()
    events = s.execute(select(AuditEntry).where(AuditEntry.alert_id == alert_id).order_by(AuditEntry.id)).scalars().all()
    return {
        "alert": {**alert_row(a, t), "reasons": a.reasons, "raw_total": a.raw_total, "rule_version": a.rule_version,
                  "resolution_note": a.resolution_note, "created_at": iso(a.created_at), "updated_at": iso(a.updated_at)},
        "transaction": txn_dict(t),
        "profile": account_profile(s, t.payer, t.ts),
        "payee_account": (lambda x: {"vpa": x.vpa, "kind": x.kind, "city": x.city, "age_days": (t.ts - x.opened_at).days} if x else None)(s.get(Account, t.payee)),
        "linked": linked_accounts(s, t),
        "recent": [txn_dict(r) for r in recent],
        "events": [audit_dict(e) for e in events],
        "allowed": sorted(TRANSITIONS.get(a.status, set()) if not (a.status == "ESCALATED" and user["role"] != "supervisor") else set()),
        "min_note_length": MIN_NOTE_LENGTH,
    }


class TransitionIn(BaseModel):
    to: str
    note: str | None = None


@app.post("/api/alerts/{alert_id}/transition")
def transition(alert_id: int, body: TransitionIn, user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    a = get_alert(s, alert_id)
    if body.to not in TRANSITIONS.get(a.status, set()):
        raise HTTPException(409, f"A case in {a.status} cannot move to {body.to}.")
    if a.status == "ESCALATED" and user["role"] != "supervisor":
        raise HTTPException(403, "Escalated cases can only be decided by a supervisor.")
    note = (body.note or "").strip()
    if body.to != "UNDER_REVIEW" and len(note) < MIN_NOTE_LENGTH:
        raise HTTPException(422, f"Add a note of at least {MIN_NOTE_LENGTH} characters explaining the decision.")
    before = a.status
    a.status, a.updated_at = body.to, datetime.utcnow()
    if body.to == "UNDER_REVIEW":
        a.assignee = user["username"]
    if body.to in CLOSING_STATES:
        a.resolution_note = note
    audit.append(s, user["username"], user["role"], "STATUS_CHANGED", a.id,
                 {"from": before, "to": body.to, "note": note or None, "score": a.score,
                  "reasons": [r["code"] for r in a.reasons], "rule_version": a.rule_version})
    s.commit()
    return {"id": a.id, "status": a.status}


class NoteIn(BaseModel):
    note: str


@app.post("/api/alerts/{alert_id}/notes")
def add_note(alert_id: int, body: NoteIn, user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    a = get_alert(s, alert_id)
    note = body.note.strip()
    if len(note) < 3:
        raise HTTPException(422, "Write a note before saving.")
    audit.append(s, user["username"], user["role"], "NOTE_ADDED", a.id, {"note": note})
    s.commit()
    return {"ok": True}


# ---------- dashboards -----------------------------------------------------------
@app.get("/api/stats")
def stats(user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    by_status = dict(s.execute(select(Alert.status, func.count()).group_by(Alert.status)).all())
    by_band = dict(s.execute(select(Alert.band, func.count()).group_by(Alert.band)).all())
    open_high = s.scalar(select(func.count()).select_from(Alert).where(Alert.band == "HIGH", Alert.status.in_(["NEW", "UNDER_REVIEW", "ESCALATED"])))
    per_day = defaultdict(int)
    for (ts,) in s.execute(select(Txn.ts).join(Alert, Alert.txn_id == Txn.id)):
        per_day[ts.date().isoformat()] += 1
    return {
        "transactions": s.scalar(select(func.count()).select_from(Txn)),
        "alerts": sum(by_status.values()),
        "by_status": {k: by_status.get(k, 0) for k in STATUSES},
        "by_band": {"HIGH": by_band.get("HIGH", 0), "MEDIUM": by_band.get("MEDIUM", 0)},
        "open_high": open_high,
        "alerts_per_day": [{"day": d, "count": c} for d, c in sorted(per_day.items())],
        "rule_version": RULE_VERSION,
        "threshold": ALERT_THRESHOLD,
    }


@app.get("/api/rules")
def rules(user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    """Rule catalogue plus how analysts have actually judged each rule's alerts."""
    perf = defaultdict(lambda: {"alerts": 0, "confirmed": 0, "false_positive": 0})
    for a in s.execute(select(Alert)).scalars():
        for code in {r["code"] for r in a.reasons}:
            p = perf[code]
            p["alerts"] += 1
            p["confirmed"] += a.status == "CONFIRMED"
            p["false_positive"] += a.status == "FALSE_POSITIVE"
    out = []
    for r in RULE_CATALOGUE:
        agg = {"alerts": 0, "confirmed": 0, "false_positive": 0}
        for c in r["codes"]:
            for k in agg:
                agg[k] += perf[c][k]
        decided = agg["confirmed"] + agg["false_positive"]
        out.append({**r, **agg, "analyst_precision": round(agg["confirmed"] / decided, 2) if decided else None})
    return {"rule_version": RULE_VERSION, "rules": out, "threshold": ALERT_THRESHOLD}


@app.get("/api/evaluation")
def evaluation(user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    """Compares scores with the generator's planted ground truth. Only meaningful on synthetic data."""
    rows = s.execute(select(Txn.id, Txn.ts, Txn.score, Txn.scenario, Txn.scenario_id)).all()
    if not rows:
        return {"thresholds": [], "scenarios": []}
    days = max(1, (max(r.ts for r in rows) - min(r.ts for r in rows)).days)
    instances = {r.scenario_id: r.scenario for r in rows if r.scenario_id}

    def at(th):
        alerted = [r for r in rows if r.score >= th]
        hit = [r for r in alerted if r.scenario_id]
        caught = {r.scenario_id for r in hit}
        return {"threshold": th, "alerts": len(alerted),
                "precision": round(len(hit) / len(alerted), 3) if alerted else None,
                "cases_caught": len(caught), "cases_total": len(instances),
                "case_recall": round(len(caught) / len(instances), 3) if instances else None,
                "alerts_per_day": round(len(alerted) / days, 1)}

    sweep = [at(t) for t in (30, 40, 50, 60, 70, 80)]
    caught = {r.scenario_id for r in rows if r.scenario_id and r.score >= ALERT_THRESHOLD}
    names = {"account_takeover": "Account takeover", "mule_ring": "Mule ring", "collect_scam": "Collect-request scam", "structuring": "Structuring"}
    per = []
    for sc, label in names.items():
        ids = [i for i, v in instances.items() if v == sc]
        per.append({"scenario": label, "cases": len(ids), "caught": sum(i in caught for i in ids)})
    return {"current": at(ALERT_THRESHOLD), "thresholds": sweep, "scenarios": per,
            "note": "Synthetic data with planted fraud. Strong numbers here show the logic works as designed, not how it would perform on real traffic."}


@app.get("/api/audit")
def audit_list(alert_id: int | None = None, limit: int = Query(100, le=500), offset: int = 0,
               user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    stmt = select(AuditEntry)
    if alert_id is not None:
        stmt = stmt.where(AuditEntry.alert_id == alert_id)
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = s.execute(stmt.order_by(AuditEntry.id.desc()).limit(limit).offset(offset)).scalars().all()
    return {"total": total, "items": [audit_dict(e) for e in rows]}


@app.get("/api/audit/verify")
def audit_verify(user: dict = Depends(auth.current_user), s: Session = Depends(get_session)):
    return audit.verify(s)


class ResetIn(BaseModel):
    seed: int = 42


@app.post("/api/admin/reset")
def reset(body: ResetIn, user: dict = Depends(auth.require_supervisor), s: Session = Depends(get_session)):
    result = load_dataset(s, seed=body.seed, actor=user["username"], role=user["role"])
    return result


# ---------- serve the built frontend --------------------------------------------
DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
