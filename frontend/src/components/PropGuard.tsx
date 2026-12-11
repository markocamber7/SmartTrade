import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { Panel } from "./Shell";

export interface PropRules { enabled: boolean; daily_loss_pct: number; max_loss_pct: number; max_trades_day: number; max_losses_row: number; news_min: number; risk_pct: number; start: string | null }
export interface PropStatus {
  enabled: boolean; allowed: boolean; reasons: { code: string; text: string }[]; rules: PropRules;
  today_pnl_pct: number; total_pnl_pct: number; open_risk_pct: number; day_used_pct: number; day_left_pct: number;
  total_used_pct: number; total_left_pct: number; trades_today: number; losses_row: number; source: string;
}

const pc = (x: number) => `${x.toLocaleString("hr-HR", { maximumFractionDigits: 2 })} %`;

function Meter({ label, used, limit, note }: { label: string; used: number; limit: number; note: string }) {
  const f = limit > 0 ? Math.min(1, used / limit) : 0;
  const tone = f >= 0.85 ? "var(--red)" : f >= 0.5 ? "var(--amber)" : "var(--green)";
  return (
    <div className="kpi">
      <div className="l">{label}</div>
      <div className="v" style={{ color: tone }}>{note}</div>
      <div style={{ height: 4, background: "var(--border)", borderRadius: 2, marginTop: 6 }}><div style={{ width: `${f * 100}%`, height: 4, background: tone, borderRadius: 2 }} /></div>
    </div>
  );
}

const FIELDS: { k: keyof PropRules; l: string; step: number; hint: string }[] = [
  { k: "daily_loss_pct", l: "Dnevni gubitak (%)", step: 0.5, hint: "većina prop firmi: 5 %" },
  { k: "max_loss_pct", l: "Ukupni gubitak (%)", step: 0.5, hint: "većina prop firmi: 10 % od početka" },
  { k: "risk_pct", l: "Rizik po tradeu (%)", step: 0.05, hint: "za provjeru i veličinu u pushu" },
  { k: "max_trades_day", l: "Najviše tradeova dnevno", step: 1, hint: "" },
  { k: "max_losses_row", l: "Gubitaka zaredom → pauza", step: 1, hint: "pauza do sutra" },
  { k: "news_min", l: "Bez signala oko vijesti (min)", step: 5, hint: "prije i poslije važne vijesti" },
];

