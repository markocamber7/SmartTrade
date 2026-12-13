import { useQuery } from "@tanstack/react-query";
import { HowToRead, Term } from "../components/Term";
import { useState } from "react";
import { StrategyCatalog } from "../components/StrategyCatalog";
import { SignalReport } from "../components/SignalReport";
import { PropGuard } from "../components/PropGuard";
import { SignalFeed } from "../components/SignalFeed";
import { useNavigate, useSearchParams } from "react-router-dom";
import { DemoTag, Panel, Unverified } from "../components/Shell";
import { api } from "../lib/api";
import { SymbolSearch } from "../components/SymbolSearch";
import { PulsSection, REC_LABEL, REC_TAG, type Assess } from "./NewsDesk";
import { hhmm, useStatus, type SignalDesk } from "../lib/desk";
import { fmtPct, fmtPrice } from "../lib/format";

const CX = 606;
const CY = 131;
const PW = 206;
const PH = 38;
const YS = [6, 48, 90, 132, 174, 216];

function Hub({ d, onPick, picked }: { d: SignalDesk; onPick: (k: string) => void; picked: string | null }) {
  const L = d.modules.slice(0, 6);
  const R = d.modules.slice(6, 12);
  const decCol = d.decision === "LONG" ? "#6EE7A0" : d.decision === "SHORT" ? "#FB7185" : "#8A93A1";
  const agent = (m: SignalDesk["modules"][number], i: number, side: "L" | "R") => {
    const x = side === "L" ? (i % 2 ? 96 : 24) : 1212 - PW - (i % 2 ? 96 : 24);
    const y = YS[i];
    const hot = m.state === "aktivno" || picked === m.key;
    const warn = m.state === "upozorenje";
    const off = m.state === "nema";
    const col = hot ? "#E9A94A" : warn ? "#E9C46A" : "#2A3340";
    const ex = side === "L" ? x + PW : x;
    const ey = y + PH / 2;
    const ang = Math.atan2(ey - CY, ex - CX);
    const tx = CX + Math.cos(ang) * 54;
    const ty = CY + Math.sin(ang) * 54;
    const mx = (ex + tx) / 2;
    const path = `M${ex} ${ey} C ${mx} ${ey}, ${mx} ${ty}, ${tx} ${ty}`;
    return (
      <g key={m.key} style={{ cursor: "pointer" }} onClick={() => onPick(m.key)} role="button" aria-label={`${m.label}: ${m.value}`}>
        <path d={path} fill="none" stroke={hot ? "#E9A94A" : "#243040"} strokeWidth={hot ? 1.6 : 1} strokeDasharray={off ? "2 4" : undefined} />
        {!off ? [0, 1].map((k) => (
          <circle key={k} r={2.2} fill={hot ? "#E9A94A" : warn ? "#E9C46A" : "#9FE8BF"} className="hub-p"
            style={{ offsetPath: `path('${path}')`, animationDelay: `${-(i * 0.7 + k * 1.8)}s`, animationDuration: `${3 + i * 0.15}s` } as React.CSSProperties} />
        )) : null}
        <rect x={x} y={y} width={PW} height={PH} rx={4} fill={hot ? "#1A150B" : "#10141A"} stroke={col} />
        <rect x={side === "L" ? x : x + PW - 2} y={y} width={2} height={PH} fill={hot ? "#E9A94A" : warn ? "#E9C46A" : off ? "#2A3340" : "#4F8FD6"} />
        <text x={x + 14} y={y + 16} fontSize={10} letterSpacing={1.2} fill={hot ? "#E9A94A" : off ? "#566070" : "#B4BCC8"}>{m.label}</text>
        <text x={x + 14} y={y + 30} fontSize={10} fill="#8A93A1">{m.value.length > 30 ? `${m.value.slice(0, 29)}…` : m.value}</text>
      </g>
    );
  };
  return (
    <svg viewBox="0 0 1212 262" width="100%" role="img" aria-label={`Dvanaest modula šalje podatke u središnji čvor: odluka ${d.decision} za ${d.symbol}`} style={{ display: "block", fontFamily: "JetBrains Mono, monospace" }}>
      <style>{`
        @keyframes hubflow{0%{offset-distance:0%;opacity:0}12%{opacity:1}88%{opacity:1}100%{offset-distance:100%;opacity:0}}
        @keyframes core{0%,100%{opacity:.7}50%{opacity:1}}
        .hub-p{offset-rotate:0deg;animation:hubflow 3.2s linear infinite}
        .hub-core{animation:core 1.6s ease-in-out infinite}
        @media (prefers-reduced-motion:reduce){.hub-p,.hub-core{animation:none}.hub-p{opacity:0}}
      `}</style>
      <defs>
        <radialGradient id="cg"><stop offset="0" stopColor="#E9A94A" stopOpacity=".35" /><stop offset="1" stopColor="#E9A94A" stopOpacity="0" /></radialGradient>
      </defs>
      <circle cx={CX} cy={CY} r={110} fill="url(#cg)" />
      {[60, 84, 108].map((r, i) => <circle key={r} cx={CX} cy={CY} r={r} fill="none" stroke="#1E2630" strokeDasharray={i === 1 ? "2 5" : undefined} />)}
      {L.map((m, i) => agent(m, i, "L"))}
      {R.map((m, i) => agent(m, i, "R"))}
      <circle className="hub-core" cx={CX} cy={CY} r={48} fill="#0B0E12" stroke="#E9A94A" strokeWidth={1.5} />
      <circle cx={CX} cy={CY} r={40} fill="none" stroke="#E9A94A" strokeOpacity={0.35} strokeDasharray="1 4" />
      <text x={CX} y={CY - 8} textAnchor="middle" fontSize={9} letterSpacing={1.4} fill="#8A93A1">ODLUKA</text>
      <text x={CX} y={CY + 8} textAnchor="middle" fontSize={13} fontWeight={500} fill={decCol}>{d.decision}</text>
      <text x={CX} y={CY + 22} textAnchor="middle" fontSize={9} fill="#E9ECEF">{d.symbol}</text>
      <text x={CX} y={CY + 76} textAnchor="middle" fontSize={10} fill="#8A93A1">
        {d.decision === "NEMA" ? "SmartTrade · nema signala, čeka setup" : "SmartTrade · signal poslan na push · NEPOTVRĐENO"}
      </text>
    </svg>
  );
}

