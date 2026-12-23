import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Term } from "./Term";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Panel, StatusBadge } from "./Shell";
import { TradeChart } from "./TradeChart";
import { api, getToken, isGuest } from "../lib/api";
import { GUEST_MSG } from "../lib/demo";
import { fmtPrice } from "../lib/format";
import { metrics, num, unitFmt, useHub, useHubSet, type FeedItem, type HubItem } from "../lib/hub";

const SORTS = [
  ["win_desc", "Najveći winrate"],
  ["profit_desc", "Najveći dobitak"],
  ["loss_desc", "Najveći gubitak"],
  ["win_asc", "Najmanji winrate"],
  ["name", "Po imenu"],
] as const;
type Sort = (typeof SORTS)[number][0];
const when = (t?: number | null) => (t ? new Date(t * 1000).toLocaleString("hr-HR", { dateStyle: "short", timeStyle: "short" }) : "—");
const STATE: Record<string, string> = { signal: "signal", otvoren: "u trejdu", zatvoren: "zatvoren", isteklo: "isteklo" };

function sortItems(xs: HubItem[], s: Sort): HubItem[] {
  const m = new Map(xs.map((x) => [x.key, metrics(x)]));
  const last = (v: number | null | undefined, dir: 1 | -1) => (v == null ? Infinity : dir * v);
  const by = {
    win_desc: (a: HubItem, b: HubItem) => last(m.get(a.key)!.win, -1) - last(m.get(b.key)!.win, -1),
    win_asc: (a: HubItem, b: HubItem) => last(m.get(a.key)!.win, 1) - last(m.get(b.key)!.win, 1),
    profit_desc: (a: HubItem, b: HubItem) => last(m.get(a.key)!.profit, -1) - last(m.get(b.key)!.profit, -1),
    loss_desc: (a: HubItem, b: HubItem) => last(m.get(a.key)!.loss, 1) - last(m.get(b.key)!.loss, 1),
    name: (a: HubItem, b: HubItem) => a.name.localeCompare(b.name, "hr"),
  }[s];
  return [...xs].sort((a, b) => by(a, b) || a.name.localeCompare(b.name, "hr"));
}

export function Stat({ l, v, s, tone }: { l: React.ReactNode; v: string; s?: string; tone?: string }) {
  return <div><div className="l">{l}</div><div className={`v ${tone ?? ""}`} style={{ fontSize: 19 }}>{v}</div>{s ? <div className="s">{s}</div> : null}</div>;
}

