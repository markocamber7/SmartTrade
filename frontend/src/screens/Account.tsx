import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHead } from "../components/Shell";
import { Card, Disclaimer } from "../components/ui";
import { FollowedCard, NotifyChannels } from "../components/NotifyChannels";
import { PushSettings } from "../components/PushSettings";
import { api, isGuest, logout, post } from "../lib/api";
import JournalScreen from "./Journal";

const PLAN_HR: Record<string, string> = { free: "Besplatni", basic: "Osnovni", advanced: "Napredni", pro: "Pro" };

interface Me { id: number; name: string; email: string | null; plan?: string; is_admin: boolean }

/** Tko je prijavljen, odjava i (za vlasnika) e-mail + lozinka za prijavu bez tokena. */
export function ProfileCard() {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/api/me") });
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [cur, setCur] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: () => post<{ ok: boolean }>("/api/auth/credentials", {
      email: email || me.data?.email || "", password: pw, current_password: cur || null,
    }),
    onSuccess: () => { setMsg("Spremljeno. Sad se možeš prijaviti e-mailom i lozinkom."); setPw(""); setCur("");
      qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => setMsg(e instanceof Error ? e.message : "Greška"),
  });
  const u = me.data;
  if (isGuest()) {
    return (
      <Card>
        <div data-testid="profile">
          <h3>Moj račun</h3>
          <p className="muted">Nisi prijavljen; aplikacija prikazuje DEMO podatke.</p>
          <div className="row wrap" style={{ gap: 8 }}>
            <Link className="btn primary" to="/prijava">Prijava</Link>
            <Link className="btn" to="/prijava?novi=1">Besplatan račun</Link>
          </div>
        </div>
      </Card>
    );
  }
  return (
    <Card>
      <div data-testid="profile">
        <h3>Moj račun</h3>
        {u ? (
          <div className="kv">
            <span className="k">Ime</span><span>{u.name}{u.is_admin ? " · admin" : ""}</span>
            <span className="k">E-mail</span><span>{u.email ?? "nije postavljen"}</span>
            <span className="k">Paket</span><span>{PLAN_HR[u.plan ?? "free"] ?? u.plan}</span>
          </div>
        ) : <p className="muted">nema podataka</p>}
        <form className="row wrap" style={{ gap: 8, marginTop: 12 }}
          onSubmit={(e) => { e.preventDefault(); setMsg(null); save.mutate(); }}>
          <input type="email" aria-label="E-mail za prijavu" placeholder={u?.email ?? "e-mail za prijavu"} value={email}
            onChange={(e) => setEmail(e.target.value)} style={{ flex: "1 1 200px" }} />
          {u?.email ? (
            <input type="password" aria-label="Trenutna lozinka" placeholder="trenutna lozinka" value={cur}
              autoComplete="current-password" onChange={(e) => setCur(e.target.value)} style={{ flex: "1 1 160px" }} />
          ) : null}
          <input type="password" aria-label="Nova lozinka" placeholder="nova lozinka (min. 8)" value={pw} minLength={8} required
            autoComplete="new-password" onChange={(e) => setPw(e.target.value)} style={{ flex: "1 1 160px" }} />
          <button className="btn" type="submit" disabled={save.isPending}>{u?.email ? "Promijeni lozinku" : "Postavi e-mail i lozinku"}</button>
        </form>
        {msg ? <p className="muted small" role="status">{msg}</p> : null}
        <div style={{ marginTop: 12 }}>
          <button className="btn" type="button" onClick={() => void logout()}>Odjava</button>
        </div>
      </div>
    </Card>
  );
}

function RiskAccountCard() {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<{ account_size: number; account_currency: string }>("/api/me") });
  const [size, setSize] = useState<string>("");
  const [ccy, setCcy] = useState<string>("");
  const save = useMutation({
    mutationFn: () => api("/api/desk/account", { method: "PUT", body: JSON.stringify({ account_size: Number(size || me.data?.account_size), account_currency: ccy || me.data?.account_currency }) }),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <Card>
      <h3>Račun (za izračun rizika)</h3>
      <div className="sub">Veličina se koristi samo za izračun veličine pozicije i limita. Aplikacija se ne spaja na broker.</div>
      <div className="row" style={{ gap: 12, marginTop: 8 }}>
        <div className="grow">
          <label htmlFor="acc">Veličina računa</label>
          <input id="acc" type="number" min={1} placeholder={String(me.data?.account_size ?? "")} value={size} onChange={(e) => setSize(e.target.value)} />
        </div>
        <div style={{ width: 120 }}>
          <label htmlFor="ccy">Valuta</label>
          <select id="ccy" value={ccy || me.data?.account_currency || "EUR"} onChange={(e) => setCcy(e.target.value)}>
            <option>EUR</option>
            <option>USD</option>
          </select>
        </div>
      </div>
      <div style={{ marginTop: 10 }}>
        <button className="btn primary" onClick={() => save.mutate()} disabled={save.isPending}>Spremi</button>
        {save.isSuccess ? <span className="sub" style={{ marginLeft: 8 }}>Spremljeno.</span> : null}
      </div>
    </Card>
  );
}

const TABS = [
  { key: "profil", label: "Profil" },
  { key: "obavijesti", label: "Obavijesti" },
  { key: "elementi", label: "Elementi koje pratiš" },
  { key: "portfelj", label: "Portfelj i dnevnik" },
] as const;

/** RAČUN: tvoj profil i e-mail, kamo stižu obavijesti, elementi koje pratiš i tvoji trejdovi na jednom mjestu. */
export default function AccountScreen() {
  const [sp, setSp] = useSearchParams();
  const want = sp.get("t") === "trejdovi" ? "portfelj" : sp.get("t");
  const t = TABS.find((x) => x.key === want)?.key ?? "profil";
  return (
    <>
      <PageHead eyebrow="RAČUN" title="Moj račun"
        lead="Tvoj e-mail i lozinka, kamo stižu obavijesti, elementi koje pratiš, tvoji trejdovi, ulaganja i dnevnik." />
      <div className="seg" role="tablist" style={{ marginBottom: 12, flexWrap: "wrap", borderRadius: 18 }}>
        {TABS.map((x) => (
          <button key={x.key} role="tab" aria-selected={t === x.key} className={t === x.key ? "on" : ""}
            onClick={() => setSp(x.key === "profil" ? {} : { t: x.key })}>{x.label}</button>
        ))}
      </div>
      {t === "portfelj" && !isGuest() ? <JournalScreen embedded /> : null}
      <div className="legacy">
        {t === "profil" ? <><ProfileCard />{isGuest() ? null : <RiskAccountCard />}</> : null}
        {t === "obavijesti" ? <><NotifyChannels />{isGuest() ? null : <PushSettings />}</> : null}
        {t === "elementi" ? (isGuest() ? <NotifyChannels /> : <FollowedCard />) : null}
        {t === "portfelj" && isGuest() ? <ProfileCard /> : null}
        <Disclaimer />
      </div>
    </>
  );
}
