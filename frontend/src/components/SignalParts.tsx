import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Term } from "./Term";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import type { Analysis } from "../lib/desk";
import { fmtPrice } from "../lib/format";
import type { FeedItem } from "../lib/hub";

const ARROW = (d: number | null | undefined) => (d == null ? <span className="dim">—</span> : d > 0 ? <span className="up">▲ gore</span> : <span className="down">▼ dolje</span>);

/** One timeframe's bias: candle direction plus every zone/sweep note (+1 up, -1 down each). >0 bullish, <0 bearish. */
const tfScore = (r: BiasRow) => r.dir + (r.notes ?? []).reduce((a, n) => a + (n.dir || 0), 0);

/** What each kind of zone usually means (shown after the note). */
const NOTE_HINT: Record<string, string> = {
  "fvg:-1": "zona otpora, odatle cijena često padne",
  "fvg:1": "zona podrške, odatle cijena često odskoči",
  "pd:-1": "skupo, prodavači aktivniji",
  "pd:1": "jeftino, kupci aktivniji",
};

interface BiasNote { dir: number; kind: string; text: string; with: boolean | null }
interface BiasRow { tf: string; dir: number; target: number | null; notes: BiasNote[]; missing?: boolean }
interface BiasCtx { rows: BiasRow[]; headline: string | null; note: string; is_demo: boolean }

