import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Card, Disclaimer, TopBar } from "../components/ui";
import { api, del, getToken, post, setToken } from "../lib/api";
import type { Overview } from "../lib/desk";
import { PushSettings } from "../components/PushSettings";
import { InstallCard } from "../components/InstallCard";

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

interface AdminUser { id: number; name: string; is_admin: boolean; active: boolean; created_at: string | null; strategies: number; trades: number }

/** Admin only: add a few people by hand (no public registration). The token is shown once. */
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
                <td>{u.name}{u.id === me.data?.id ? " (ti)" : ""}</td>
                <td>{u.is_admin ? "admin" : "korisnik"}</td>
                <td><span className={`tag ${u.active ? "green" : "red"}`}>{u.active ? "aktivan" : "isključen"}</span></td>
                <td className="num">{u.strategies}</td>
                <td className="num">{u.trades}</td>
                <td style={{ whiteSpace: "nowrap" }}>
                  {u.id !== me.data?.id ? (
                    <>
                      <button className="btn" onClick={() => toggle.mutate(u)}>{u.active ? "Isključi" : "Uključi"}</button>{" "}
                      <button className="btn" onClick={() => rotate.mutate(u.id)}>Novi token</button>{" "}
                      <button className="btn" onClick={() => { if (confirm(`Obrisati ${u.name} i sve njegove podatke?`)) remove.mutate(u.id); }}>Obriši</button>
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
      <AccountCard />
      <UsersCard />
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
