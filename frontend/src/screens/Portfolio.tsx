import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Card, DemoBadge, Disclaimer, Loading, NoData, RiskBadge, TopBar } from "../components/ui";
import { api, del, post } from "../lib/api";
import { fmtNum, fmtPct, fmtPrice } from "../lib/format";
import { ASSET_LABEL, type RiskScore } from "../lib/types";

interface Pos {
  id: number; symbol: string; name: string; asset_class: string; quantity: number; avg_price: number;
  price: number | null; value: number | null; pnl_pct: number | null; weight: number | null; is_demo: boolean;
  status: string; risk: RiskScore | null;
}
interface Resp {
  positions: Pos[]; total_value: number; allocation: Record<string, number>; any_demo: boolean;
  risk: { level: string | null; explanation: string[] };
  dca: { id: number; symbol: string; amount: number; day_of_month: number }[];
}

const COLORS = ["#5B8DEF", "#34D399", "#FBBF24", "#FB7185", "#A78BFA", "#22D3EE"];

function Donut({ parts }: { parts: [string, number][] }) {
  const total = parts.reduce((s, [, v]) => s + v, 0);
  if (!total) return <NoData text="Nema pozicija" />;
  const r = 52, c = 2 * Math.PI * r;
  let off = 0;
  return (
    <div className="row" style={{ gap: 16 }}>
      <svg width="140" height="140" viewBox="0 0 140 140" role="img" aria-label="Alokacija portfelja">
        <g transform="rotate(-90 70 70)">
          {parts.map(([k, v], i) => {
            const len = (v / total) * c;
            const el = <circle key={k} cx="70" cy="70" r={r} fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="22" strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-off} />;
            off += len;
            return el;
          })}
        </g>
      </svg>
      <div className="grow small">
        {parts.map(([k, v], i) => (
          <div key={k} className="row between" style={{ padding: "3px 0" }}>
            <span><span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 3, background: COLORS[i % COLORS.length], marginRight: 6 }} />{ASSET_LABEL[k] ?? k}</span>
            <span className="mono">{fmtNum((v / total) * 100, 0)} %</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Portfolio() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["portfolio"], queryFn: () => api<Resp>("/api/portfolio") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["portfolio"] });
  const [form, setForm] = useState({ symbol: "", quantity: "", avg_price: "" });
  const [dca, setDca] = useState({ symbol: "", amount: "", day_of_month: "1" });
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const add = useMutation({
    mutationFn: () => post("/api/portfolio/positions", { symbol: form.symbol, quantity: Number(form.quantity), avg_price: Number(form.avg_price) }),
    onSuccess: () => { setForm({ symbol: "", quantity: "", avg_price: "" }); setErr(""); refresh(); },
    onError: (e) => setErr((e as Error).message),
  });
  const addDca = useMutation({
    mutationFn: () => post("/api/portfolio/dca", { symbol: dca.symbol, amount: Number(dca.amount), day_of_month: Number(dca.day_of_month) }),
    onSuccess: () => { setDca({ symbol: "", amount: "", day_of_month: "1" }); refresh(); },
    onError: (e) => setErr((e as Error).message),
  });
  const d = q.data;
  return (
    <>
      <TopBar title="Portfelj" sub="Ručne pozicije i rizik" />
      {q.isLoading ? <Loading /> : null}
      {d?.any_demo ? <div className="banner">Cijene dijela pozicija su <b>DEMO PODACI</b>.</div> : null}
      {d ? (
        <>
          <Card>
            <div className="row between">
              <h3>Ukupno</h3>
              <span className="mono" style={{ fontSize: 20, fontWeight: 700 }}>{fmtPrice(d.total_value)}</span>
            </div>
            <Donut parts={Object.entries(d.allocation)} />
          </Card>
          <Card>
            <div className="row between"><h3>Ukupni rizik</h3><RiskBadge level={d.risk.level} /></div>
            <div className="reasons">{d.risk.explanation.map((e, i) => <div key={i}>{e}</div>)}</div>
          </Card>
          <Card>
            <h3>Pozicije</h3>
            {d.positions.length === 0 ? <NoData text="Dodaj prvu poziciju ispod." /> : null}
            {d.positions.map((p) => (
              <div key={p.id}>
                <div className="listitem">
                  <button className="grow" style={{ background: "none", border: "none", textAlign: "left", cursor: "pointer", padding: 0, minHeight: 44, minWidth: 0 }} onClick={() => setOpen(open === p.id ? null : p.id)}>
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}><b>{p.symbol}</b>{p.is_demo ? <DemoBadge /> : null}<RiskBadge level={p.risk?.level} /></div>
                    <div className="small muted">{p.quantity} × {fmtPrice(p.avg_price)} · udio {p.weight === null ? "—" : `${fmtNum(p.weight * 100, 0)} %`}</div>
                  </button>
                  <div className="mono" style={{ textAlign: "right", minWidth: 90 }}>
                    <div>{p.value === null ? "nema podataka" : fmtPrice(p.value)}</div>
                    <div className={`small ${(p.pnl_pct ?? 0) >= 0 ? "up" : "down"}`}>{fmtPct(p.pnl_pct)}</div>
                  </div>
                  <button className="iconbtn" aria-label={`Obriši ${p.symbol}`} onClick={() => del(`/api/portfolio/positions/${p.id}`).then(refresh)}>✕</button>
                </div>
                {open === p.id && p.risk ? (
                  <div className="reasons" style={{ padding: "0 4px 8px" }}>
                    {p.risk.factors.map((f) => (
                      <div key={f.key}>
                        <div className="row between"><b className="small">{f.label}</b><span className="mono small">{f.display}</span></div>
                        <div className="small"><span className="muted">Zašto: </span>{f.why}</div>
                        <div className="small"><span className="muted">Što bi je promijenilo: </span>{f.what_would_change}</div>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
          </Card>
          <Card>
            <h3>Dodaj poziciju</h3>
            <div className="row" style={{ gap: 8 }}>
              <div className="grow"><label htmlFor="ps">Simbol</label><input id="ps" value={form.symbol} placeholder="AAPL" onChange={(e) => setForm({ ...form, symbol: e.target.value.toUpperCase() })} /></div>
              <div className="grow"><label htmlFor="pq">Količina</label><input id="pq" inputMode="decimal" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></div>
              <div className="grow"><label htmlFor="pp">Prosj. cijena</label><input id="pp" inputMode="decimal" value={form.avg_price} onChange={(e) => setForm({ ...form, avg_price: e.target.value })} /></div>
            </div>
            <div style={{ marginTop: 10 }}><button className="btn primary" onClick={() => add.mutate()}>Dodaj</button></div>
            {err ? <div className="small down" style={{ marginTop: 6 }}>{err}</div> : null}
          </Card>
          <Card>
            <h3>DCA podsjetnici</h3>
            <div className="small muted">Podsjetnik stiže kao push; ništa se ne kupuje automatski.</div>
            {d.dca.map((x) => (
              <div key={x.id} className="listitem">
                <div className="grow"><b>{x.symbol}</b> <span className="small muted">{fmtNum(x.amount, 2)} · svakog {x.day_of_month}. u mjesecu</span></div>
                <button className="iconbtn" aria-label="Obriši podsjetnik" onClick={() => del(`/api/portfolio/dca/${x.id}`).then(refresh)}>✕</button>
              </div>
            ))}
            <div className="row" style={{ gap: 8 }}>
              <div className="grow"><label htmlFor="ds">Simbol</label><input id="ds" value={dca.symbol} placeholder="VWCE" onChange={(e) => setDca({ ...dca, symbol: e.target.value.toUpperCase() })} /></div>
              <div className="grow"><label htmlFor="da">Iznos</label><input id="da" inputMode="decimal" value={dca.amount} onChange={(e) => setDca({ ...dca, amount: e.target.value })} /></div>
              <div className="grow"><label htmlFor="dd">Dan</label><input id="dd" type="number" min={1} max={28} value={dca.day_of_month} onChange={(e) => setDca({ ...dca, day_of_month: e.target.value })} /></div>
            </div>
            <div style={{ marginTop: 10 }}><button className="btn" onClick={() => addDca.mutate()}>Dodaj podsjetnik</button></div>
          </Card>
        </>
      ) : null}
      <Disclaimer />
    </>
  );
}
