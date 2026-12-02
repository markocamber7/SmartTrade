import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Card, Disclaimer, TopBar } from "../components/ui";
import { api, getToken, setToken } from "../lib/api";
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
      <SourcesCard />
      <Card>
        <h3>Pristupni token</h3>
        <label htmlFor="tok">API token (iz .env → API_TOKEN)</label>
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
