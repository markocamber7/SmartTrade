import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Panel } from "./Shell";
import { api, getToken, post } from "../lib/api";

interface St { n: number; mean_r: number | null; p: number | null; win: number | null; pf: number | null }
interface IdeaRow {
  id: number; round: number; proposer: string; text: string; why?: string | null; timeframe: string;
  verdict: string; train: St; valid?: St | null; test?: St | null; alpha?: number | null;
}
interface Winner { id: number; text: string; test: St | null; since: number; paper: St; pending: { symbol: string; dir: number }[]; status: string }
export interface HuntRes {
  status: string; message: string | null; rounds: number; ideas_total: number; alpha_next: number;
  reached: Record<string, number>; winners: Winner[]; recent: IdeaRow[]; proposer: string; llm_available: boolean;
  periods: { train: string; valid: string; test: string }; disclaimer: string;
}

const VCLS: Record<string, string> = { "prošao": "green", "pao na testu": "amber", "pao na validaciji": "red", "pao na treningu": "red", "pao na stabilnosti": "red", "nije bolje od sreće": "red" };
const r2 = (v: number | null | undefined) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(2)} R`);
const stage = (s?: St | null) => (s ? `${s.n} · ${r2(s.mean_r)}` : "—");

async function download(id: number, family: string) {
  const res = await fetch(`${import.meta.env.VITE_API_BASE ?? ""}/api/hunt/export/${id}?family=${family}`, { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) return;
  const url = URL.createObjectURL(new Blob([await res.text()], { type: "text/x-python" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `smarttrade_hunt_${id}.py` });
  a.click();
  URL.revokeObjectURL(url);
}

/** Round 38: idea → backtest on unseen data → keep only winners after fees → paper. Never orders. */
export function StrategyHunt({ family = "base" }: { family?: "base" | "ict" }) {
  const qc = useQueryClient();
  const [err, setErr] = useState<string | null>(null);
  const ict = family === "ict";
  const { data } = useQuery({ queryKey: ["hunt", family], queryFn: () => api<HuntRes>(`/api/hunt?family=${family}`), refetchInterval: 600_000 });
  const run = useMutation({
    mutationFn: () => post<{ round: number; passed: number[] }>(`/api/hunt/run?family=${family}`),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ["hunt", family] }); },
    onError: (e: Error) => setErr(e.message),
  });
  return (
    <Panel title={ict ? "Lov ICT / SMC / QT (krug 41)" : "Lov na strategije (krug 38)"}
      sub={ict ? "Satne svijeće: FVG, sweep, azijski sweep, BOS, killzone, QT kvartali, true open, discount, sat i dan. Pobjednik mora imati ≥ 200 trejdova na testu." : "Ideja → backtest na neviđenim podacima → samo pobjednici nakon troškova → papirnato. Bez naloga."}>
      {!data ? <div className="nodata">učitavam…</div> : (
        <div data-testid={ict ? "hunt-ict" : "hunt"}>
          <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "center" }}>
            <span className="tag">runde {data.rounds}</span>
            <span className="tag">ideja ukupno {data.ideas_total}</span>
            <span className="tag">do validacije {(data.reached.validacija ?? 0) + (data.reached.test ?? 0)}</span>
            <span className="tag">do testa {data.reached.test ?? 0}</span>
            <span className="tag">prag p sljedeće ideje {data.alpha_next.toPrecision(2)}</span>
            <span className="tag blue">predlagač: {data.proposer}</span>
            <button className="btn" disabled={run.isPending} onClick={() => run.mutate()} data-testid="hunt-run">
              {run.isPending ? "Runda u tijeku…" : "Pokreni rundu (6 ideja)"}
            </button>
          </div>
          {err && <div className="nodata" style={{ marginTop: 6 }} data-testid="hunt-err">{err}</div>}
          <div className="dim small" style={{ marginTop: 6 }}>
            Trening {data.periods.train} → validacija {data.periods.valid} → jedan pogled na test {data.periods.test}. Prag p se
            dijeli s brojem svih ideja ikad isprobanih (Bonferroni), pa svaka nova ideja diže letvicu. Prije testa
            još dva sita (krug 43): ideja mora ostati u plusu kad joj se parametri pomaknu ±20 % i mora biti bolja od
            istih signala nasumično razbacanih (200 puta).
            {!data.llm_available && " Claude kao predlagač je isključen (treba ANTHROPIC_API_KEY i HUNT_LLM=1 u .env, plaća se)."}
          </div>
          {data.status !== "ok" && <div className="nodata" style={{ marginTop: 10 }}>{data.message}</div>}
          <h4 style={{ margin: "12px 0 4px" }}>Pobjednici (papirnato od dana prolaza)</h4>
          {data.winners.length === 0 ? (
            <div className="nodata" data-testid={ict ? "hunt-ict-nowin" : "hunt-nowin"}>Još nijedna ideja nije prošla sva tri sita. To je normalan ishod.</div>
          ) : (
            <table className="table small" data-testid="hunt-winners"><thead><tr><th>#</th><th>Ideja</th><th>Test</th><th>Papirnato</th><th>Signal sada</th><th /></tr></thead>
              <tbody>{data.winners.map((w) => (
                <tr key={w.id}><td>{w.id}</td><td>{w.text} <span className="tag amber">{w.status}</span></td><td>{stage(w.test)}</td>
                  <td>{w.paper.n ? stage(w.paper) : "nema trgovina"}</td>
                  <td>{w.pending.length ? w.pending.map((p) => `${p.symbol} ${p.dir > 0 ? "LONG" : "SHORT"}`).join(", ") : "—"}</td>
                  <td><button className="btn ghost" onClick={() => download(w.id, family)}>freqtrade .py</button></td></tr>
              ))}</tbody></table>
          )}
          <h4 style={{ margin: "12px 0 4px" }}>Zadnje ideje</h4>
          {data.recent.length === 0 ? <div className="nodata">Još nema ideja.</div> : (
            <div style={{ overflowX: "auto" }}>
              <table className="table small" data-testid={ict ? "hunt-ict-ideas" : "hunt-ideas"}><thead><tr><th>#</th><th>Ideja</th><th>TF</th><th>Trening n · R</th><th>Validacija</th><th>Test</th><th>Ishod</th></tr></thead>
                <tbody>{data.recent.map((r) => (
                  <tr key={r.id}><td>{r.id}</td><td>{r.text}{r.why ? <div className="dim">{r.proposer}: {r.why}</div> : null}</td><td>{r.timeframe}</td>
                    <td>{stage(r.train)}</td><td>{stage(r.valid)}</td>
                    <td>{r.test ? `${stage(r.test)} · p ${r.test.p?.toPrecision(2) ?? "—"} / prag ${r.alpha?.toPrecision(2)}` : "—"}</td>
                    <td><span className={`tag ${VCLS[r.verdict] ?? "amber"}`}>{r.verdict}</span></td></tr>
                ))}</tbody></table>
            </div>
          )}
          <div className="dim small" style={{ marginTop: 6 }}>
            freqtrade izvoz je samo za dry-run (papirnato, bez ključeva burze). Pravo trgovanje nije uključeno. NEPOTVRĐENO. {data.disclaimer}
          </div>
        </div>
      )}
    </Panel>
  );
}
