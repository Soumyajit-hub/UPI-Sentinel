import React, { useEffect, useState } from "react";
import { api, session } from "./api.js";
import Login from "./pages/Login.jsx";
import Queue from "./pages/Queue.jsx";
import Case from "./pages/Case.jsx";
import Rules from "./pages/Rules.jsx";
import Evaluation from "./pages/Evaluation.jsx";
import Audit from "./pages/Audit.jsx";

const parse = () => {
  const [page, id] = window.location.hash.replace(/^#\/?/, "").split("/");
  return { page: page || "queue", id };
};

export default function App() {
  const [user, setUser] = useState(session.get());
  const [route, setRoute] = useState(parse());
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  if (!user) return <Login onDone={(u) => { session.set(u); setUser(u); window.location.hash = "#/queue"; }} />;

  const nav = [["queue", "Alert queue"], ["rules", "Rules"], ["evaluation", "Evaluation"], ["audit", "Audit trail"]];
  const active = route.page === "case" ? "queue" : route.page;
  const signOut = () => { session.clear(); setUser(null); };

  return (
    <>
      <header className="top">
        <a className="brand" href="#/queue">UPI Sentinel</a>
        <nav aria-label="Main">
          {nav.map(([k, label]) => (
            <a key={k} href={`#/${k}`} className={active === k ? "on" : ""} aria-current={active === k ? "page" : undefined}>{label}</a>
          ))}
        </nav>
        <div className="who">
          <span>Signed in as <strong>{user.role}</strong></span>
          <button className="link" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main>
        {route.page === "case" ? <Case id={route.id} user={user} />
          : route.page === "rules" ? <Rules />
          : route.page === "evaluation" ? <Evaluation user={user} />
          : route.page === "audit" ? <Audit />
          : <Queue />}
      </main>
    </>
  );
}