/** Signali: BIAS (higher timeframes) → NARATIV (the story / where price is drawn) → ENTRY (this strategy's trade). */
export function BiasNarrativeEntry({ x }: { x: FeedItem }) {
  const { data: an, error } = useQuery({ queryKey: ["desk", "analysis", x.symbol], queryFn: () => api<Analysis>(`/api/desk/analysis/${x.symbol}`), staleTime: 60_000 });
  const { data: ctx } = useQuery({
    queryKey: ["signal-bias", x.symbol, x.side, x.time],
    queryFn: () => api<BiasCtx>(`/api/signals/bias?symbol=${x.symbol}&side=${x.side}${x.time ? `&time=${x.time}` : ""}`),
    staleTime: 300_000,
  });
  const long = x.side === "long";
  const tfs = ["W", "D", "H4", "H1"];
  // Each timeframe's bias at the signal time = sum of its factors (candle direction + FVG + sweep + premium/discount);
  // without the signal-time context, the current candle direction.
  const dirs = ctx
    ? ctx.rows.filter((r) => !r.missing).map((r) => Math.sign(tfScore(r))).filter((d) => d)
    : tfs.map((t) => an?.bias?.[t]?.dir).filter((d): d is number => !!d);
  const agree = dirs.filter((d) => (d > 0) === long).length;
  const known = dirs.length;
  const bulls = dirs.filter((d) => d > 0).length;
  const bears = known - bulls;
  const overall = !known ? 0 : bulls > bears ? 1 : bears > bulls ? -1 : 0;
  return (
    <div className="bne" data-testid="bias-narrative-entry">
      <div className="bne-col">
        <div className="eyebrow">1 · <Term k="bias">Bias</Term></div>
        {!an && !ctx ? <div className="dim small">{error ? "nema podataka" : "Učitavanje…"}</div> : (
          <>
            <div className="small" style={{ fontWeight: 700, marginBottom: 6 }} data-testid="bias-overall">
              {!known ? "Očekivani smjer: nema podataka" : overall > 0
                ? <span className="up">Očekuje se ▲ GORE · {bulls}/{known} timeframea bullish</span>
                : overall < 0 ? <span className="down">Očekuje se ▼ DOLJE · {bears}/{known} timeframea bearish</span>
                : <span className="dim">Nema jasnog smjera · {bulls} bullish, {bears} bearish</span>}
            </div>
            {ctx?.headline ? <div className="small" style={{ fontWeight: 600, marginBottom: 6 }} data-testid="bias-headline">{ctx.headline}</div> : null}
            {tfs.map((t) => {
              const r = ctx?.rows.find((z) => z.tf === t);
              const mixed = !!r && !r.missing && !!r.dir && (r.notes ?? []).some((n) => n.dir && n.dir !== r.dir);
              const score = r && !r.missing ? tfScore(r) : null;
              return (
                <div key={t} style={{ marginBottom: 6 }} data-testid={`bias-row-${t}`}>
                  <div className="row between small wrap" style={{ gap: 4 }}>
                    <span>
                      <span className="mono dim">{t}</span>
                      {score != null ? <span className={`tag ${score > 0 ? "green" : score < 0 ? "red" : ""}`} style={{ marginLeft: 6 }} data-testid={`bias-verdict-${t}`}
                        title={mixed ? "Neke stavke pokazuju suprotno; prevladava ova strana" : undefined}>
                        {score > 0 ? "BULLISH ▲ gore" : score < 0 ? "BEARISH ▼ dolje" : "neutralno"}{mixed ? " (miješano)" : ""}
                      </span> : null}
                    </span>
                    <span>
                      {r && !r.missing ? <><span className="dim">cijena ide </span>{ARROW(r.dir)}{r.target != null ? <span className="dim mono"> prema {fmtPrice(r.target)}</span> : null}</> : null}
                      {an ? <span className="dim"> · sada </span> : null}{an ? ARROW(an.bias?.[t]?.dir) : null}
                    </span>
                  </div>
                  {r?.missing ? <div className="dim small">· u trenutku signala: nema podataka</div> : (r?.notes ?? []).map((n, i) => (
                    <div key={i} className={`small ${n.with === true ? "up" : n.with === false ? "down" : "dim"}`}>
                      {n.dir > 0 ? "▲" : n.dir < 0 ? "▼" : "·"} {n.text}{NOTE_HINT[`${n.kind}:${n.dir}`] ? <span className="dim"> — {NOTE_HINT[`${n.kind}:${n.dir}`]}</span> : null}
                    </div>
                  ))}
                </div>
              );
            })}
            <div className="small" style={{ marginTop: 6 }}>
              {known ? <>Signal je {long ? "kupnja (gore)" : "prodaja (dolje)"}: {agree}/{known} timeframea su na njegovoj strani{agree < known / 2 ? <span className="warn"> · signal ide protiv biasa</span> : null}</> : "nema podataka"}
            </div>
            {an?.is_demo || ctx?.is_demo ? <div className="warn small">DEMO podaci</div> : null}
          </>
        )}
      </div>
      <div className="bne-col">
        <div className="eyebrow">2 · <Term k="narativ">Narativ</Term>{an ? ` (${an.narrative_tf})` : ""}</div>
        {!an ? <div className="dim small">{error ? "nema podataka" : "Učitavanje…"}</div> : (
          <>
            <div className="small">{an.summary?.text || "nema podataka"}</div>
            {an.fvg_h4 ? <div className="small" style={{ marginTop: 4 }}>H4 FVG {an.fvg_h4.dir > 0 ? "bikovski" : "medvjeđi"}: {fmtPrice(an.fvg_h4.bottom)} – {fmtPrice(an.fvg_h4.top)}</div> : null}
            {an.bias?.D ? <div className="small dim" style={{ marginTop: 4 }}>Dnevna meta likvidnosti: {fmtPrice(an.bias.D.target)}</div> : null}
            {(an.reasons ?? []).slice(0, 2).map((r, i) => <div key={i} className={`small ${r.tone === "bad" ? "down" : "dim"}`} style={{ marginTop: 2 }}>· {r.text}</div>)}
          </>
        )}
      </div>
      <div className="bne-col">
        <div className="eyebrow">3 · <Term k="entry">Entry</Term>{an ? ` (${an.entry_tf})` : ""}</div>
        <div className={long ? "up" : "down"} style={{ fontWeight: 600 }}>{long ? "▲ KUPNJA" : "▼ PRODAJA"} {x.symbol}</div>
        <div className="mono small">ulaz {fmtPrice(x.entry)} · SL {fmtPrice(x.sl)} · TP {fmtPrice(x.tp)}{x.rr ? ` · 1:${x.rr.toFixed(1)}` : ""}</div>
        <div className="small" style={{ marginTop: 4 }}>{x.reason || "Strategija nije zapisala razlog za ovaj signal."}</div>
      </div>
    </div>
  );
}

