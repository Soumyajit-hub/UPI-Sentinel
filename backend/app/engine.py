"""Detection engine: point-in-time features, rules, anomaly model, scoring, explanations.

Transactions are processed in time order and each one is scored using ONLY what the
system knew before it happened, so no future information leaks into a score.
"""
import math
from bisect import insort
from collections import Counter, defaultdict, deque
from datetime import timedelta

import numpy as np
from sklearn.ensemble import IsolationForest

from .config import (ALERT_THRESHOLD, ANOMALY_MAX_POINTS, BAND_HIGH, HISTORY_MIN, WEIGHTS)


def inr(x: float) -> str:
    x = int(round(x))
    s = str(abs(x))
    if len(s) > 3:
        head, tail, parts = s[:-3], s[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if x < 0 else "") + "₹" + s


def band_for(score: int) -> str:
    if score >= BAND_HIGH:
        return "HIGH"
    if score >= ALERT_THRESHOLD:
        return "MEDIUM"
    return "LOW"


def _reason(code, label, evidence, points=None):
    return {"code": code, "label": label, "evidence": evidence, "points": WEIGHTS[code] if points is None else points}


def _new_state():
    return {"n": 0, "amounts": [], "payees": set(), "devices": {}, "cities": set(),
            "hours": Counter(), "recent": deque(), "collects": defaultdict(list)}


