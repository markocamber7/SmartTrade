import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, DemoBadge, Disclaimer, Loading, NoData, RiskBadge, Sparkline, TopBar } from "../components/ui";
import { api, del, post } from "../lib/api";
import { fmtPct, fmtPrice } from "../lib/format";
import { ASSET_LABEL, type InstrumentView } from "../lib/types";

const FILTERS = ["all", "fav", "stock", "crypto", "etf", "metal", "fx"] as const;

export default function Overview() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const q = useQuery({
    queryKey: ["watchlist"],
    queryFn: () => api<{ items: InstrumentView[]; any_demo: boolean }>("/api/watchlist"),
    refetchInterval: 60_000,
  });
  const toggle = useMutation({
    mutationFn: (it: InstrumentView) =>
      it.is_favorite ? del(`/api/favorites/${it.symbol}`) : post(`/api/favorites/${it.symbol}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  });

  const items = (q.data?.items ?? []).filter((i) =>
    filter === "all" ? true : filter === "fav" ? i.is_favorite : i.asset_class === filter,
  );

  return (
    <>
      <TopBar
        title="Pregled"
        sub="Watchlist i rizik"
        right={
          <Link className="iconbtn" to="/postavke" aria-label="Postavke">
            ⚙︎
          </Link>
        }
      />
      {q.data?.any_demo ? (
        <div className="banner">
          Neki instrumenti prikazuju <b>DEMO PODATKE</b> (nema API ključa za izvor). Brojke nisu stvarne.
        </div>
      ) : null}
      <div className="tabs" role="tablist">
        {FILTERS.map((f) => (
          <button key={f} className={`tab ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
            {f === "all" ? "Sve" : f === "fav" ? "★ Favoriti" : ASSET_LABEL[f]}
          </button>
        ))}
      </div>
      <Card>
        {q.isLoading ? <Loading /> : null}
        {q.isError ? <NoData text={`Nema podataka (${(q.error as Error).message})`} /> : null}
        {q.data && items.length === 0 ? <NoData text="Prazno" /> : null}
        {items.map((it) => (
          <div className="listitem" key={it.symbol}>
            <button
              className="iconbtn"
              aria-label={it.is_favorite ? "Makni iz favorita" : "Dodaj u favorite"}
              onClick={() => toggle.mutate(it)}
              style={{ color: it.is_favorite ? "#fbbf24" : "var(--muted)" }}
            >
              {it.is_favorite ? "★" : "☆"}
            </button>
            <Link to={`/instrument/${it.symbol}`} className="row grow" style={{ textDecoration: "none", color: "inherit" }}>
              <div className="grow">
                <div className="row" style={{ gap: 6 }}>
                  <b>{it.symbol}</b>
                  {it.is_demo ? <DemoBadge /> : null}
                </div>
                <div className="small muted" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {it.name}
                </div>
                <div style={{ marginTop: 4 }}>
                  <RiskBadge level={it.risk?.level} />
                </div>
              </div>
              <Sparkline values={it.sparkline} />
              <div style={{ textAlign: "right", minWidth: 84 }} className="mono">
                {it.status === "ok" ? (
                  <>
                    <div>{fmtPrice(it.price)}</div>
                    <div className={`small ${(it.change_1d ?? 0) >= 0 ? "up" : "down"}`}>{fmtPct(it.change_1d)}</div>
                  </>
                ) : (
                  <div className="small muted">nema podataka</div>
                )}
              </div>
            </Link>
          </div>
        ))}
      </Card>
      <Disclaimer />
    </>
  );
}