function Ladder({ d }: { d: SignalDesk }) {
  const rows = d.ladder;
  if (!rows.length) return <div className="nodata">nema podataka</div>;
  const price = rows.find((r) => r.current)?.price ?? rows[0].price;
  const maxDist = Math.max(...rows.map((r) => Math.abs(r.price - price)), 1e-9);
  return (
    <svg viewBox="0 0 400 230" width="100%" role="img" aria-label="Ljestvica razina likvidnosti" style={{ display: "block", fontFamily: "JetBrains Mono, monospace" }}>
      {rows.map((r, i) => {
        const y = 14 + i * (200 / Math.max(1, rows.length - 1 || 1));
        const len = r.current ? 210 : 60 + 150 * (1 - Math.abs(r.price - price) / maxDist);
        const fill = r.current ? "#E9ECEF" : r.label.startsWith("FVG") ? "#22553C" : "#4A3A1E";
        return (
          <g key={r.label}>
            <text x={0} y={y + 4} fontSize={10} fill={r.current ? "#E9ECEF" : "#8A93A1"}>{r.label}</text>
            <text x={62} y={y + 4} fontSize={10} fill="#E9ECEF">{fmtPrice(r.price)}</text>
            <rect x={140} y={y - 7} width={len} height={14} fill={fill} opacity={r.current ? 0.9 : 0.85} />
          </g>
        );
      })}
      <text x={200} y={228} fontSize={8} fill="#566070" textAnchor="middle">duljina = blizina razine trenutačnoj cijeni</text>
    </svg>
  );
}