export function LastTrades({ rows, tf }: { rows: FeedItem[]; tf: string }) {
  const [pick, setPick] = useState(0);
  if (!rows.length) return <div className="nodata">Još nema trejdova na stvarnim podacima (DEMO se ne broji).</div>;
  const t = rows[Math.min(pick, rows.length - 1)];
  return (
    <>
      <div className="qf-scroll">
        <table className="t">
          <thead><tr><th>Vrijeme</th><th>Tržište</th><th>Smjer</th><th>Stanje</th><th className="n">Ulaz</th><th className="n">SL</th><th className="n">TP</th><th className="n">Rezultat</th></tr></thead>
          <tbody>{rows.map((x, i) => (
            <tr key={x.id} className={i === pick ? "sel" : ""} onClick={() => setPick(i)} style={{ cursor: "pointer" }}>
              <td className="mono small">{when(x.time)}</td><td>{x.symbol}</td>
              <td className={x.side === "long" ? "up" : "down"}>{x.side === "long" ? "KUPNJA" : "PRODAJA"}</td>
              <td>{STATE[x.state] ?? x.state}</td>
              <td className="n">{fmtPrice(x.entry)}</td><td className="n">{fmtPrice(x.sl)}</td><td className="n">{fmtPrice(x.tp)}</td>
              <td className={`n ${(x.result ?? 0) >= 0 ? "up" : "down"}`}>{unitFmt(x.result, x.unit)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <div style={{ marginTop: 12 }}>
        <TradeChart key={t.id} t={{ symbol: t.symbol, side: t.side, time: t.time, entry: t.entry, sl: t.sl, tp: t.tp, exit: t.exit ?? null, exit_time: t.exit_time ?? null }} tf={t.tf || tf} height={260} />
        {t.reason ? <div className="why" style={{ marginTop: 8 }}>{t.reason}</div> : null}
      </div>
    </>
  );
}

interface Change { id: number; text: string; files: { name: string; type: string; size: number }[]; status: string; created_at: string | null }

async function openFile(cid: number, name: string) {
  const r = await fetch(`/api/strategy-hub/changes/${cid}/files/${encodeURIComponent(name)}`, { headers: { Authorization: `Bearer ${getToken() ?? ""}` } });
  if (!r.ok) return;
  window.open(URL.createObjectURL(await r.blob()), "_blank", "noopener");
}

function Changes({ x }: { x: HubItem }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const { data } = useQuery({ queryKey: ["hub-changes", x.key], queryFn: () => api<{ items: Change[] }>(`/api/strategy-hub/${encodeURIComponent(x.key)}/changes`) });
  const send = useMutation({
    mutationFn: async () => {
      if (isGuest()) throw new Error(GUEST_MSG);
      const fd = new FormData();
      fd.append("text", text);
      files.forEach((f) => fd.append("files", f));
      const r = await fetch(`/api/strategy-hub/${encodeURIComponent(x.key)}/changes`, { method: "POST", body: fd, headers: { Authorization: `Bearer ${getToken() ?? ""}` } });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `greška ${r.status}`);
      return r.json();
    },
    onSuccess: () => { setText(""); setFiles([]); setErr(null); qc.invalidateQueries({ queryKey: ["hub-changes", x.key] }); },
    onError: (e) => setErr((e as Error).message),
  });
  const rerun = useMutation({
    mutationFn: () => api(`/api/strategies/${x.user_strategy_id}/backtest`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["strategy-hub"] }),
  });
  return (
    <div data-testid="hub-changes">
      <textarea className="input" rows={3} placeholder="Opiši izmjenu (npr. SL ispod sweepa, samo London sesija, cilj 3R)…" value={text} onChange={(e) => setText(e.target.value)} style={{ width: "100%" }} />
      <div className="row wrap" style={{ gap: 8, marginTop: 8 }}>
        <label className="btn sm" style={{ cursor: "pointer" }}>
          Dodaj slike / video
          <input type="file" multiple accept="image/png,image/jpeg,image/webp,image/gif,video/mp4,video/webm,video/quicktime" style={{ display: "none" }}
            onChange={(e) => setFiles([...files, ...Array.from(e.target.files ?? [])].slice(0, 6))} aria-label="Slike ili video" />
        </label>
        {files.map((f) => <span key={f.name} className="tag">{f.name}</span>)}
        <span className="grow" />
        <button className="btn primary sm" disabled={send.isPending || (!text.trim() && !files.length)} onClick={() => send.mutate()}>{send.isPending ? "Šaljem…" : "Pošalji izmjenu"}</button>
        {x.kind === "user" ? <button className="btn sm" disabled={rerun.isPending} onClick={() => rerun.mutate()}>{rerun.isPending ? "Pokrećem…" : "Ponovno backtestiraj"}</button> : null}
      </div>
      {err ? <div className="down small" style={{ marginTop: 6 }}>{err}</div> : null}
      {rerun.isSuccess ? <div className="up small" style={{ marginTop: 6 }}>Backtest pokrenut. Rezultat je za par minuta u Moje strategije.</div> : null}
      <div className="dim small" style={{ marginTop: 6 }}>
        {x.kind === "user"
          ? "Za svoju strategiju parametre mijenjaš u Moje strategije, a gumb Ponovno backtestiraj odmah ponovi 70/30 test."
          : "Izmjena se sprema sa slikama i videom. Pravila se ručno prenesu i testiraju kao novi krug backtesta (kriteriji se zapišu prije računanja), pa rezultat dobije svoju oznaku. Stara verzija ostaje dok nova ne prođe."}
      </div>
      {data?.items.length ? (
        <div style={{ marginTop: 10 }}>
          {data.items.map((c) => (
            <div key={c.id} className="srow" style={{ cursor: "default" }}>
              <span style={{ minWidth: 0 }}>
                <span className="mono small dim">{c.created_at ? new Date(c.created_at).toLocaleString("hr-HR") : ""}</span> <span className="tag">{c.status}</span>
                <div className="small">{c.text || "—"}</div>
                <div className="row wrap" style={{ gap: 6, marginTop: 4 }}>
                  {c.files.map((f) => <button key={f.name} className="btn sm" onClick={() => void openFile(c.id, f.name)}>{f.type.startsWith("video") ? "▶" : "🖼"} {f.name}</button>)}
                </div>
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function StrategyDetail({ x, compact = false }: { x: HubItem; compact?: boolean }) {
  const set = useHubSet();
  const m = metrics(x);
  const bt = x.backtest;
  return (
    <div data-testid="strategy-detail" style={{ minWidth: 0 }}>
      <div className="row between wrap" style={{ gap: 10, alignItems: "flex-start" }}>
        <div style={{ minWidth: 0 }}>
          <div className="eyebrow">{x.group}{x.tf ? ` · ${x.tf}` : ""}</div>
          <h2 style={{ margin: "4px 0 6px", fontSize: 22 }}>{x.name}</h2>
          <div className="pillrow">
            <StatusBadge status={x.status} testId="strategy-status" />
            {x.markets.slice(0, 8).map((s) => <span key={s} className="tag">{s}</span>)}
          </div>
        </div>
        <label className="row" style={{ gap: 8, cursor: "pointer" }}>
          <span className="small">Šalje mi signale</span>
          <input type="checkbox" className="toggle" checked={x.push} aria-label={`Signali: ${x.name}`} onChange={(e) => set.mutate({ key: x.key, push: e.target.checked })} />
        </label>
      </div>
      <label className="row" style={{ gap: 8, cursor: "pointer", marginTop: 10 }}>
        <input type="checkbox" className="toggle" checked={x.smt} aria-label={`SMT provjera: ${x.name}`} onChange={(e) => set.mutate({ key: x.key, smt: e.target.checked })} />
        <span className="small">Provjeri SMT uz svaki signal <span className="dim">(usporedba s parom: EURUSD↔GBPUSD, XAU↔XAG, US500↔US100…)</span></span>
      </label>
      {x.push_shared_with.length ? <div className="dim small" style={{ marginTop: 6 }}>Push dijeli s: {x.push_shared_with.join(", ")}.</div> : null}
      {!compact ? (
        <div className="row wrap" style={{ gap: 8, marginTop: 12 }}>
          {x.in_bot
            ? <button className="btn sm" onClick={() => set.mutate({ key: x.key, in_bot: false })}>Ukloni iz Trading Bota</button>
            : <button className="btn primary sm" onClick={() => set.mutate({ key: x.key, in_bot: true })}>Dodaj u Trading Bot</button>}
          {x.in_bot ? <Link className="btn sm" to={`/bot?s=${encodeURIComponent(x.key)}`}>Otvori u Trading Botu</Link> : null}
        </div>
      ) : null}
      <div className="stats5" style={{ marginTop: 14 }}>
        <Stat l={<Term k="winrate">Winrate</Term>} v={m.win == null ? "—" : `${num(m.win)} %`} s={m.source} />
        <Stat l={<Term k="rr">Prosj. R:R</Term>} v={(x.live.n >= 10 ? x.live.rr : bt?.rr) == null ? "—" : `1:${num(x.live.n >= 10 ? x.live.rr : bt?.rr, 2)}`} />
        <Stat l={<Term k="ocekivanje">Očekivanje</Term>} v={bt?.expectancy == null ? "—" : unitFmt(bt.expectancy, bt.unit)} s="po trejdu (backtest)" tone={(bt?.expectancy ?? 0) >= 0 ? "up" : "down"} />
        <Stat l="Dobitak" v={m.profit == null ? "—" : unitFmt(m.profit, m.profitUnit, 1)} s={bt?.total_label ?? (bt?.total != null ? "ukupno" : "uživo ukupno")} tone={(m.profit ?? 0) >= 0 ? "up" : "down"} />
        <Stat l="Najveći gubitak" v={m.loss == null ? "—" : unitFmt(m.loss, m.lossUnit, 1)} s={bt?.max_dd != null ? "najveći pad" : "najgori trejd"} tone="down" />
      </div>
      <div className="dim small" style={{ marginTop: 6 }}>
        Uživo (zadnjih 365 dana): {x.live.n} zatvorenih{x.live.n ? ` · winrate ${num(x.live.win_pct)} % · ukupno ${unitFmt(x.live.total, x.live.unit)}` : ""} · {x.live.open} aktivnih.
        {bt?.period ? ` Backtest: ${bt.period}${bt.trades ? `, ${bt.trades} trejdova` : ""}.` : " Backtest: nema podataka."}
      </div>
      <div className="eyebrow" style={{ margin: "16px 0 6px" }}>Pravila</div>
      <div className="why" style={{ whiteSpace: "pre-wrap" }}>{x.rule || "nema opisa"}</div>
      <div className="eyebrow" style={{ margin: "16px 0 6px" }}>Kako bot radi</div>
      <div className="why">{x.how}</div>
      {bt?.note ? <div className="dim small" style={{ marginTop: 8 }}>{bt.note}</div> : null}
      <div className="row between wrap" style={{ gap: 8, margin: "16px 0 6px" }}>
        <div className="eyebrow">Zadnjih 10 trejdova</div>
        <Link className="btn sm" to={`/signali?strategija=${encodeURIComponent(x.key)}&dana=0`} data-testid="all-trades">Svi trejdovi ove strategije →</Link>
      </div>
      <LastTrades rows={x.last} tf={x.tf} />
      <div className="eyebrow" style={{ margin: "18px 0 6px" }}>Izmijeni strategiju</div>
      <Changes x={x} />
    </div>
  );
}

/** Signali → Odaberi strategije: search, sort, switch pushes, open a strategy's rules, last trades and changes. */
export function StrategyCatalog() {
  const { data, isLoading, error } = useHub();
  const set = useHubSet();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<Sort>("win_desc");
  const [grp, setGrp] = useState("sve");
  const [pick, setPick] = useState<string | null>(null);
  const items = useMemo(() => data?.items ?? [], [data]);
  const groups = useMemo(() => [...new Set(items.map((x) => x.group))], [items]);
  const rows = sortItems(items.filter((x) => (grp === "sve" || x.group === grp) && x.name.toLowerCase().includes(q.trim().toLowerCase())), sort);
  const sel = rows.find((x) => x.key === pick) ?? rows[0];
  const on = items.filter((x) => x.push).length;
  return (
    <Panel title="Odaberi strategije" sub={`${on} od ${items.length} ti šalje signale · samo push, bez naloga`} style={{ marginBottom: 16 }}>
      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <input className="input" placeholder="Traži strategiju po imenu…" aria-label="Traži strategiju" value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: "1 1 220px", width: "auto" }} />
        <select aria-label="Sortiraj" value={sort} onChange={(e) => setSort(e.target.value as Sort)} style={{ width: "auto" }}>
          {SORTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <select aria-label="Grupa" value={grp} onChange={(e) => setGrp(e.target.value)} style={{ width: "auto" }}>
          <option value="sve">Sve grupe</option>
          {groups.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
      </div>
      {error ? <div className="nodata">nema podataka: {(error as Error).message}</div> : null}
      {isLoading ? <div className="nodata">Učitavanje…</div> : null}
      {data && !rows.length ? <div className="nodata">Nijedna strategija ne odgovara pretrazi.</div> : null}
      {sel ? (
        <div className="split" data-testid="signal-sources">
          <div className="feedlist" role="listbox" aria-label="Strategije">
            {rows.map((x) => {
              const m = metrics(x);
              return (
                <div key={x.key} role="option" aria-selected={x.key === sel.key} className={`fitem ${x.key === sel.key ? "sel" : ""}`} onClick={() => setPick(x.key)} tabIndex={0}
                  onKeyDown={(e) => { if (e.key === "Enter") setPick(x.key); }}>
                  <span className="nm">{x.name}</span>
                  <span className="mt">{x.group} · win {m.win == null ? "—" : `${num(m.win)} %`} · {m.profit == null ? "—" : unitFmt(m.profit, m.profitUnit, 1)}</span>
                  <span className="vl" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" className="toggle" checked={x.push} aria-label={x.name} disabled={set.isPending && set.variables?.key === x.key}
                      onChange={(e) => set.mutate({ key: x.key, push: e.target.checked })} />
                  </span>
                </div>
              );
            })}
          </div>
          <StrategyDetail key={sel.key} x={sel} />
        </div>
      ) : null}
      <div className="dim small" style={{ marginTop: 12 }}>
        Sortiranje koristi rezultate uživo kad strategija ima barem 10 zatvorenih trejdova, inače backtest. Jedinice se razlikuju (R ili % računa) pa ih uspoređuj oprezno. ICT modeli i SimpleICT nisu prošli test. {data?.disclaimer}
      </div>
    </Panel>
  );
}
