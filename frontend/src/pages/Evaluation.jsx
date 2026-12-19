import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Empty, Err } from "../ui.jsx";

const pct = (v) => (v === null || v === undefined ? "n/a" : `${Math.round(v * 100)}%`);

export default function Evaluation({ user }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api("/evaluation").then(setD).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const reset = async () => {
    if (!window.confirm("Replace all transactions and alerts with a new synthetic dataset? Open cases will be lost. The audit trail is kept and will record this reset.")) return;
    setBusy(true); setError("");
    try { await api("/admin/reset", { method: "POST", body: { seed: Math.floor(Math.random() * 10000) } }); await load(); }
    catch (e) { setError(e.message); }
    setBusy(false);
  };

  if (!d) return <><Err error={error} /><Empty>Loading evaluation…</Empty></>;
  const c = d.current;
  return (
    <>
      <div className="page-head">
        <h2>Evaluation against planted fraud</h2>
        <p className="muted">{d.note}</p>
      </div>
      <Err error={error} />
      <dl className="facts wide">
        <div><dt>Precision</dt><dd>{pct(c.precision)}</dd><small>of alerts belong to planted fraud</small></div>
        <div><dt>Case recall</dt><dd>{pct(c.case_recall)}</dd><small>{c.cases_caught} of {c.cases_total} planted cases have at least one alert</small></div>
        <div><dt>Alert load</dt><dd>{c.alerts_per_day} a day</dd><small>{c.alerts} alerts at threshold {c.threshold}</small></div>
      </dl>

      <section>
        <h3>Trade-off by alert threshold</h3>
        <table className="grid compact">
          <thead><tr><th className="num">Threshold</th><th className="num">Alerts</th><th className="num">Alerts per day</th><th className="num">Precision</th><th className="num">Cases caught</th></tr></thead>
          <tbody>{d.thresholds.map((r) => (
            <tr key={r.threshold} className={r.threshold === c.threshold ? "current" : ""}>
              <td className="num">{r.threshold}</td><td className="num">{r.alerts}</td><td className="num">{r.alerts_per_day}</td><td className="num">{pct(r.precision)}</td><td className="num">{r.cases_caught} of {r.cases_total}</td>
            </tr>))}</tbody>
        </table>
        <p className="muted small">A higher threshold means fewer alerts to review but more missed cases. The highlighted row is the one in use.</p>
      </section>

      <section>
        <h3>Cases caught by pattern</h3>
        <table className="grid compact">
          <thead><tr><th>Pattern</th><th className="num">Planted</th><th className="num">Caught</th></tr></thead>
          <tbody>{d.scenarios.map((s) => <tr key={s.scenario}><td>{s.scenario}</td><td className="num">{s.cases}</td><td className="num">{s.caught}</td></tr>)}</tbody>
        </table>
      </section>

      {user.role === "supervisor" && (
        <section>
          <h3>Reset demo data</h3>
          <p className="muted small">Generates a new synthetic dataset and re-runs detection. Clears the alert queue; the audit trail is preserved.</p>
          <button onClick={reset} disabled={busy}>{busy ? "Resetting…" : "Generate new dataset"}</button>
        </section>
      )}
    </>
  );
}