function Radar({ d }: { d: SignalDesk }) {
  const ax = d.radar;
  const n = ax.length;
  const cx = 200, cy = 112, R = 86;
  const pt = (i: number, r: number) => [cx + Math.sin((i / n) * 2 * Math.PI) * r, cy - Math.cos((i / n) * 2 * Math.PI) * r];
  const val = (v: number | null) => (v === null ? 0.12 : v > 0 ? 1 : v === 0 ? 0.55 : 0.28);
  const poly = ax.map((a, i) => pt(i, R * val(a.v)).join(",")).join(" ");
  return (
    <svg viewBox="0 0 400 230" width="100%" role="img" aria-label="Radar konfluencije" style={{ display: "block", fontFamily: "JetBrains Mono, monospace" }}>
      {[0.33, 0.66, 1].map((k) => <polygon key={k} points={ax.map((_, i) => pt(i, R * k).join(",")).join(" ")} fill="none" stroke="#1E2630" />)}
      {ax.map((_, i) => { const [x, y] = pt(i, R); return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="#1E2630" />; })}
      <polygon points={poly} fill="rgba(233,169,74,.18)" stroke="#E9A94A" strokeWidth={1.4} />
      {ax.map((a, i) => {
        const [x, y] = pt(i, R + 14);
        return <text key={a.axis} x={x} y={y + 3} fontSize={9} textAnchor="middle" fill={a.v === null ? "#566070" : a.v < 0 ? "#FB7185" : "#8A93A1"}>{a.axis}</text>;
      })}
    </svg>
  );
}

const TAG: Record<string, string> = { "SIGNAL LONG": "green", "SIGNAL SHORT": "red", "ČEKA ZONU": "", PAZI: "amber", "NEMA SETUPA": "", "PRAĆENJE": "blue" };
const LOGC: Record<string, string> = { SIGNAL: "var(--green)", VIJEST: "var(--blue)", KALENDAR: "var(--blue)", PUSH: "var(--green)", GREŠKA: "var(--red)", TEST: "var(--amber)", UTIŠANO: "var(--muted)" };

interface SharedSignal { id: number; symbol: string; direction: string; phase: string; entry: number | null; stop: number | null; target: number | null; rr: number | null; result_r: number | null; is_demo: boolean; created_at: string }
const PHASE: Record<string, string> = { order_ready: "signal", filled: "u tradeu", closed: "zatvoreno", cancelled: "poništeno", expired: "isteklo" };

