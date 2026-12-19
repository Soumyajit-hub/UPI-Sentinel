import React from "react";

export const inr = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
export const when = (iso) => {
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" });
};
export const STATUS = {
  NEW: "New", UNDER_REVIEW: "Under review", ESCALATED: "Escalated",
  CONFIRMED: "Confirmed suspicious", FALSE_POSITIVE: "False positive",
};

/* Password box with a show/hide eye button */
export function PasswordInput({ value, onChange, autoComplete, autoFocus, id, label }) {
  const [shown, setShown] = React.useState(false);
  return (
    <span className="pw">
      <input id={id} type={shown ? "text" : "password"} value={value} onChange={onChange} autoComplete={autoComplete} autoFocus={autoFocus} required aria-label={label} />
      <button type="button" className="eye" onClick={() => setShown(!shown)} aria-pressed={shown} aria-label={shown ? "Hide password" : "Show password"} title={shown ? "Hide" : "Show"}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12z" />
          <circle cx="12" cy="12" r="3" />
          {shown ? <line x1="3" y1="21" x2="21" y2="3" /> : null}
        </svg>
      </button>
    </span>
  );
}

export const Band = ({ band }) => <span className={`band band-${band.toLowerCase()}`}>{band === "HIGH" ? "High" : "Medium"}</span>;
export const Status = ({ status }) => <span className={`status status-${status.toLowerCase()}`}>{STATUS[status]}</span>;
export const Vpa = ({ v }) => <span className="vpa" title={v}>{v}</span>;
export const Empty = ({ children }) => <p className="empty">{children}</p>;
export const Err = ({ error }) => (error ? <p className="error" role="alert">{error}</p> : null);

/* The evidence ledger: each indicator, what was observed, and the points it added. */
export function Ledger({ reasons, rawTotal, score, band }) {
  const max = Math.max(35, ...reasons.map((r) => r.points));
  const rows = [...reasons].sort((a, b) => b.points - a.points);
  return (
    <table className="ledger">
      <thead><tr><th>Indicator</th><th>What was observed</th><th className="num">Points</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.code}>
            <td className="ind">{r.label}</td>
            <td className="evi">{r.evidence}</td>
            <td className="num pts"><span className="bar" style={{ width: `${(r.points / max) * 100}%` }} /><span className="v">+{r.points}</span></td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <td colSpan={2}>
            Total{rawTotal > 100 ? ` (indicators add up to ${rawTotal}; score is capped at 100)` : ""}
            {" "}<Band band={band} /> priority
          </td>
          <td className="num total">{score}</td>
        </tr>
      </tfoot>
    </table>
  );
}