interface Smt { status: string; text: string; peer: string | null; tf: string }

export function SmtCheck({ x }: { x: FeedItem }) {
  const tf = x.tf === "1d" ? "1h" : x.tf === "5m" ? "15m" : x.tf;
  const { data, error } = useQuery({
    queryKey: ["smt", x.symbol, x.side, x.time, tf],
    queryFn: () => api<Smt>(`/api/signals/smt?symbol=${x.symbol}&side=${x.side}&time=${x.time ?? 0}&tf=${tf}`),
    staleTime: 300_000, enabled: !!x.time,
  });
  const tone = data?.status === "potvrđen" ? "green" : data?.status === "nije" ? "red" : "";
  return (
    <div className="row wrap small" style={{ gap: 8, margin: "10px 0" }} data-testid="smt-check">
      <span className="eyebrow"><Term k="smt">SMT</Term></span>
      {error ? <span className="dim">nema podataka</span> : !data ? <span className="dim">provjeravam…</span> : (
        <><span className={`tag ${tone}`}>{data.status}</span><span>{data.peer ? `${x.symbol} ↔ ${data.peer} · ${data.tf}: ` : ""}{data.text}</span></>
      )}
      <span className="dim">· SMT je dodatna provjera, nije dio testiranih pravila</span>
    </div>
  );
}

/** Did I take this signal? Yes → it goes to Portfelj i dnevnik (a record; the app places no orders). */
export function TakeBox({ x }: { x: FeedItem }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<null | { entry: string; sl: string; tp: string; risk: string }>(null);
  const send = useMutation({
    mutationFn: (taken: boolean) => api<{ trade_id: number | null }>("/api/signals/take", {
      method: "POST",
      body: JSON.stringify(taken && form ? {
        item_id: x.id, taken, source: x.source, source_name: x.source_name, symbol: x.symbol, side: x.side,
        entry: Number(form.entry), sl: Number(form.sl), tp: form.tp ? Number(form.tp) : null, risk_pct: Number(form.risk) || 1,
      } : { item_id: x.id, taken: false, source: x.source }),
    }),
    onSuccess: () => { setForm(null); qc.invalidateQueries({ queryKey: ["signal-feed"] }); qc.invalidateQueries({ queryKey: ["desk", "trades"] }); },
  });
  if (x.taken === true) return <div className="take done" data-testid="take-box">✓ Uzeo si ovaj trejd · zapisan je u <Link to="/racun?t=portfelj">Račun → Portfelj i dnevnik</Link></div>;
  if (x.taken === false) return <div className="take" data-testid="take-box">Označio si da ovaj trejd nisi uzeo.</div>;
  return (
    <div className="take" data-testid="take-box">
      <div className="row wrap" style={{ gap: 8 }}>
        <span className="small">Jesi li uzeo ovaj trejd?</span>
        <button className="btn primary sm" onClick={() => setForm({ entry: String(x.entry ?? ""), sl: String(x.sl ?? ""), tp: String(x.tp ?? ""), risk: "1" })}>Da, uzeo sam</button>
        <button className="btn sm" disabled={send.isPending} onClick={() => send.mutate(false)}>Ne, nisam</button>
      </div>
      {form ? (
        <form className="row wrap" style={{ gap: 8, marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); send.mutate(true); }}>
          {(["entry", "sl", "tp", "risk"] as const).map((k) => (
            <label key={k} className="small" style={{ display: "grid", gap: 2 }}>
              {{ entry: "Moj ulaz", sl: "Stop loss", tp: "Take profit", risk: "Rizik %" }[k]}
              <input className="input" type="number" step="any" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} style={{ width: 120 }} required={k !== "tp"} />
            </label>
          ))}
          <button className="btn primary sm" type="submit" disabled={send.isPending} style={{ alignSelf: "end" }}>Zapiši u dnevnik</button>
        </form>
      ) : null}
      {send.error ? <div className="down small" style={{ marginTop: 6 }}>{(send.error as Error).message}</div> : null}
    </div>
  );
}

