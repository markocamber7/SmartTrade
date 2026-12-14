import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getToken, setToken } from "../lib/api";

/** When the API rejects the stored token, ask for it right here instead of showing "nema podataka" everywhere. */
export function AuthBanner() {
  const [msg, setMsg] = useState<string | null>(null);
  const [tok, setTok] = useState("");
  useEffect(() => {
    const on = (e: Event) => setMsg((e as CustomEvent<string>).detail || "Neispravan token");
    window.addEventListener("st-auth", on);
    return () => window.removeEventListener("st-auth", on);
  }, []);
  if (!msg) return null;
  const blocked = /previše/i.test(msg);
  return (
    <div className="panel auth-banner" role="alert" data-testid="auth-banner">
      <b>{blocked ? "Pristup je privremeno blokiran." : getToken() ? "Prijava je istekla." : "Prijavi se."}</b>{" "}
      <span className="muted">
        {blocked
          ? "Pričekaj 15 min ili ponovno pokreni aplikaciju (docker compose up -d), pa se prijavi ponovno."
          : "Prijavi se e-mailom i lozinkom ili otvori besplatan račun. Vlasnik može upisati API_TOKEN iz datoteke .env."}
      </span>
      <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
        <Link className="btn primary" to="/prijava">Prijava</Link>
        <Link className="btn" to="/prijava?novi=1">Novi račun</Link>
      </div>
      <form className="row wrap" style={{ gap: 8, marginTop: 10 }}
        onSubmit={(e) => { e.preventDefault(); if (tok.trim()) { setToken(tok.trim()); location.reload(); } }}>
        <input type="password" aria-label="Pristupni token" placeholder="API_TOKEN iz .env" value={tok}
          onChange={(e) => setTok(e.target.value)} style={{ flex: "1 1 240px" }} />
        <button className="btn primary" type="submit">Spremi i učitaj</button>
      </form>
    </div>
  );
}
