import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Panel, Unverified } from "./Shell";

interface Mk { symbol: string; histdata: string; years: number[]; missing: number[]; ready: boolean; files: string[] }
interface Res { markets: string[]; n_rows?: number; n_pass?: number; per_market?: Record<string, { rows: number; basic_pass: number; pass: number }>; message?: string }
interface Cfd { markets: Mk[]; n_configs: number; result: Res | null; label: string }

/** Round 27: the app's own pre-registered intraday rules on gold, oil and US indices (signals only). */
export function IntradayCfd() {
  const { data: d, error } = useQuery({ queryKey: ["intraday-cfd"], queryFn: () => api<Cfd>("/api/strategies/intraday-cfd") });
  return (
    <Panel title="Intraday bot: zlato, nafta, US indeksi" sub="krug 27 · naša pravila, samo signali" right={<Unverified />} style={{ marginTop: 16 }}>
      {error ? <div className="nodata">nema podataka (status se nije učitao)</div> : !d ? <div className="nodata">Učitavanje…</div> : (
        <div data-testid="cfd">
          <div className="small muted" style={{ marginBottom: 10, lineHeight: 1.5 }}>
            Ideja kao kod Hermesa, ali otvoreno i provjerljivo: {d.n_configs} unaprijed zapisanih pravila (ORB i modeli mentora) testira se na
            pravim minutnim podacima 2022–2024, svako tržište posebno. Ako nešto prođe, ide u forward test i šalje push s ulazom, stopom,
            ciljem i veličinom, a prop-firm zaštita pazi na granice. Aplikacija nikad ne otvara pozicije.
          </div>
          <table className="t">
            <thead><tr><th>Tržište</th><th>Podaci</th><th className="n">Prolazi</th></tr></thead>
            <tbody>{d.markets.map((m) => {
              const r = d.result?.per_market?.[m.symbol];
              return (
                <tr key={m.symbol}>
                  <td>{m.symbol} <span className="dim small">({m.histdata})</span></td>
                  <td className="small">{m.ready ? <span className="tag green">spremno {m.years.join(", ")}</span> : <span className="tag amber">nedostaje {m.missing.join(", ")}</span>}</td>
                  <td className="n">{r ? `${r.pass} / ${r.rows}` : "—"}</td>
                </tr>
              );
            })}</tbody>
          </table>
          {d.markets.some((m) => !m.ready) ? (
            <div className="summary info" style={{ marginTop: 10, display: "block" }}>
              Za test trebaju besplatne HistData M1 datoteke (histdata.com → ASCII ili MetaTrader → 1 Minute Bar Quotes, godine 2022, 2023 i 2024), stavljene u <span className="mono">data/histdata</span>:{" "}
              <span className="mono small">{d.markets.flatMap((m) => m.files).slice(0, 4).join(", ")}{d.markets.flatMap((m) => m.files).length > 4 ? " …" : ""}</span>
            </div>
          ) : null}
          {d.result ? (
            <div className={`summary ${d.result.n_pass ? "good" : "bad"}`} style={{ marginTop: 10, display: "block" }}>
              {d.result.message ?? (d.result.n_pass ? `${d.result.n_pass} kombinacija prolazi train i validaciju — sljedeći korak je forward test (i dalje NEPOTVRĐENO).` : "Nijedno pravilo ne prolazi unaprijed zapisane kriterije. Kriteriji se ne mijenjaju naknadno.")}
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}
