import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Band, Empty, Err, Status, STATUS, Vpa, inr, when } from "../ui.jsx";

export default function Queue() {
  const [stats, setStats] = useState(null);
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("");
  const [band, setBand] = useState("");
  const [q, setQ] = useState("");
  const [error, setError] = useState("");

  useEffect(() => { api("/stats").then(setStats).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    const t = setTimeout(() => {
      const p = new URLSearchParams({ limit: "200" });
      if (status) p.set("status", status);
      if (band) p.set("band", band);
      if (q.trim()) p.set("q", q.trim());
      api(`/alerts?${p}`).then(setData).catch((e) => setError(e.message));
    }, 200);
    return () => clearTimeout(t);
  }, [status, band, q]);

  return (
    <>
      <div className="page-head">
        <h2>Alert queue</h2>
        {stats && <p className="muted">{stats.alerts} alerts from {stats.transactions.toLocaleString("en-IN")} transactions. {stats.open_high} high-priority cases are still open.</p>}
      </div>
      <Err error={error} />
      {stats && (
        <div className="filters" role="group" aria-label="Filter by status">
          <button className={!status ? "chip on" : "chip"} onClick={() => setStatus("")}>All <b>{stats.alerts}</b></button>
          {Object.entries(stats.by_status).map(([k, n]) => (
            <button key={k} className={status === k ? "chip on" : "chip"} onClick={() => setStatus(status === k ? "" : k)}>{STATUS[k]} <b>{n}</b></button>
          ))}
          <span className="spacer" />
          <select aria-label="Priority" value={band} onChange={(e) => setBand(e.target.value)}>
            <option value="">Any priority</option><option value="HIGH">High</option><option value="MEDIUM">Medium</option>
          </select>
          <input type="search" placeholder="Search account or transaction ID" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      )}
      {!data ? <Empty>Loading alerts…</Empty> : data.items.length === 0 ? <Empty>No alerts match these filters. Clear a filter to see more.</Empty> : (
        <div className="scroll">
          <table className="grid">
            <thead><tr><th className="num">Score</th><th>Priority</th><th>When</th><th>Payer</th><th>Payee</th><th className="num">Amount</th><th>Main indicators</th><th>Status</th></tr></thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.id} className="row" onClick={() => (window.location.hash = `#/case/${a.id}`)}>
                  <td className="num score">{a.score}</td>
                  <td><Band band={a.band} /></td>
                  <td className="nowrap">{when(a.ts)}</td>
                  <td><Vpa v={a.payer} /></td>
                  <td><Vpa v={a.payee} /></td>
                  <td className="num">{inr(a.amount)}{a.kind === "COLLECT" ? <span className="tag">collect</span> : null}</td>
                  <td className="why">{a.reasons.join(", ")}</td>
                  <td><Status status={a.status} />{a.assignee ? <div className="muted small">{a.assignee}</div> : null}</td>
                  <td className="go"><a href={`#/case/${a.id}`} aria-label={`Open case ${a.id}`}>Open</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
