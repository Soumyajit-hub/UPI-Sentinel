import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Empty, Err, when } from "../ui.jsx";

const summary = (e) => {
  const d = e.detail || {};
  if (e.action === "STATUS_CHANGED") return `${d.from} to ${d.to}${d.note ? `: ${d.note}` : ""}`;
  if (e.action === "NOTE_ADDED") return d.note;
  if (e.action === "DETECTION_RUN") return `Scored ${d.transactions} transactions, created ${d.alerts_created} alerts (threshold ${d.threshold}, seed ${d.seed})`;
  if (e.action === "PASSWORD_HINT_SHOWN") return "Demo password shown on the sign-in screen after a wrong attempt";
  return JSON.stringify(d);
};

export default function Audit() {
  const [d, setD] = useState(null);
  const [v, setV] = useState(null);
  const [error, setError] = useState("");
  const load = () => api("/audit?limit=200").then(setD).catch((e) => setError(e.message));
  const verify = () => api("/audit/verify").then(setV).catch((e) => setError(e.message));
  useEffect(() => { load(); verify(); }, []);

  return (
    <>
      <div className="page-head">
        <h2>Audit trail</h2>
        <p className="muted">Every decision records who, what, when, why and the rule version. Each entry includes the hash of the one before it, so changing or removing an old entry breaks the chain.</p>
      </div>
      <Err error={error} />
      {v && (
        <p className={v.valid ? "chain ok" : "chain bad"} role="status">
          {v.valid ? `Chain intact: ${v.entries} entries verified.` : `Chain broken at entry ${v.broken_at}. Entries from that point on cannot be trusted.`}
          {" "}<button className="link" onClick={verify}>Verify again</button>
        </p>
      )}
      {!d ? <Empty>Loading…</Empty> : (
        <div className="scroll">
          <table className="grid compact">
            <thead><tr><th className="num">#</th><th>Time (UTC)</th><th>Who</th><th>Action</th><th>Case</th><th>Detail</th><th>Rules</th><th>Hash</th></tr></thead>
            <tbody>{d.items.map((e) => (
              <tr key={e.id}>
                <td className="num">{e.id}</td><td className="nowrap">{when(e.ts)}</td><td>{e.actor}</td>
                <td>{e.action.replaceAll("_", " ").toLowerCase()}</td>
                <td>{e.alert_id ? <a href={`#/case/${e.alert_id}`}>{e.alert_id}</a> : ""}</td>
                <td className="why">{summary(e)}</td><td className="small">{e.rule_version}</td>
                <td><code title={e.hash}>{e.hash.slice(0, 10)}</code></td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
    </>
  );
}
