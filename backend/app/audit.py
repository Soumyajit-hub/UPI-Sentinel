"""Append-only, hash-chained audit log.

Each entry's hash covers its own content plus the previous entry's hash, so editing or
removing any earlier row breaks every hash after it and verify() reports where."""
import hashlib
import json
import threading
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import RULE_VERSION
from .models import AuditEntry

GENESIS = "0" * 64
_lock = threading.Lock()


def _digest(payload: dict, prev_hash: str) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


def _payload(e) -> dict:
    return {"ts": e.ts, "actor": e.actor, "role": e.role, "action": e.action,
            "alert_id": e.alert_id, "detail": e.detail, "rule_version": e.rule_version}


def append(session: Session, actor: str, role: str, action: str, alert_id=None, detail=None) -> AuditEntry:
    with _lock:   # single-process guard; for multiple instances use a DB-level lock or sequence
        last = session.execute(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(1)).scalar_one_or_none()
        prev = last.hash if last else GENESIS
        entry = AuditEntry(ts=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
                           actor=actor, role=role, action=action, alert_id=alert_id,
                           detail=detail or {}, rule_version=RULE_VERSION, prev_hash=prev, hash="")
        entry.hash = _digest(_payload(entry), prev)
        session.add(entry)
        session.flush()
        return entry


def verify(session: Session) -> dict:
    prev, count = GENESIS, 0
    for e in session.execute(select(AuditEntry).order_by(AuditEntry.id)).scalars():
        count += 1
        if e.prev_hash != prev or _digest(_payload(e), prev) != e.hash:
            return {"valid": False, "entries": count, "broken_at": e.id}
        prev = e.hash
    return {"valid": True, "entries": count, "broken_at": None}