def _minutes(delta):
    return max(0, int(delta.total_seconds() // 60))


def run_detection(txns, accounts):
    """txns: list of dicts (id, ts, payer, payee, amount, kind, device_id, city, status).
    accounts: {vpa: {kind, opened_at, ...}}.
    Returns {txn_id: {"score", "band", "raw_total", "reasons"}}."""
    txns = sorted(txns, key=lambda t: (t["ts"], t["id"]))
    state = {}
    inbound = defaultdict(deque)   # account -> deque[(ts, payer, amount)]
    results, rows, ctx = {}, [], []

    for t in txns:
        ts, payer, payee, amt = t["ts"], t["payer"], t["payee"], t["amount"]
        st = state.setdefault(payer, _new_state())
        has_hist = st["n"] >= HISTORY_MIN
        reasons = []
        payer_acct, payee_acct = accounts.get(payer, {}), accounts.get(payee, {})

        # prune windows
        while st["recent"] and st["recent"][0][0] < ts - timedelta(minutes=60):
            st["recent"].popleft()
        for acct in (payer, payee):
            dq = inbound[acct]
            while dq and dq[0][0] < ts - timedelta(hours=24):
                dq.popleft()

        median = st["amounts"][len(st["amounts"]) // 2] if st["amounts"] else 0
        ratio = amt / median if median else 0.0
        new_payee = has_hist and payee not in st["payees"]

        # --- amount ------------------------------------------------------
        if has_hist and median > 0:
            ev = f"{inr(amt)} against a typical {inr(median)} for this account ({ratio:.0f}x)"
            if ratio >= 15 and amt >= 10000:
                reasons.append(_reason("unusual_amount_high", "Unusual amount", ev, WEIGHTS["unusual_amount_high"]))
            elif ratio >= 8 and amt >= 5000:
                reasons.append(_reason("unusual_amount", "Unusual amount", ev, WEIGHTS["unusual_amount"]))

        # --- beneficiary --------------------------------------------------
        if new_payee and t["kind"] == "PAY":
            reasons.append(_reason("new_payee", "New payee", f"No earlier payment from this account to {payee}"))
            if amt >= 10000:
                reasons.append(_reason("new_payee_large", "Large first-time transfer",
                                       f"{inr(amt)} sent to a payee never paid before"))
        if payee_acct.get("kind") == "INDIVIDUAL" and amt >= 5000:
            age = (ts - payee_acct["opened_at"]).days
            if age < 30:
                reasons.append(_reason("young_payee_account", "Recently opened payee account",
                                       f"Payee account opened {age} days ago"))

        # --- device / location / hour ------------------------------------
        if has_hist:
            first_seen = st["devices"].get(t["device_id"])
            if first_seen is None or ts - first_seen <= timedelta(minutes=60):
                when = "never seen on this account before" if first_seen is None else \
                    f"first seen {_minutes(ts - first_seen)} minutes ago"
                reasons.append(_reason("new_device", "New or recently added device", f"Device {t['device_id']} {when}"))
                if amt >= 5000:
                    reasons.append(_reason("new_device_high_value", "High-value payment on new device",
                                           f"{inr(amt)} sent from a device that is {'new' if first_seen is None else 'under an hour old'}"))
            if t["city"] not in st["cities"]:
                reasons.append(_reason("new_location", "New location",
                                       f"Transaction from {t['city']}; account normally transacts from {', '.join(sorted(st['cities']))}"))
            if ts.hour < 5 and st["n"] >= 10:
                share = sum(st["hours"][h] for h in range(5)) / st["n"]
                if share < 0.05:
                    reasons.append(_reason("odd_hour", "Unusual hour",
                                           f"At {ts:%H:%M}; only {share:.0%} of this account's history falls between 00:00 and 05:00"))

        # --- frequency ----------------------------------------------------
        in10 = 1 + sum(1 for r in st["recent"] if r[0] >= ts - timedelta(minutes=10))
        if in10 >= 5:
            first = min(r[0] for r in st["recent"] if r[0] >= ts - timedelta(minutes=10))
            reasons.append(_reason("burst", "Burst of transactions", f"{in10} transactions in {max(1, _minutes(ts - first))} minutes"))
        if 9000 <= amt <= 9999:
            near = 1 + sum(1 for r in st["recent"] if 9000 <= r[1] <= 9999)
            if near >= 3:
                reasons.append(_reason("structuring", "Amounts just under ₹10,000",
                                       f"{near} payments between ₹9,000 and ₹9,999 within an hour"))

        # --- network: mule cash-out / collecting account ------------------
        if payer_acct.get("kind") != "MERCHANT":
            ib = [r for r in inbound[payer] if r[0] >= ts - timedelta(hours=6)]
            payers_in = {r[1] for r in ib}
            total_in = sum(r[2] for r in ib)
            if len(payers_in) >= 4 and ib and ts - ib[-1][0] <= timedelta(minutes=60) and amt >= 0.4 * total_in:
                reasons.append(_reason("mule_cashout", "Possible mule: fast cash-out",
                                       f"Received {inr(total_in)} from {len(payers_in)} different payers in 6 hours; "
                                       f"sending {inr(amt)} onward {_minutes(ts - ib[-1][0])} minutes after the last deposit"))
        if payee_acct.get("kind") == "INDIVIDUAL":
            ib = [r for r in inbound[payee] if r[0] >= ts - timedelta(hours=6)]
            n_payers = len({r[1] for r in ib} | {payer})
            if n_payers >= 5:
                reasons.append(_reason("collecting_many_payers", "Collecting from many payers",
                                       f"Payee has received money from {n_payers} different payers in 6 hours"))

        # --- collect requests ---------------------------------------------
        if t["kind"] == "COLLECT":
            if has_hist and payee not in st["payees"]:
                reasons.append(_reason("collect_unknown", "Collect request from unknown account",
                                       f"{payee} has never been paid by this account"))
            n24 = 1 + sum(1 for c in st["collects"][payee] if c >= ts - timedelta(hours=24))
            if n24 >= 3:
                reasons.append(_reason("collect_repeat", "Repeated collect requests",
                                       f"{n24} collect requests from {payee} within 24 hours"))

        # --- anomaly features (point in time) -----------------------------
        age_days = (ts - payee_acct["opened_at"]).days if payee_acct else 3650
        fan_in = len({r[1] for r in inbound[payee]})
        feat = [math.log1p(amt), math.log1p(ratio) if has_hist else 0.0,
                math.sin(2 * math.pi * ts.hour / 24), math.cos(2 * math.pi * ts.hour / 24),
                float(in10), 1.0 if new_payee else 0.0,
                1.0 if (has_hist and t["device_id"] not in st["devices"]) else 0.0,
                1.0 if (has_hist and t["city"] not in st["cities"]) else 0.0,
                math.log1p(max(age_days, 0)), math.log1p(fan_in), 1.0 if t["kind"] == "COLLECT" else 0.0]
        rows.append(feat)
        ctx.append({"id": t["id"], "amount": amt, "ratio": ratio, "burst": in10, "fan_in": fan_in,
                    "age": age_days, "hour": ts.hour})
        results[t["id"]] = {"reasons": reasons}

        # --- update state AFTER scoring -----------------------------------
        st["n"] += 1
        insort(st["amounts"], amt)
        if t["status"] == "SUCCESS":
            st["payees"].add(payee)   # "known" means money actually moved
        st["devices"].setdefault(t["device_id"], ts)
        st["cities"].add(t["city"])
        st["hours"][ts.hour] += 1
        st["recent"].append((ts, amt))
        if t["kind"] == "COLLECT":
            st["collects"][payee].append(ts)
        if t["status"] != "FAILED":
            inbound[payee].append((ts, payer, amt))

    # --- anomaly model: unsupervised, contributes a capped number of points --
    X = np.array(rows)
    pct = np.zeros(len(rows))
    if len(rows) >= 50:
        model = IsolationForest(n_estimators=150, random_state=7, n_jobs=1).fit(X)
        raw = -model.decision_function(X)
        pct = raw.argsort().argsort() / (len(raw) - 1)
    pop = {k: np.array([c[k] for c in ctx]) for k in ("amount", "ratio", "burst", "fan_in", "age")}

    for i, c in enumerate(ctx):
        pts = int(round(ANOMALY_MAX_POINTS * min(1.0, max(0.0, (pct[i] - 0.90) / 0.10))))
        reasons = results[c["id"]]["reasons"]
        if pts > 0:
            notes = []
            for key, label, fmt in (("amount", "amount", inr), ("ratio", "amount vs usual", lambda v: f"{v:.0f}x"),
                                    ("burst", "transactions in 10 min", lambda v: f"{int(v)}"),
                                    ("fan_in", "payers into payee (24h)", lambda v: f"{int(v)}")):
                ext = float((pop[key] < c[key]).mean())
                if ext >= 0.95:
                    notes.append((ext, f"{label} {fmt(c[key])} (in the top {max(1, round((1 - ext) * 100))}% of all transactions)"))
            ext = float((pop["age"] > c["age"]).mean())
            if ext >= 0.95:
                notes.append((ext, f"payee account only {max(c['age'], 0)} days old"))
            notes.sort(reverse=True)
            ev = "Unusual combination: " + "; ".join(n for _, n in notes[:2]) if notes else \
                "Unusual combination of amount, timing and counterparty behaviour"
            reasons.append({"code": "anomaly", "label": "Anomaly model", "evidence": ev, "points": pts})
        raw_total = sum(r["points"] for r in reasons)
        score = min(100, raw_total)
        results[c["id"]].update(score=score, band=band_for(score), raw_total=raw_total)
    return results
