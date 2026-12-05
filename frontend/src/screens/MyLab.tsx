import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Disclaimer, PageHead, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";
import { IntradayCfd } from "../components/IntradayCfd";

interface Stats { n: number; mean_r: number | null; p: number }
interface StratItem {
  id: number; name: string; status: string; symbols: string[]; backtest_status: string; oos: Stats | null; oos_pass: boolean | null;
  forward: { closed: number; mean_r: number | null; p: number; criteria_met: boolean };
}
interface StratDetail extends StratItem { backtest?: { status: string; controls?: { beats_chance: boolean; mirror: { p: number | null }; random_time: { p: number | null } } } }
interface Analysis { status: string; best?: { matched: number } | null; summary?: { n?: number }; strategy?: { name: string } | null; stability?: { same_config: number | null } }

type State = "gotovo" | "radi" | "čeka" | "palo" | "zaključano";
interface Station { key: string; no: string; name: string; state: State; value: string; sub: string; next: string; to: string; action: string }

const COLOR: Record<State, string> = { gotovo: "var(--green)", radi: "var(--amber)", "čeka": "var(--dim)", palo: "var(--red)", "zaključano": "var(--dim)" };
const r3 = (v: number | null | undefined) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(3)}`);

/** The user's own path from dry trades to (locked) execution, as stations. Every number is from the database. */
export default function MyLab() {
  const nav = useNavigate();
  const manual = useQuery({ queryKey: ["bt-manual"], queryFn: () => api<{ n: number; sum_r: number; win: number | null }>("/api/backtest/manual") });
  const an = useQuery({ queryKey: ["bt-analysis"], queryFn: () => api<Analysis>("/api/backtest/analysis") });
  const list = useQuery({ queryKey: ["my-strategies"], queryFn: () => api<{ items: StratItem[]; unlock: { n: number } }>("/api/strategies") });
  const items = list.data?.items ?? [];
  const cur = items.find((s) => s.status === "active") ?? items[items.length - 1];
  const det = useQuery({ queryKey: ["my-strategy", cur?.id], queryFn: () => api<StratDetail>(`/api/strategies/${cur!.id}`), enabled: !!cur });
  const [sel, setSel] = useState<string | null>(null);

  const n = manual.data?.n ?? 0;
  const a = an.data;
  const ctrl = det.data?.backtest?.controls;
  const fw = cur?.forward;
  const need = list.data?.unlock.n ?? 30;
  const stations: Station[] = [
    { key: "dry", no: "01", name: "Tradeovi na suho", state: n >= 10 ? "gotovo" : n > 0 ? "radi" : "čeka", value: `${n}/10`, sub: manual.data?.win != null ? `win ${Math.round(manual.data.win * 100)} % · Σ ${manual.data.sum_r} R` : "replay, budućnost skrivena",
      next: n >= 10 ? "Dovoljno tradeova za prvu strategiju (više = sigurniji izbor)." : `Odradi još ${10 - n} tradeova na povijesnom chartu.`, to: "/backtesting", action: "Otvori replay" },
    { key: "gen", no: "02", name: "Strategija iz tradeova", state: a?.status === "ok" && a.strategy ? "gotovo" : n >= 5 ? "radi" : "čeka",
      value: a?.status === "ok" && a.best ? `${a.best.matched}/${a.summary?.n ?? "?"}` : "—", sub: a?.status === "ok" && a.stability?.same_config != null ? `stabilnost ${Math.round(a.stability.same_config * 100)} %` : "pogođenih tradeova",
      next: a?.status === "ok" ? "Spremi generiranu strategiju u Moje strategije." : "Klikni Generiraj: kod traži pravila koja ponavljaju tvoje tradeove.", to: "/backtesting?tab=analyse", action: "Generiraj" },
    { key: "saved", no: "03", name: "Spremljena strategija", state: items.length ? "gotovo" : "čeka", value: String(items.length), sub: cur ? cur.name : "nijedna",
      next: items.length ? "Pokreni backtest 70/30 (radi sam nakon spremanja)." : "Spremi strategiju iz analize ili napravi ručno.", to: "/moje-strategije", action: "Moje strategije" },
    { key: "bt", no: "04", name: "Backtest 70/30", state: !cur ? "čeka" : cur.backtest_status === "running" ? "radi" : cur.oos_pass ? "gotovo" : cur.oos ? "palo" : "čeka",
      value: cur?.oos ? `Ø ${r3(cur.oos.mean_r)} R` : "—", sub: cur?.oos ? `OOS n ${cur.oos.n} · p ${cur.oos.p.toFixed(3)}` : "out-of-sample",
      next: cur?.oos_pass ? "Out-of-sample prolazi. Sljedeće: kontrole." : cur?.oos ? "Out-of-sample ne prolazi (n ≥ 30, Ø R > 0, p < 0,05). Promijeni postavke ili skupi više tradeova." : "Čeka backtest.", to: cur ? `/moje-strategije?id=${cur.id}` : "/moje-strategije", action: "Detalj backtesta" },
    { key: "ctrl", no: "05", name: "Kontrole slučaja", state: !ctrl ? "čeka" : ctrl.beats_chance ? "gotovo" : "palo", value: !ctrl ? "—" : ctrl.beats_chance ? "bolje" : "nije bolje",
      sub: ctrl ? `suprotni p ${ctrl.mirror.p?.toFixed(2) ?? "—"} · nasumično p ${ctrl.random_time.p?.toFixed(2) ?? "—"}` : "suprotni smjer, nasumično vrijeme",
      next: ctrl?.beats_chance ? "Bolje od slučaja. Uključi signale za forward test." : ctrl ? "Rezultat se može objasniti slučajem. Forward test može ići, ali očekuj malo." : "Računa se uz backtest.", to: cur ? `/moje-strategije?id=${cur.id}` : "/moje-strategije", action: "Kontrole" },
    { key: "fw", no: "06", name: "Forward test uživo", state: !cur || cur.status !== "active" ? (fw?.closed ? "radi" : "čeka") : fw?.criteria_met ? "gotovo" : "radi",
      value: `${fw?.closed ?? 0}/${need}`, sub: fw?.closed ? `Ø ${r3(fw.mean_r)} R · p ${fw.p.toFixed(3)}` : cur?.status === "active" ? "signali uključeni" : "signali isključeni",
      next: cur?.status === "active" ? `Čekaj ${Math.max(0, need - (fw?.closed ?? 0))} zatvorenih signala. Kriteriji se ne mijenjaju.` : "Uključi signale u Mojim strategijama.", to: cur ? `/moje-strategije?id=${cur.id}` : "/moje-strategije", action: "Forward test" },
    { key: "exec", no: "07", name: "Faza 4: nalozi", state: "zaključano", value: "zaključano", sub: "samo uz forward + tvoje odobrenje",
      next: "Aplikacija ne šalje naloge. Faza 4 traži da forward test prođe i tvoje izričito odobrenje.", to: "/tocnost", action: "Točnost" },
  ];
  const firstOpen = stations.find((s) => s.state !== "gotovo") ?? stations[stations.length - 1];
  const st = stations.find((s) => s.key === sel) ?? firstOpen;
  return (
    <>
      <PageHead eyebrow="STRATEGIJE · MOJ LABORATORIJ · OD IDEJE DO SIGNALA" title="Moj laboratorij"
        lead="Tvoj put od tradeova na suho do signala uživo. Svaka stanica pokazuje stvarno stanje iz baze; klikni je da vidiš što dalje i otvoriš alat." />
      <div className="summary info" style={{ marginBottom: 16, display: "block" }} data-testid="next-step">
        <b>Sljedeći korak:</b> {firstOpen.next} <button className="btn primary" style={{ marginLeft: 8 }} onClick={() => nav(firstOpen.to)}>{firstOpen.action} →</button>
      </div>
      <Panel title="Tok" sub={cur ? `strategija: ${cur.name}` : "još nema strategije"} right={<Unverified />}>
        <div className="grid m1" style={{ gridTemplateColumns: "minmax(0, 1fr) 300px", alignItems: "stretch" }}>
          <div className="m2" style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gap: 8 }} data-testid="stations">
            {stations.map((s) => {
              const on = s.key === st.key;
              return (
                <button key={s.key} onClick={() => setSel(s.key)} className="station" aria-pressed={on}
                  style={{ textAlign: "left", background: on ? "rgba(233,169,74,.06)" : "var(--panel-2)", border: `1px solid ${on ? "var(--amber)" : "var(--border)"}`, borderRadius: 4, padding: 12, minHeight: 170, display: "flex", flexDirection: "column", cursor: "pointer", boxShadow: on ? "0 0 18px rgba(233,169,74,.12)" : "none", minWidth: 0 }}>
                  <span className="mono" style={{ fontSize: 9, color: "var(--dim)" }}>
                    {s.no} <span style={{ color: COLOR[s.state] }} className={s.state === "radi" ? "blink" : ""}>●</span> {s.state}
                  </span>
                  <span style={{ fontSize: 13, fontWeight: 600, marginTop: 4 }}>{s.name}</span>
                  <span className="mono" style={{ fontSize: s.value.length > 8 ? 13 : 17, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", marginTop: "auto", color: COLOR[s.state] === "var(--dim)" ? "var(--text)" : COLOR[s.state] }}>{s.value}</span>
                  <span className="dim" style={{ fontSize: 11, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis" }}>{s.sub}</span>
                </button>
              );
            })}
          </div>
          <div style={{ borderLeft: "1px solid var(--border)", paddingLeft: 16, minWidth: 0 }}>
            <div className="mono" style={{ fontSize: 10, letterSpacing: ".12em", color: "var(--amber)" }}>STANICA {st.no}</div>
            <div style={{ fontSize: 20, fontWeight: 500, margin: "4px 0 8px" }}>{st.name}</div>
            <div className="muted">{st.next}</div>
            <button className="btn primary" style={{ marginTop: 12 }} onClick={() => nav(st.to)}>{st.action} →</button>
          </div>
        </div>
      </Panel>
      {items.length > 1 ? (
        <Panel title="Sve moje strategije" sub="gdje je koja na putu" style={{ marginTop: 16 }} className="qf-scroll">
          <table className="t">
            <thead><tr><th>Strategija</th><th>Tržišta</th><th className="n">OOS Ø R</th><th>Backtest</th><th className="n">Forward</th><th /></tr></thead>
            <tbody>{items.map((s) => (
              <tr key={s.id}>
                <td>{s.name}</td><td className="small">{s.symbols.join(", ")}</td><td className="n">{r3(s.oos?.mean_r)}</td>
                <td>{s.backtest_status === "running" ? "računa…" : s.oos_pass ? <span className="tag green">prolazi</span> : s.oos ? <span className="tag red">ne prolazi</span> : "—"}</td>
                <td className="n">{s.forward.closed}/{need}</td>
                <td><button className="btn" style={{ minHeight: 24, fontSize: 11 }} onClick={() => nav(`/moje-strategije?id=${s.id}`)}>Otvori</button></td>
              </tr>
            ))}</tbody>
          </table>
        </Panel>
      ) : null}
      <IntradayCfd />
      <Disclaimer />
    </>
  );
}
