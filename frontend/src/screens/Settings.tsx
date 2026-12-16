import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Card, Disclaimer, TopBar } from "../components/ui";
import { Link } from "react-router-dom";
import { api, del, getToken, isGuest, logout, post, setToken } from "../lib/api";
import type { Overview } from "../lib/desk";
import { PushSettings } from "../components/PushSettings";
import { NotifyChannels } from "../components/NotifyChannels";
import { InstallCard } from "../components/InstallCard";

const PLAN_HR: Record<string, string> = { free: "Besplatni", basic: "Osnovni", advanced: "Napredni", pro: "Pro" };

interface Me { id: number; name: string; email: string | null; plan?: string; is_admin: boolean }

/** Tko je prijavljen, odjava i (za vlasnika) e-mail + lozinka za prijavu bez tokena. */
function ProfileCard() {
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

function AccountCard() {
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

function SourcesCard() {
  const ov = useQuery({ queryKey: ["desk", "overview"], queryFn: () => api<Overview>("/api/desk/overview") });
  return (
    <Card>
      <h3>Izvori podataka · status</h3>
      <table className="t">
        <tbody>
          {(ov.data?.sources ?? []).map((s) => (
            <tr key={s.key}>
              <td>{s.label}</td>
              <td><span className={`tag ${s.status === "radi" ? "green" : s.status === "greška" ? "red" : "amber"}`}>{s.status}</span></td>
              <td className="small muted" style={{ whiteSpace: "normal" }}>{s.detail}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

interface AdminUser { id: number; name: string; email?: string | null; plan?: string; is_admin: boolean; active: boolean; created_at: string | null; strategies: number; trades: number }

/** Admin only: add a few people by hand (no public registration). The token is shown once. */
const ACTION: Record<string, string> = {
  korisnik_dodan: "korisnik dodan", korisnik_promijenjen: "korisnik promijenjen", novi_token: "novi token", korisnik_obrisan: "korisnik obrisan",
  prijava_blokirana: "prijava blokirana (previše krivih tokena)", strategija_spremljena: "strategija spremljena", "signali_uključeni": "signali uključeni",
  signali_pauzirani: "signali pauzirani", strategija_obrisana: "strategija obrisana", backup: "ručni backup", izazov_dodan: "izazov dodan", izazov_obrisan: "izazov obrisan",
};
interface AuditItem { id: number; at: string; user: string | null; action: string; detail: Record<string, unknown> | null; ip: string | null }

function AuditCard() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<{ id: number; is_admin: boolean }>("/api/me") });
  const log = useQuery({ queryKey: ["audit"], queryFn: () => api<{ items: AuditItem[] }>("/api/admin/audit?limit=100"), enabled: !!me.data?.is_admin });
  if (!me.data?.is_admin) return null;
  const items = log.data?.items ?? [];
  return (
    <Card>
      <h3>Dnevnik radnji</h3>
      <div className="sub">Tko je što napravio i kada (dodavanje ljudi, tokeni, uključivanje signala, blokirane prijave). Vidi samo admin.</div>
      {items.length ? (
        <div style={{ overflowX: "auto", marginTop: 8 }}>
          <table className="t" data-testid="audit">
            <thead><tr><th>Vrijeme</th><th>Tko</th><th>Radnja</th><th>Detalji</th><th>IP</th></tr></thead>
            <tbody>{items.map((i) => (
              <tr key={i.id}>
                <td className="small mono">{new Date(i.at).toLocaleString("hr-HR")}</td>
                <td className="small">{i.user ?? "—"}</td>
                <td className={`small ${i.action === "prijava_blokirana" ? "down" : ""}`}>{ACTION[i.action] ?? i.action}</td>
                <td className="small muted" style={{ whiteSpace: "normal" }}>{i.detail ? Object.entries(i.detail).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ") : "—"}</td>
                <td className="small mono dim">{i.ip ?? "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <div className="nodata">{log.isLoading ? "Učitavam…" : "Nema zapisa."}</div>}
    </Card>
  );
}

function UsersCard() {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<{ id: number; is_admin: boolean }>("/api/me") });
  const users = useQuery({ queryKey: ["admin-users"], queryFn: () => api<{ users: AdminUser[] }>("/api/admin/users"), enabled: !!me.data?.is_admin });
  const [name, setName] = useState("");
  const [shown, setShown] = useState<{ name: string; token: string } | null>(null);
  const [err, setErr] = useState("");
  const done = (r: { user: AdminUser; token: string }) => { setShown({ name: r.user.name, token: r.token }); setName(""); setErr(""); qc.invalidateQueries({ queryKey: ["admin-users"] }); };
  const fail = (e: Error) => setErr(e.message);
  const add = useMutation({ mutationFn: () => post<{ user: AdminUser; token: string }>("/api/admin/users", { name }), onSuccess: done, onError: fail });
  const rotate = useMutation({ mutationFn: (id: number) => post<{ user: AdminUser; token: string }>(`/api/admin/users/${id}/token`), onSuccess: done, onError: fail });
  const toggle = useMutation({ mutationFn: (u: AdminUser) => api(`/api/admin/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ active: !u.active }) }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }), onError: fail });
  const remove = useMutation({ mutationFn: (id: number) => del(`/api/admin/users/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }), onError: fail });
  if (!me.data?.is_admin) return null;
  return (
    <Card>
      <h3>Korisnici</h3>
      <div className="sub">Samo ti dodaješ ljude (nema javne registracije). Svatko ima svoje tradeove, strategije i signale; ne vidi tuđe.</div>
      <div className="row wrap" style={{ gap: 8, marginTop: 8 }}>
        <input placeholder="Ime nove osobe" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} style={{ flex: "1 1 180px" }} />
        <button className="btn primary" disabled={!name.trim() || add.isPending} onClick={() => add.mutate()}>Dodaj korisnika</button>
      </div>
      {shown ? (
        <div className="summary info" style={{ marginTop: 10, wordBreak: "break-all" }}>
          Token za <b>{shown.name}</b> (prikazuje se samo sada, spremljen je samo kao hash):<br />
          <code className="mono">{shown.token}</code>{" "}
          <button className="btn" onClick={() => navigator.clipboard?.writeText(shown.token)}>Kopiraj</button>
          <div className="small muted" style={{ marginTop: 4 }}>Pošalji ga osobi privatno; ona ga upiše u Postavke → Pristupni token.</div>
        </div>
      ) : null}
      {err ? <div className="summary bad" style={{ marginTop: 8 }}>{err}</div> : null}
      <div style={{ overflowX: "auto", marginTop: 10 }}>
        <table className="t">
          <thead><tr><th>Ime</th><th>Uloga</th><th>Status</th><th className="num">Strategija</th><th className="num">Tradeova</th><th /></tr></thead>
          <tbody>
            {(users.data?.users ?? []).map((u) => (
              <tr key={u.id}>
                <td>{u.name}{u.id === me.data?.id ? " (ti)" : ""}{u.email ? <div className="muted small">{u.email}</div> : null}</td>
                <td>{u.is_admin ? "admin" : "korisnik"}</td>
                <td><span className={`tag ${u.active ? "green" : "red"}`}>{u.active ? "aktivan" : "isključen"}</span></td>
                <td className="num">{u.strategies}</td>
                <td className="num">{u.trades}</td>
                <td style={{ whiteSpace: "nowrap" }}>
                  {u.id !== me.data?.id ? (
                    <>
                      <button className="btn" onClick={() => toggle.mutate(u)}>{u.active ? "Isključi" : "Uključi"}</button>{" "}
                      <button className="btn" onClick={() => rotate.mutate(u.id)}>Novi token</button>{" "}
                      <button className="btn" onClick={() => { if (confirm(`Obrisati ${u.name} i sve podatke tog računa?`)) remove.mutate(u.id); }}>Obriši</button>
                    </>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export default function Settings() {
  const [tok, setTok] = useState(getToken());
  const src = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ data_mode: string; market: string[]; keys: Record<string, boolean> }>("/api/sources"),
  });
  return (
    <>
      <TopBar title="Postavke" />
      <ProfileCard />
      <AccountCard />
      <UsersCard />
      <AuditCard />
      <SourcesCard />
      <Card>
        <h3>Pristupni token</h3>
        <label htmlFor="tok">Token (admin: API_TOKEN iz .env; ostali: token koji ti je dao admin)</label>
        <input id="tok" type="password" value={tok} onChange={(e) => setTok(e.target.value)} />
        <div style={{ marginTop: 10 }}>
          <button
            className="btn primary"
            onClick={() => {
              setToken(tok);
              location.reload();
            }}
          >
            Spremi
          </button>
        </div>
      </Card>
      <InstallCard />
      <PushSettings />
      <NotifyChannels />
      <Card>
        <h3>Izvori podataka</h3>
        {src.data ? (
          <div className="kv">
            <span className="k">Način</span>
            <span>{src.data.data_mode}</span>
            <span className="k">Tržišni izvori</span>
            <span>{src.data.market.join(", ") || "—"}</span>
            {Object.entries(src.data.keys).map(([k, v]) => (
              <span key={k} style={{ display: "contents" }}>
                <span className="k">{k}</span>
                <span className={v ? "up" : "muted"}>{v ? "postavljeno" : "nema (demo)"}</span>
              </span>
            ))}
          </div>
        ) : (
          <div className="muted small">Nema podataka (provjeri token).</div>
        )}
      </Card>
      <Disclaimer />
    </>
  );
}
