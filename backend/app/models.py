from datetime import datetime
from sqlalchemy import String, Integer, Float, DateTime, Text, JSON, event
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base


class Account(Base):
    __tablename__ = "accounts"
    vpa: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))          # INDIVIDUAL | MERCHANT
    city: Mapped[str] = mapped_column(String(40))
    opened_at: Mapped[datetime] = mapped_column(DateTime)


class Txn(Base):
    __tablename__ = "txns"
    id: Mapped[str] = mapped_column(String(12), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    payer: Mapped[str] = mapped_column(String(80), index=True)
    payee: Mapped[str] = mapped_column(String(80), index=True)
    amount: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(8))            # PAY | COLLECT
    device_id: Mapped[str] = mapped_column(String(40), index=True)
    city: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10))         # SUCCESS | FAILED | DECLINED
    score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    band: Mapped[str] = mapped_column(String(8), default="LOW")
    # Ground truth from the synthetic generator. Used ONLY by the Evaluation page,
    # never by detection and never shown in the case view.
    scenario: Mapped[str | None] = mapped_column(String(30), nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    txn_id: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    score: Mapped[int] = mapped_column(Integer, index=True)
    band: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), default="NEW", index=True)
    assignee: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasons: Mapped[list] = mapped_column(JSON)              # snapshot: later rule changes don't rewrite history
    raw_total: Mapped[int] = mapped_column(Integer)
    rule_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AuditEntry(Base):
    """Append-only, hash-chained. UPDATE and DELETE are blocked at the ORM layer here;
    on Postgres you should also revoke those privileges (see README)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(40))
    role: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(32), index=True)
    alert_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSON)
    rule_version: Mapped[str] = mapped_column(String(40))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


@event.listens_for(AuditEntry, "before_update")
def _no_update(mapper, connection, target):
    raise RuntimeError("Audit entries are append-only and cannot be modified.")


@event.listens_for(AuditEntry, "before_delete")
def _no_delete(mapper, connection, target):
    raise RuntimeError("Audit entries are append-only and cannot be deleted.")


class User(Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(40), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))            # analyst | supervisor
    salt: Mapped[str] = mapped_column(String(32))
    pw_hash: Mapped[str] = mapped_column(String(64))
