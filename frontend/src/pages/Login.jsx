import React, { useState } from "react";
import { api } from "../api.js";
import { Err, PasswordInput } from "../ui.jsx";

export default function Login({ onDone }) {
  const [username, setU] = useState("analyst");
  const [password, setP] = useState("");
  const [error, setError] = useState("");
  const [failed, setFailed] = useState(false);      // the "Forgot password?" link appears after a wrong attempt
  const [hint, setHint] = useState("");
  const [busy, setBusy] = useState(false);

  const signIn = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setHint("");
    try { onDone(await api("/auth/login", { method: "POST", body: { username, password } })); }
    catch (err) { setError(err.message); setFailed(true); setBusy(false); }
  };

  const forgot = async () => {
    setError("");
    try { setHint((await api("/auth/hint", { method: "POST", body: { username } })).password); }
    catch (err) { setError(err.message); }
  };

  return (
    <div className="login">
      <div className="login-copy">
        <h1>UPI Sentinel</h1>
        <p>An investigation workbench for suspicious UPI activity. It flags transactions, shows exactly which indicators triggered each alert, and keeps a tamper-evident record of every analyst decision.</p>
        <p className="muted">Runs on synthetic data only. A score says how urgently to look, never that something is fraud.</p>
      </div>

      <form onSubmit={signIn} className="login-form">
        <h2>Sign in</h2>
        <label>Sign in as
          <select value={username} onChange={(e) => { setU(e.target.value); setHint(""); }}>
            <option value="analyst">Analyst</option>
            <option value="supervisor">Supervisor</option>
          </select>
        </label>
        <label htmlFor="pw">Password
          <PasswordInput id="pw" value={password} onChange={(e) => setP(e.target.value)} autoComplete="current-password" autoFocus label="Password" />
        </label>
        <Err error={error} />
        {hint && (
          <div className="notice" role="status">
            <div>The password is <code className="pwshown">{hint}</code></div>
            <button type="button" className="fill" onClick={() => { setP(hint); setError(""); }}>Fill it in</button>
          </div>
        )}
        <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {failed && !hint && (
          <p className="small"><button type="button" className="link plain" onClick={forgot}>Forgot password?</button></p>
        )}
        <p className="muted small">Analysts review and escalate cases. Supervisors also decide escalated cases and reset the demo data.</p>
      </form>
    </div>
  );
}
