"""Seed, score and (re)load data. Keeps DB access out of the engine itself."""
import os
from datetime import datetime

from sqlalchemy import delete, select, func
from sqlalchemy.orm import Session

from . import audit
from .auth import hash_pw, make_user
from .config import ALERT_THRESHOLD, RULE_VERSION
from .engine import run_detection
from .generator import generate
from .models import Account, Alert, Txn, User

DEMO_USERS = [("analyst", "analyst"), ("supervisor", "supervisor")]


def seed_users(session: Session):
    """Create the role accounts, remove older demo accounts, and keep every password equal to
    DEMO_PASSWORD. Changing that variable in Render and redeploying is how you change it."""
    pw = os.getenv("DEMO_PASSWORD", "sentinel-demo")
    wanted = {name for name, _ in DEMO_USERS}
    existing = {u.username: u for u in session.scalars(select(User))}
    for name, user in existing.items():
        if name not in wanted:
            session.delete(user)
    for name, role in DEMO_USERS:
        user = existing.get(name)
        if user is None:
            session.add(make_user(name, role, pw))
        elif user.pw_hash != hash_pw(pw, user.salt):
            fresh = make_user(name, role, pw)
            user.salt, user.pw_hash = fresh.salt, fresh.pw_hash
    session.commit()


def load_dataset(session: Session, seed: int = 42, actor: str = "system", role: str = "system"):
    """Replace accounts/transactions/alerts with a fresh synthetic dataset and score it.
    The audit log is never touched: it records that the reset happened."""
    session.execute(delete(Alert))
    session.execute(delete(Txn))
    session.execute(delete(Account))
    data = generate(seed=seed)
    accounts = {a["vpa"]: a for a in data["accounts"]}
    results = run_detection(data["txns"], accounts)
    now = datetime.utcnow()
    alerts = []
    for t in data["txns"]:
        r = results[t["id"]]
        t["score"], t["band"] = r["score"], r["band"]
        if r["score"] >= ALERT_THRESHOLD:
            alerts.append(Alert(txn_id=t["id"], score=r["score"], band=r["band"], status="NEW",
                                reasons=r["reasons"], raw_total=r["raw_total"], rule_version=RULE_VERSION,
                                created_at=now, updated_at=now))
    session.bulk_insert_mappings(Account, data["accounts"])
    session.bulk_insert_mappings(Txn, data["txns"])
    session.add_all(alerts)
    alerts = len(alerts)
    audit.append(session, actor, role, "DETECTION_RUN",
                 detail={"seed": seed, "transactions": len(data["txns"]), "alerts_created": alerts,
                         "threshold": ALERT_THRESHOLD})
    session.commit()
    return {"transactions": len(data["txns"]), "alerts": alerts}


def ensure_seeded(session: Session):
    seed_users(session)
    if not session.scalar(select(func.count()).select_from(Txn)):
        load_dataset(session)
