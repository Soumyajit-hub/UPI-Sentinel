import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Empty, Err } from "../ui.jsx";

export default function Rules() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/rules").then(setD).catch((e) => setError(e.message)); }, []);
  if (!d) return <><Err error={error} /><Empty>Loading rules…</Empty></>;
  return (
    <>
      <div className="page-head">
        <h2>Rules and how analysts judged them</h2>
        <p className="muted">Version <code>{d.rule_version}</code>. Alerts are created at a score of {d.threshold} or more. Weights are changed in code review, so every change is visible and a person approves it.</p>
      </div>
      <div className="scroll">
        <table className="grid">
          <thead><tr><th>Rule</th><th>Fires when</th><th className="num">Points</th><th className="num">Alerts</th><th className="num">Confirmed</th><th className="num">False positive</th><th className="num">Analyst-confirmed share</th></tr></thead>
          <tbody>
            {d.rules.map((r) => (
              <tr key={r.code}>
                <td><b>{r.label}</b><div className="muted small">{r.group}</div></td>
                <td className="why">{r.description}</td>
                <td className="num">{r.points}</td>
                <td className="num">{r.alerts}</td><td className="num">{r.confirmed}</td><td className="num">{r.false_positive}</td>
                <td className="num">{r.analyst_precision === null ? "No decisions yet" : `${Math.round(r.analyst_precision * 100)}%`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">A rule that is mostly marked false positive is a candidate for lower weight or a tighter condition. That judgement stays with a person.</p>
    </>
  );
}