/** Technical side (top-down W/D/H4/H1 → M15/M5) for one element. */
function TechSection({ symbol }: { symbol: string }) {
  const nav = useNavigate();
  const { data: d, isLoading, error } = useQuery({ queryKey: ["desk", "signals", symbol], queryFn: () => api<SignalDesk>(`/api/desk/signals?symbol=${symbol}`), refetchInterval: 60_000 });
  const [picked, setPicked] = useState<string | null>(null);
  const mod = d?.modules.find((m) => m.key === picked);
  if (error) return <div className="nodata">nema podataka za {symbol}: {(error as Error).message}</div>;
  return (
    <>
      <Panel title="12 modula → jedan signal" sub="odluka u stvarnom vremenu" right={<span style={{ color: "var(--green)" }}>● {d ? `${d.modules.filter((m) => m.state !== "nema").length}/12` : "…"} RADI</span>} bodyClass="">
        <div style={{ padding: "4px 12px 8px" }}>
          {d ? <Hub d={d} onPick={(k) => setPicked(picked === k ? null : k)} picked={picked} /> : <div className="nodata" style={{ height: 262 }}>{isLoading ? "Učitavanje…" : "nema podataka"}</div>}
        </div>
        {mod ? (
          <div className="row between" style={{ padding: "0 16px 12px", gap: 16 }}>
            <span><span className="mono warn">{mod.label}</span> · <span className="muted">{mod.value}</span> · <span className="tag">{mod.state}</span></span>
            <button className="btn" onClick={() => nav(`/trzista/${symbol}`)}>Detalj instrumenta</button>
          </div>
        ) : null}
      </Panel>

      <div className="grid g3" style={{ marginTop: 16 }}>
        <Panel title="Likvidnost · ljestvica" right={symbol}>{d ? <Ladder d={d} /> : null}</Panel>
        <Panel title="Konfluencija · radar" right={d ? `${d.radar.filter((r) => (r.v ?? 0) > 0).length}/${d.radar.length} ZA` : ""}>
          {d ? <Radar d={d} /> : null}
          <div className="dim small">Crveno = ide protiv smjera; sivo = nema podataka.</div>
        </Panel>
        <Panel title="tail -f signali.log" right={`${d?.log.length ?? 0} redaka`}>
          <div className="mono" style={{ fontSize: 11, maxHeight: 250, overflowY: "auto" }}>
            {(d?.log ?? []).map((e, i) => (
              <div key={i} style={{ padding: "4px 0", borderBottom: "1px solid var(--border)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                <span className="dim">{hhmm(e.time)}</span> <b style={{ color: LOGC[e.kind] ?? "var(--muted)" }}>{e.kind}</b> <span className="muted">{e.text}</span>
              </div>
            ))}
            {d && !d.log.length ? <div className="nodata">nema događaja</div> : null}
          </div>
        </Panel>
      </div>
    </>
  );
}

function SharedSignals({ symbol }: { symbol: string }) {
  const { data } = useQuery({ queryKey: ["trading-signals"], queryFn: () => api<{ items: SharedSignal[] }>("/api/trading/signals?limit=50"), refetchInterval: 60_000 });
  const rows = (data?.items ?? []).filter((x) => x.symbol === symbol).slice(0, 10);
  return (
    <Panel title="Zadnji signali" sub={`${symbol} · zajednička strategija (NIJE PROŠLA TEST, push isključen) i tvoje strategije`} style={{ marginTop: 16 }} className="qf-scroll">
      {rows.length ? (
        <table className="t">
          <thead><tr><th>Vrijeme</th><th>Smjer</th><th className="n">Ulaz</th><th className="n">Stop</th><th className="n">Cilj</th><th>Faza</th><th className="n">R</th></tr></thead>
          <tbody>{rows.map((x) => (
            <tr key={x.id}>
              <td className="mono small">{new Date(x.created_at).toLocaleString("hr-HR")} {x.is_demo ? <DemoTag show /> : null}</td>
              <td className={x.direction === "long" ? "up" : "down"}>{x.direction === "long" ? "KUPNJA" : "PRODAJA"}</td>
              <td className="n">{fmtPrice(x.entry)}</td><td className="n">{fmtPrice(x.stop)}</td><td className="n">{fmtPrice(x.target)}</td>
              <td>{PHASE[x.phase] ?? x.phase}</td><td className={`n ${(x.result_r ?? 0) >= 0 ? "up" : "down"}`}>{x.result_r == null ? "—" : x.result_r.toFixed(2)}</td>
            </tr>
          ))}</tbody>
        </table>
      ) : <div className="nodata">Za {symbol} još nema signala.</div>}
    </Panel>
  );
}

export default function Signals() {
  const [sp, setSp] = useSearchParams();
  const symbol = (sp.get("s") ?? "EURUSD").toUpperCase();
  const v = sp.get("v");
  const view = v === "puls" || v === "tech" || v === "izvori" || v === "izvjesce" || v === "prop" ? v : "feed";
  const nav = useNavigate();
  const { data: st } = useStatus();
  const { data: tech } = useQuery({ queryKey: ["desk", "signals", symbol], queryFn: () => api<SignalDesk>(`/api/desk/signals?symbol=${symbol}`), refetchInterval: 60_000, enabled: view === "tech" || view === "puls" });
  const { data: puls } = useQuery({ queryKey: ["news-desk", symbol], queryFn: () => api<{ selected: Assess }>(`/api/news-desk?symbol=${symbol}`), refetchInterval: 120_000, enabled: view === "tech" || view === "puls" });
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n); };
  const card = tech?.cards.find((c) => c.symbol === symbol);
  const pos = tech?.analysis.risk.position;
  const ccy = st?.account_currency === "EUR" ? "€" : "$";
  const rec = puls?.selected.rec;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="eyebrow">STRATEGIJE · SIGNALI</div>
          <h1>Signali</h1>
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="eyebrow">PAPIRNATI RAČUN</div>
          <div className="mono" style={{ fontSize: 20 }}>{st ? st.account.toLocaleString("hr-HR", { minimumFractionDigits: 2 }) : "—"} <span className="dim" style={{ fontSize: 12 }}>{ccy}</span></div>
          <div className="dim small mono">samo za izračun rizika · bez izvršavanja</div>
        </div>
      </div>
      <HowToRead id="signali">
        <ul>
          <li><b>Signali</b>: svaka prilika koju je javila neka strategija. Klikni signal: vidiš <Term k="bias">bias</Term> (smjer na većem timeframeu), <Term k="narativ">narativ</Term> (zašto) i <Term k="entry">entry</Term> (gdje ulaz, <Term k="sl">stop loss</Term> i <Term k="tp">cilj</Term>).</li>
          <li>Ispod signala označiš <b>jesi li uzeo trejd</b>. Ako jesi, zapisuje se u Portfelj i dnevnik.</li>
          <li><b>Izvješće</b> pokazuje dnevni, tjedni, mjesečni i godišnji <Term k="winrate">winrate</Term>, <Term k="rr">R:R</Term> i rezultat u <Term k="r">R</Term>.</li>
          <li><b>Odaberi strategije</b>: biraš od kojih strategija dobivaš obavijesti, a <b>Prop pravila</b> te čuvaju ako trguješ na <Term k="prop">funded računu</Term>.</li>
        </ul>
      </HowToRead>
      <div className="tabs" role="tablist" style={{ marginBottom: 16 }}>
        {([["feed", "Signali"], ["izvjesce", "Izvješće"], ["izvori", "Odaberi strategije"], ["prop", "Prop pravila"], ["tech", "Tehnika po elementu"], ["puls", "Vijesti i fundamenti (Puls)"]] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={view === k} className={`tab ${view === k ? "active" : ""}`} onClick={() => set("v", k)}>{l}</button>
        ))}
      </div>
      {view === "feed" ? <SignalFeed /> : null}
      {view === "izvori" ? <StrategyCatalog /> : null}
      {view === "izvjesce" ? <SignalReport /> : null}
      {view === "prop" ? <div style={{ marginTop: -16, marginBottom: 16 }}><PropGuard /></div> : null}
      {view === "tech" || view === "puls" ? (
        <>
          <section className="panel" style={{ padding: 12 }}>
            <SymbolSearch value={symbol} onPick={(s) => set("s", s)} />
            <div className="kpis" style={{ marginTop: 12, border: "1px solid var(--border)", borderRadius: 14 }} data-testid="signal-summary">
              <div className="kpi"><div className="l">{symbol}</div><div className="v">{fmtPrice(card?.price ?? puls?.selected.price ?? null)}</div><div className={`s ${(puls?.selected.change_1d ?? 0) >= 0 ? "up" : "down"}`}>{fmtPct(puls?.selected.change_1d ?? null)} danas</div></div>
              <div className="kpi"><div className="l">Tehnika</div><div className="v small">{tech ? <span className={`tag ${TAG[tech.tag ?? ""] ?? ""}`}>{tech.tag ?? "—"}</span> : "…"}</div><div className="s" style={{ whiteSpace: "normal" }}>{tech?.decision ?? ""}</div></div>
              <div className="kpi"><div className="l">Vijesti i fundamenti</div><div className="v small">{rec ? <span className={`tag ${REC_TAG[rec] ?? ""}`}>{REC_LABEL[rec] ?? rec}</span> : "…"}</div><div className="s">ocjena {puls?.selected.total == null ? "—" : puls.selected.total.toFixed(1)} · pouzdanost {puls?.selected.confidence ?? "—"}</div></div>
              <div className="kpi"><div className="l">Rizik pozicije</div><div className="v">{pos?.size != null ? pos.size : "—"}</div><div className="s">{pos?.size != null ? `${pos.size_unit} · ` : ""}{pos?.rr ? `R:R 1:${pos.rr}` : "nema aktivnog setupa"}</div></div>
            </div>
            <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
              <span className="grow" />
              <button className="btn" onClick={() => nav(`/chart?s=${symbol}`)}>Chart</button>
              <button className="btn" onClick={() => nav(`/fundamentalna?s=${symbol}`)}>Fundamentalna analiza</button>
              <button className="btn" onClick={() => nav(`/trzista/${symbol}`)}>Detalj instrumenta</button>
            </div>
          </section>
          <div style={{ marginTop: 16 }}>{view === "tech" ? <TechSection key={symbol} symbol={symbol} /> : <PulsSection key={symbol} symbol={symbol} />}</div>
          <SharedSignals symbol={symbol} />
        </>
      ) : null}
      <div className="row between wrap" style={{ marginTop: 12, gap: 8 }}>
        <span className="row"><Unverified /><span className="dim small">Signali nisu potvrđeni forward testom.</span></span>
        <span className="dim small">Informativno, nije financijski savjet. Samo push, bez izvršavanja naloga.</span>
      </div>
    </>
  );
}
