import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, Disclaimer, TopBar } from "../components/ui";
import { api, getToken, setToken } from "../lib/api";
import { PushSettings } from "../components/PushSettings";
import { InstallCard } from "../components/InstallCard";

export default function Settings() {
  const [tok, setTok] = useState(getToken());
  const src = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ data_mode: string; market: string[]; keys: Record<string, boolean> }>("/api/sources"),
  });
  return (
    <>
      <TopBar title="Postavke" />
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
