import { useQuery } from "@tanstack/react-query";
import { Panel } from "./Shell";
import { api } from "../lib/api";

interface Pooled { n: number; mean_pct?: number; half1_pct?: number | null; half2_pct?: number | null; p?: number; win?: number; pf?: number | null }
interface Rule { text: string; pooled: Pooled; passes: boolean; suspicious: boolean }
interface Sig { id: string; rule: string; symbol: string; day: string; dir: number; entry: number; hold: number; net_pct: number | null }
export interface NewsBotRes {
  round: number; status: string; passed: string[]; updated_at: string | null; missing: string[]; tone_ok: string[]; note: string;
  backtest: { rules: Record<string, Rule>; alpha: number; tone_queries: string[] } | null;
  paper: Record<string, { n: number; mean_pct: number | null; open: number }>;
  recent: Sig[];
}

const pct = (v: number | null | undefined) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(2)} %`);

/** Round 40: slow news bot — release surprise (PROXY), release-day reaction, news tone. Paper signals only. */
export function NewsBot() {
  const { data } = useQuery({ queryKey: ["news-bot"], queryFn: () => api<NewsBotRes>("/api/news-bot"), refetchInterval: 600_000 });
  return (
    <div id="vijesti-bot">
      <Panel title="Bot za vijesti (krug 40)" sub="Iznenađenje u US objavama · smjer reakcije na dan objave · ton vijesti (GDELT). Ulaz na dnevnom zatvaranju, drži 1 ili 5 dana.">
        {!data ? <div className="nodata">učitavam…</div> : (
          <div data-testid="news-bot">
            {!data.backtest ? <div className="nodata">Backtest još nije spremljen (nema podataka).</div> : (
              <div style={{ overflowX: "auto" }}>
                <table className="table small" data-testid="news-bot-rules"><thead><tr><th>Pravilo</th><th>n</th><th>Ø neto</th><th>1. pola</th><th>2. pola</th><th>p</th><th>Ishod</th><th>Papirnato</th></tr></thead>
                  <tbody>{Object.entries(data.backtest.rules).map(([k, r]) => (
                    <tr key={k}><td><b>{k}</b> {r.text}</td><td>{r.pooled.n}</td><td>{pct(r.pooled.mean_pct)}</td><td>{pct(r.pooled.half1_pct)}</td><td>{pct(r.pooled.half2_pct)}</td>
                      <td>{r.pooled.p != null ? r.pooled.p.toPrecision(2) : "—"}</td>
                      <td><span className={`tag ${r.passes ? "green" : r.pooled.n ? "red" : "amber"}`}>{r.passes ? "prošlo" : r.pooled.n ? "nije prošlo" : "nema podataka"}</span></td>
                      <td>{data.paper[k]?.n ? `${data.paper[k].n} · ${pct(data.paper[k].mean_pct)}` : "—"}{data.paper[k]?.open ? ` (+${data.paper[k].open} otv.)` : ""}</td></tr>
                  ))}</tbody></table>
                <div className="dim small" style={{ marginTop: 4 }}>Prag p = {data.backtest.alpha.toPrecision(2)} (0,05 / 6 pravila). A je PROXY: besplatnog konsenzusa prognoza nema.</div>
              </div>
            )}
            <h4 style={{ margin: "12px 0 4px" }}>Zadnji signali</h4>
            {data.recent.length === 0 ? <div className="nodata" data-testid="news-bot-empty">{data.status === "čeka" ? "Radnik još nije pokrenuo bota (svaki dan u 00:29 UTC)." : "Još nema signala."}</div> : (
              <table className="table small"><thead><tr><th>Dan</th><th>Pravilo</th><th>Element</th><th>Smjer</th><th>Ulaz</th><th>Ishod</th></tr></thead>
                <tbody>{data.recent.map((s) => (
                  <tr key={s.id}><td>{s.day}</td><td>{s.rule}{data.passed.includes(s.rule) ? "" : <span className="tag red" style={{ marginLeft: 4 }}>nije prošlo test</span>}</td><td>{s.symbol}</td>
                    <td>{s.dir > 0 ? "LONG" : "SHORT"}</td><td>{s.entry}</td><td>{s.net_pct == null ? `otvoreno (${s.hold} d)` : pct(s.net_pct)}</td></tr>
                ))}</tbody></table>
            )}
            {data.missing.length > 0 && <div className="dim small" style={{ marginTop: 4 }}>Nema podataka danas: {data.missing.join(", ")}.</div>}
            <div className="dim small" style={{ marginTop: 6 }}>{data.note}</div>
          </div>
        )}
      </Panel>
    </div>
  );
}
