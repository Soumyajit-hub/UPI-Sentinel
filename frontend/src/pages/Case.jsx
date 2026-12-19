import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { Band, Empty, Err, Ledger, Status, STATUS, Vpa, inr, when } from "../ui.jsx";

const ACTION_LABEL = { UNDER_REVIEW: "Start review", CONFIRMED: "Confirm suspicious", FALSE_POSITIVE: "Mark false positive", ESCALATED: "Escalate to supervisor" };

export default function Case({ id, user }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api(`/alerts/${id}`).then(setD).catch((e) => setError(e.message)), [id]);
  useEffect(() => { setD(null); setError(""); load(); }, [load]);

  if (error && !d) return <><a href="#/queue" className="back">Back to queue</a><Err error={error} /></>;
  if (!d) return <Empty>Loading case…</Empty>;
  const { alert: a, transaction: t, profile: p, linked, recent, events, allowed } = d;
  const closed = a.status === "CONFIRMED" || a.status === "FALSE_POSITIVE";
  const needsNote = (to) => to !== "UNDER_REVIEW";

  const act = async (to) => {
    setBusy(true); setError("");
    try { await api(`/alerts/${id}/transition`, { method: "POST", body: { to, note } }); setNote(""); await load(); }
    catch (e) { setError(e.message); }
    setBusy(false);
  };
  const addNote = async () => {
    setBusy(true); setError("");
    try { await api(`/alerts/${id}/notes`, { method: "POST", body: { note } }); setNote(""); await load(); }
    catch (e) { setError(e.message); }
    setBusy(false);
  };

  return (
    <>
      <a href="#/queue" className="back">Back to queue</a>
      <div className="case-head">
        <div className="bigscore" aria-label={`Risk score ${a.score} of 100`}><span>{a.score}</span><small>of 100</small></div>
        <div>
          <h2>{inr(t.amount)} {t.kind === "COLLECT" ? "collect request" : "payment"} <Band band={a.band} /> <Status status={a.status} /></h2>
          <p className="route"><Vpa v={t.payer} /> <span className="muted">paid</span> <Vpa v={t.payee} /></p>
          <p className="muted small">Case {a.id} · transaction {t.id} · {when(t.ts)} · {t.city} · device {t.device_id} · {t.status.toLowerCase()} · scored by {a.rule_version}</p>
        </div>
      </div>

      <div className="cols">
        <div>
          <section>
            <h3>Why this was flagged</h3>
            <Ledger reasons={a.reasons} rawTotal={a.raw_total} score={a.score} band={a.band} />
          </section>

          <section>
            <h3>What is normal for this account</h3>
            {p.history_count === 0 ? <p className="muted">No earlier transactions from this payer, so behavioural rules could not apply.</p> : (
              <dl className="facts">
                <div><dt>Earlier transactions</dt><dd>{p.history_count}</dd></div>
                <div><dt>Typical amount</dt><dd>{inr(p.median_amount)}</dd></div>
                <div><dt>Largest before this</dt><dd>{inr(p.max_amount)}</dd></div>
                <div><dt>Known payees</dt><dd>{p.known_payees}</dd></div>
                <div><dt>Usual hours</dt><dd>{p.busiest_hours.map((h) => `${String(h).padStart(2, "0")}:00`).join(", ")}</dd></div>
                <div><dt>Usual cities</dt><dd>{p.cities.join(", ")}</dd></div>
                <div><dt>Devices seen</dt><dd>{p.devices.length}</dd></div>
                <div><dt>Account age</dt><dd>{p.account_age_days} days</dd></div>
              </dl>
            )}
            {d.payee_account && <p className="small muted">Payee {d.payee_account.kind.toLowerCase()} account in {d.payee_account.city}, opened {d.payee_account.age_days} days before this transaction.</p>}
          </section>

          <section>
            <h3>Linked accounts</h3>
            {linked.length === 0 ? <p className="muted">No shared devices, payees or onward transfers found.</p> : (
              <table className="grid compact"><thead><tr><th>Account</th><th>Connection</th><th className="num">Transactions</th></tr></thead>
                <tbody>{linked.map((l, i) => <tr key={i}><td><Vpa v={l.vpa} /></td><td>{l.relation}</td><td className="num">{l.count}</td></tr>)}</tbody></table>
            )}
          </section>

          <section>
            <h3>Payer's last 48 hours</h3>
            <table className="grid compact"><thead><tr><th>When</th><th>Payee</th><th className="num">Amount</th><th>Status</th><th className="num">Score</th></tr></thead>
              <tbody>{recent.map((r) => (
                <tr key={r.id} className={r.id === t.id ? "current" : ""}>
                  <td className="nowrap">{when(r.ts)}</td><td><Vpa v={r.payee} /></td><td className="num">{inr(r.amount)}</td>
                  <td>{r.kind === "COLLECT" ? "collect, " : ""}{r.status.toLowerCase()}</td><td className="num">{r.score}</td>
                </tr>))}</tbody></table>
          </section>
        </div>

        <aside>
          <section className="decision">
            <h3>Decision</h3>
            {closed ? (
              <>
                <p><Status status={a.status} /> Decided by {events.length ? events[events.length - 1].actor : "an analyst"}.</p>
                <blockquote>{a.resolution_note}</blockquote>
              </>
            ) : (
              <>
                {allowed.length === 0 && <p className="muted">{a.status === "ESCALATED" ? "Waiting for a supervisor to decide this case." : "No actions available."}</p>}
                {allowed.some(needsNote) && (
                  <label>Note for the record <span className="muted small">(at least {d.min_note_length} characters; required to escalate or close)</span>
                    <textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you check, and why are you deciding this way?" />
                  </label>
                )}
                <div className="actions">
                  {allowed.map((to) => (
                    <button key={to} className={to === "CONFIRMED" ? "danger" : to === "UNDER_REVIEW" ? "primary" : ""} disabled={busy || (needsNote(to) && note.trim().length < d.min_note_length)} onClick={() => act(to)}>{ACTION_LABEL[to]}</button>
                  ))}
                </div>
              </>
            )}
            <Err error={error} />
          </section>

          <section>
            <h3>Case history</h3>
            {events.length === 0 ? <p className="muted">No actions recorded yet.</p> : (
              <ol className="timeline">
                {events.map((e) => (
                  <li key={e.id}>
                    <b>{e.action === "STATUS_CHANGED" ? `${STATUS[e.detail.from]} to ${STATUS[e.detail.to]}` : "Note added"}</b>
                    <span className="muted small">{e.actor} · {when(e.ts)}</span>
                    {e.detail.note && <p>{e.detail.note}</p>}
                  </li>
                ))}
              </ol>
            )}
            {!closed && (
              <div className="addnote">
                <button onClick={addNote} disabled={busy || note.trim().length < 3}>Save note without changing status</button>
              </div>
            )}
          </section>
        </aside>
      </div>
    </>
  );
}