interface SmtNow { peers: string[]; found: { peer: string; tf: string; side: string; text: string }[]; checked: { peer: string; tf: string; status: string }[]; text: string; note?: string }
interface ElementNowRes { symbol: string; rows: BiasRow[]; overall: number; up: number; down: number; known: number; headline: string | null; smt: SmtNow; is_demo: boolean; note: string }

interface EntryItem { kind: string; dir: number; time: number; ago: number; price: number; text: string }
interface EntryRes { bias: number; rows: { tf: string; missing: boolean; items: EntryItem[] }[]; pick: (EntryItem & { tf: string }) | null; verdict: string; is_demo: boolean }
const ENTRY_TERM: Record<string, string> = { CISD: "cisd", iFVG: "ifvg", CHoCH: "choch", BOS: "bos" };

/** Agentski stol: the same BIAS → NARATIV → ENTRY view for any element right now, plus SMT with correlated markets. */
export function ElementNow({ symbol }: { symbol: string }) {
  const { data: an } = useQuery({ queryKey: ["desk", "analysis", symbol], queryFn: () => api<Analysis>(`/api/desk/analysis/${symbol}`), staleTime: 60_000, refetchInterval: 120_000 });
  const { data: d, error } = useQuery({ queryKey: ["element-now", symbol], queryFn: () => api<ElementNowRes>(`/api/signals/now/${symbol}`), refetchInterval: 120_000 });
  const dir = d?.overall ?? 0;
  const { data: en, error: enErr } = useQuery({ queryKey: ["element-entry", symbol], queryFn: () => api<EntryRes>(`/api/signals/entry/${symbol}`), refetchInterval: 60_000 });
  const dirWord = dir > 0 ? "▲ KUPNJA" : dir < 0 ? "▼ PRODAJA" : "NEUTRALNO";
  return (
    <section className="panel" style={{ padding: 12, marginBottom: 12 }} data-testid="element-now">
      <div className="row between wrap" style={{ gap: 8, marginBottom: 8 }}>
        <div>
          <div className="eyebrow">BIAS · NARATIV · ENTRY · SADA</div>
          <div style={{ fontSize: 22, fontWeight: 700 }}>{symbol} <span className={dir > 0 ? "up" : dir < 0 ? "down" : "dim"}>{d ? dirWord : ""}</span></div>
        </div>
        <div className="row wrap" style={{ gap: 6 }}>
          {d ? <span className="tag">{d.known ? `${Math.max(d.up, d.down)}/${d.known} TF ${d.up >= d.down ? "bullish" : "bearish"}` : "nema podataka"}</span> : null}
          {d?.is_demo || an?.is_demo || en?.is_demo ? <span className="tag demo">DEMO</span> : null}
        </div>
      </div>
      <div className="bne">
        <div className="bne-col">
          <div className="eyebrow">1 · <Term k="bias">Bias</Term></div>
          {!d ? <div className="dim small">{error ? "nema podataka" : "Učitavanje…"}</div> : (
            <>
              {d.headline ? <div className="small" style={{ fontWeight: 600, marginBottom: 6 }}>{d.headline}</div> : null}
              {d.rows.map((r) => (
                <div key={r.tf} style={{ marginBottom: 4 }}>
                  <div className="row between small"><span className="mono dim">{r.tf}</span><span>{r.missing ? <span className="dim">nema podataka</span> : (
                    <span className={`tag ${tfScore(r) > 0 ? "green" : tfScore(r) < 0 ? "red" : ""}`} data-testid={`now-verdict-${r.tf}`}>{tfScore(r) > 0 ? "BULLISH ▲ gore" : tfScore(r) < 0 ? "BEARISH ▼ dolje" : "neutralno"}</span>
                  )}</span></div>
                  {r.notes.map((n, i) => <div key={i} className={`small ${n.dir > 0 ? "up" : n.dir < 0 ? "down" : "dim"}`}>· {n.text}</div>)}
                </div>
              ))}
              <div className="small" style={{ marginTop: 6 }}>{d.known ? `${d.up} bullish · ${d.down} bearish od ${d.known} timeframea` : "nema podataka"}</div>
            </>
          )}
        </div>
        <div className="bne-col">
          <div className="eyebrow">2 · <Term k="narativ">Narativ</Term>{an ? ` (${an.narrative_tf})` : ""}</div>
          {!an ? <div className="dim small">Učitavanje…</div> : (
            <>
              <div className="small">{an.summary?.text || "nema podataka"}</div>
              {an.fvg_h4 ? <div className="small" style={{ marginTop: 4 }}>H4 FVG {an.fvg_h4.dir > 0 ? "bikovski" : "medvjeđi"}: {fmtPrice(an.fvg_h4.bottom)} – {fmtPrice(an.fvg_h4.top)}</div> : null}
              {an.bias?.D ? <div className="small dim" style={{ marginTop: 4 }}>Dnevna meta likvidnosti: {fmtPrice(an.bias.D.target)}</div> : null}
              {(an.reasons ?? []).slice(0, 2).map((r, i) => <div key={i} className={`small ${r.tone === "bad" ? "down" : "dim"}`} style={{ marginTop: 2 }}>· {r.text}</div>)}
            </>
          )}
        </div>
        <div className="bne-col" data-testid="entry-ltf">
          <div className="eyebrow">3 · <Term k="entry">Entry</Term> (H1 → M1)</div>
          {!en ? <div className="dim small">{enErr ? "nema podataka" : "Učitavanje…"}</div> : (
            <>
              <div className={`small ${en.pick ? (en.pick.dir > 0 ? "up" : "down") : "dim"}`} style={{ fontWeight: 600, marginBottom: 6 }} data-testid="entry-verdict">{en.verdict}</div>
              {en.rows.map((r) => (
                <div key={r.tf} style={{ marginBottom: 4 }} data-testid={`entry-row-${r.tf}`}>
                  <div className="row between small" style={{ gap: 6 }}>
                    <span className="mono dim">{r.tf}</span>
                    <span>{r.missing ? <span className="dim">nema podataka</span> : !r.items.length ? <span className="dim">ništa formirano</span> : (
                      <span className="row wrap" style={{ gap: 4, justifyContent: "flex-end" }}>
                        {r.items.map((x) => <span key={x.kind} className={`tag ${x.dir === en.bias && en.bias ? (x.dir > 0 ? "green" : "red") : ""}`}>{x.dir > 0 ? "▲" : "▼"} <Term k={ENTRY_TERM[x.kind] ?? "entry"}>{x.kind}</Term></span>)}
                      </span>
                    )}</span>
                  </div>
                  {r.items.map((x) => <div key={x.kind} className={`small ${x.dir > 0 ? "up" : "down"}`}>· {x.text}</div>)}
                </div>
              ))}
            </>
          )}
        </div>
      </div>
      <div style={{ marginTop: 4 }} data-testid="smt-now">
        <div className="row wrap small" style={{ gap: 8 }}>
          <span className="eyebrow"><Term k="smt">SMT</Term></span>
          {!d ? <span className="dim">provjeravam…</span> : d.smt.peers.length === 0 ? <span className="dim">{d.smt.text}</span> : (
            <span className={`tag ${d.smt.found.length ? "amber" : ""}`}>{d.smt.text}</span>
          )}
          {d?.smt.peers.length ? <span className="dim">uspoređeno s: {d.smt.peers.join(", ")} · 15m / 1h / 4h</span> : null}
        </div>
        {d?.smt.found.map((f, i) => (
          <div key={i} className={`small ${f.side === "long" ? "up" : "down"}`} style={{ marginTop: 4 }}>
            {f.side === "long" ? "▲" : "▼"} {symbol} ↔ {f.peer} · {f.tf}: {f.text}
          </div>
        ))}
        {d?.smt.found.length === 0 && d.smt.checked.some((c) => c.status === "nema podataka") ? <div className="dim small" style={{ marginTop: 4 }}>Za dio parova nema stvarnih svijeća (nema podataka).</div> : null}
        {d?.smt.note ? <div className="dim small" style={{ marginTop: 4 }}>{d.smt.note}</div> : null}
      </div>
    </section>
  );
}
