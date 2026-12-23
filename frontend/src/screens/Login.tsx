import { useEffect, useState, type FormEvent } from "react";
import { DISCLAIMER, setToken } from "../lib/api";
import { LogoMark } from "../components/LogoMark";

const BASE = import.meta.env.VITE_API_BASE ?? "";

type Mode = "login" | "register";

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const d = (data as { detail?: unknown } | null)?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? "Provjeri upisane podatke." : res.statusText || "Greška";
    throw new Error(msg);
  }
  return data as T;
}

/** Prijava i otvaranje računa (e-mail + lozinka). Stoji izvan glavnog okvira jer bez prijave ništa drugo ne radi. */
export default function Login() {
  const [mode, setMode] = useState<Mode>(() =>
    new URLSearchParams(window.location.search).get("novi") ? "register" : "login",
  );
  const [signup, setSignup] = useState(true);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showTok, setShowTok] = useState(false);
  const [tok, setTok] = useState("");

  useEffect(() => {
    fetch(`${BASE}/api/auth/config`)
      .then((r) => (r.ok ? r.json() : null))
      .then((c: { signup?: boolean } | null) => {
        if (c && c.signup === false) {
          setSignup(false);
          setMode("login");
        }
      })
      .catch(() => undefined);
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    if (mode === "register" && !agree) {
      setErr("Potvrdi da razumiješ da je sadržaj informativan.");
      return;
    }
    setBusy(true);
    try {
      const r =
        mode === "login"
          ? await postJson<{ token: string }>("/api/auth/login", { email, password })
          : await postJson<{ token: string }>("/api/auth/register", { name, email, password });
      setToken(r.token);
      window.location.assign("/");
    } catch (x) {
      setErr(x instanceof Error ? x.message : "Greška");
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card panel" data-testid="login">
        <div className="login-brand">
          <LogoMark size={52} title="SmartTrade" />
          <div>
            <div className="brand">
              Smart<b>Trade</b>
            </div>
            <div className="muted small">Analiza tržišta, signali i obavijesti</div>
          </div>
        </div>

        <div className="seg login-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "on" : ""}
            onClick={() => { setMode("login"); setErr(null); }}>
            Prijava
          </button>
          <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "on" : ""}
            disabled={!signup} onClick={() => { setMode("register"); setErr(null); }}>
            Novi račun
          </button>
        </div>
        {!signup ? <p className="muted small">Registracija je isključena. Račun ti može otvoriti administrator.</p> : null}

        <form className="login-form" onSubmit={submit}>
          {mode === "register" ? (
            <label>
              <span>Ime</span>
              <input autoComplete="name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
          ) : null}
          <label>
            <span>E-mail</span>
            <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            {mode === "register" ? <small className="muted">Na ovaj e-mail stižu signali i obavijesti. Isključiš ih u Račun → Moj račun.</small> : null}
          </label>
          <label>
            <span>Lozinka</span>
            <input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required
              minLength={mode === "register" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} />
            {mode === "register" ? <small className="muted">Barem 8 znakova, slova i brojke.</small> : null}
          </label>
          {mode === "register" ? (
            <label className="login-agree">
              <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>Razumijem da su analize i signali informativni, nisu financijski savjet i ne jamče zaradu.</span>
            </label>
          ) : null}
          {err ? <div className="login-err" role="alert">{err}</div> : null}
          <button className="btn primary" type="submit" disabled={busy}>
            {busy ? "…" : mode === "login" ? "Prijavi se" : "Otvori besplatan račun"}
          </button>
        </form>

        <div className="login-foot">
          <button type="button" className="linkish" onClick={() => setShowTok((v) => !v)}>
            Imam pristupni token (vlasnik aplikacije)
          </button>
          {showTok ? (
            <form className="row" style={{ gap: 8, marginTop: 8 }}
              onSubmit={(e) => { e.preventDefault(); if (tok.trim()) { setToken(tok.trim()); window.location.assign("/"); } }}>
              <input type="password" aria-label="Pristupni token" placeholder="API_TOKEN iz .env" value={tok}
                onChange={(e) => setTok(e.target.value)} style={{ flex: 1 }} />
              <button className="btn" type="submit">Uđi</button>
            </form>
          ) : null}
          <p className="muted small">{DISCLAIMER} Aplikacija ne izvršava naloge i nije spojena na brokera.</p>
        </div>
      </div>
    </div>
  );
}