/** Prop-firm protection: shows the limits and filters signal pushes. It never places or closes orders. */
export function PropGuard() {
  const qc = useQueryClient();
  const { data: d } = useQuery({ queryKey: ["prop"], queryFn: () => api<PropStatus>("/api/trading/prop"), refetchInterval: 60_000 });
  const [edit, setEdit] = useState(false);
  const [form, setForm] = useState<Partial<PropRules>>({});
  const save = useMutation({
    mutationFn: (b: Partial<PropRules>) => api<PropStatus>("/api/trading/prop", { method: "PUT", body: JSON.stringify(b) }),
    onSuccess: (x) => { qc.setQueryData(["prop"], x); setEdit(false); setForm({}); },
  });
  const r = d?.rules;
  const val = (k: keyof PropRules) => (form[k] ?? r?.[k] ?? "") as string | number;
  return (
    <Panel title="Prop pravila" sub="filtar signala · aplikacija ne otvara ni ne zatvara pozicije" style={{ marginTop: 16 }}
      right={d ? (
        <div className="row" style={{ gap: 8 }}>
          <span className={`tag ${!d.enabled ? "" : d.allowed ? "green" : "red"}`} data-testid="prop-state">{!d.enabled ? "isključena" : d.allowed ? "signali dopušteni" : "signali pauzirani"}</span>
          {d.enabled ? <button className="btn sm" onClick={() => setEdit(!edit)}>{edit ? "Zatvori" : "Namjesti pravila"}</button> : null}
          <input type="checkbox" className="toggle" aria-label="Prop pravila uključena" checked={d.enabled} disabled={save.isPending}
            onChange={(e) => save.mutate({ enabled: e.target.checked })} />
        </div>
      ) : null}>
      {d && !d.enabled ? (
        <div className="dim" data-testid="prop-off">Prop pravila su isključena i ne filtriraju signale. Ako radiš prop izazov, uključi ih i namjesti svoja pravila (dnevni i ukupni gubitak, broj tradeova, vijesti).</div>
      ) : !d ? <div className="nodata">Učitavanje…</div> : (
        <div data-testid="prop">
          <div className="kpis" style={{ border: "1px solid var(--border)", borderRadius: 14 }}>
            <Meter label="Dnevni gubitak" used={d.day_used_pct} limit={d.rules.daily_loss_pct} note={`${pc(d.day_used_pct)} / ${pc(d.rules.daily_loss_pct)}`} />
            <Meter label="Ukupni gubitak" used={d.total_used_pct} limit={d.rules.max_loss_pct} note={`${pc(d.total_used_pct)} / ${pc(d.rules.max_loss_pct)}`} />
            <Meter label="Tradeova danas" used={d.trades_today} limit={d.rules.max_trades_day} note={`${d.trades_today} / ${d.rules.max_trades_day}`} />
            <Meter label="Gubitaka zaredom" used={d.losses_row} limit={d.rules.max_losses_row} note={`${d.losses_row} / ${d.rules.max_losses_row}`} />
          </div>
          {d.reasons.length ? (
            <div className="summary bad" style={{ marginTop: 10, display: "block" }} data-testid="prop-reasons">
              <b>Novi signali se ne šalju kao ulaz:</b> {d.reasons.map((x) => x.text).join(" · ")}. Signali se i dalje bilježe za statistiku.
            </div>
          ) : (
            <div className="summary good" style={{ marginTop: 10, display: "block" }}>
              Unutar svih granica. Push uz signal piše i veličinu pozicije za rizik {pc(d.rules.risk_pct)}. Oko važnih vijesti ({d.rules.news_min} min) signali se ne šalju.
            </div>
          )}
          <div className="dim small" style={{ marginTop: 6 }}>
            Računa se iz: {d.source} (otvoreni rizik {pc(d.open_risk_pct)}, danas {d.today_pnl_pct >= 0 ? "+" : ""}{pc(d.today_pnl_pct)}). Upiši svaki trade koji otvoriš, inače zaštita ne zna za njega.
          </div>
          {edit && r ? (
            <form data-testid="prop-form" style={{ marginTop: 12, display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 10 }}
              onSubmit={(e) => { e.preventDefault(); save.mutate(form); }}>
              <label className="small" style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input type="checkbox" checked={!!(form.enabled ?? r.enabled)} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} /> Zaštita uključena
              </label>
              {FIELDS.map((f) => (
                <label key={f.k} className="small" style={{ display: "grid", gap: 3 }}>
                  {f.l}
                  <input className="input" type="number" step={f.step} value={val(f.k)} onChange={(e) => setForm({ ...form, [f.k]: e.target.value === "" ? undefined : Number(e.target.value) })} />
                  {f.hint ? <span className="dim">{f.hint}</span> : null}
                </label>
              ))}
              <label className="small" style={{ display: "grid", gap: 3 }}>
                Početak izazova
                <input className="input" type="date" value={(form.start ?? r.start ?? "") as string} onChange={(e) => setForm({ ...form, start: e.target.value || null })} />
                <span className="dim">ukupni gubitak se broji od tog dana</span>
              </label>
              <div style={{ alignSelf: "end" }}>
                <button className="btn primary" type="submit" disabled={save.isPending}>Spremi pravila</button>
                {save.error ? <div className="down small">Spremanje nije uspjelo.</div> : null}
              </div>
            </form>
          ) : null}
        </div>
      )}
    </Panel>
  );
}
