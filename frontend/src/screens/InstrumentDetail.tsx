import { useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { CandleChart } from "../components/CandleChart";
import { Card, DemoBadge, Disclaimer, Loading, NoData, RiskBadge, TopBar } from "../components/ui";
import { api } from "../lib/api";
import { fmtPct, fmtPrice, fmtTime } from "../lib/format";
import type { InstrumentView } from "../lib/types";

export default function InstrumentDetail() {
  const { symbol = "" } = useParams();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["instrument", symbol], queryFn: () => api<InstrumentView>(`/api/instruments/${symbol}`) });
  const d = q.data;
  return (
    <>
      <TopBar
        title={symbol}
        sub={d?.name}
        right={
          <button className="iconbtn" onClick={() => nav(-1)} aria-label="Natrag">
            ←
          </button>
        }
      />
      {q.isLoading ? <Loading /> : null}
      {q.isError ? <NoData /> : null}
      {d ? (
        <>
          <Card>
            <div className="row between">
              <div>
                <div style={{ fontSize: 26, fontWeight: 700 }} className="mono">
                  {d.status === "ok" ? fmtPrice(d.price) : "nema podataka"}
                </div>
                <div className={(d.change_1d ?? 0) >= 0 ? "up" : "down"}>{fmtPct(d.change_1d)} (1 d)</div>
              </div>
              <div style={{ textAlign: "right" }}>
                {d.is_demo ? <DemoBadge /> : <span className="badge">{d.source}</span>}
                {d.as_of ? <div className="small muted">{fmtTime(d.as_of)}</div> : null}
              </div>
            </div>
            {d.status !== "ok" ? <NoData text={`Nema podataka. ${d.message}`} /> : null}
            {d.candles && d.candles.length ? <CandleChart candles={d.candles.slice(-180)} height={260} /> : null}
          </Card>
          <Card>
            <div className="row between">
              <h3>Ocjena rizika</h3>
              <RiskBadge level={d.risk?.level} />
            </div>
            {d.risk ? (
              <>
                <p className="small">{d.risk.summary}</p>
                <div className="reasons">
                  {d.risk.factors.map((f) => (
                    <div key={f.key}>
                      <div className="row between">
                        <b>{f.label}</b>
                        <span className="mono">{f.display}</span>
                      </div>
                      <div className="small">
                        <span className="muted">Zašto: </span>
                        {f.why}
                      </div>
                      <div className="small">
                        <span className="muted">Što bi je promijenilo: </span>
                        {f.what_would_change}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <NoData />
            )}
            {d.is_demo ? <div className="banner">Ocjena je izračunata iz DEMO PODATAKA i nije stvarna.</div> : null}
          </Card>
          <Disclaimer />
        </>
      ) : null}
    </>
  );
}
