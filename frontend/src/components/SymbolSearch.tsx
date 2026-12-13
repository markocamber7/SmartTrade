import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";

export interface Found { symbol: string; name: string; asset_class: string; in_watchlist: boolean }

const CLASS: Record<string, string> = {
  forex: "valuta", fx: "valuta", stock: "dionica", etf: "ETF", index: "indeks", metal: "metal", crypto: "kripto", commodity: "sirovina",
};

/** One search box for every screen: type a symbol, a name or an alias ("SP500", "zlato", "bitcoin") and pick. */
export function SymbolSearch({ value, onPick, placeholder = "Upiši element: SP500, zlato, EURUSD, AAPL, bitcoin…", only }: {
  value: string; onPick: (symbol: string) => void; placeholder?: string; only?: (f: Found) => boolean;
}) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const { data } = useQuery({
    queryKey: ["search", q],
    queryFn: () => api<{ items: Found[] }>(`/api/search?q=${encodeURIComponent(q)}&limit=12`),
    staleTime: 300_000,
    enabled: open,
  });
  const items = (data?.items ?? []).filter((f) => !only || only(f));
  useEffect(() => setHi(0), [q]);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const pick = (s: string) => { onPick(s); setQ(""); setOpen(false); };
  return (
    <div ref={box} style={{ position: "relative", zIndex: 50, width: "100%", maxWidth: 520 }} data-testid="symbol-search">
      <div className="row" style={{ gap: 8 }}>
        <input
          value={q}
          placeholder={placeholder}
          aria-label="Traži element"
          onFocus={() => setOpen(true)}
          onChange={(e) => { setQ(e.target.value); setOpen(true); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setHi(Math.min(hi + 1, items.length - 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setHi(Math.max(hi - 1, 0)); }
            else if (e.key === "Enter" && items[hi]) pick(items[hi].symbol);
            else if (e.key === "Escape") setOpen(false);
          }}
          style={{ flex: 1, minHeight: 38 }}
        />
        {value ? <span className="tag amber" style={{ whiteSpace: "nowrap" }}>{value}</span> : null}
      </div>
      {open && items.length ? (
        <div role="listbox" style={{ position: "absolute", zIndex: 60, top: 42, left: 0, right: 0, background: "var(--panel-solid)", border: "1px solid var(--border-2)", borderRadius: 4, maxHeight: 340, overflowY: "auto", boxShadow: "0 8px 24px rgba(0,0,0,.4)" }}>
          {items.map((f, i) => (
            <div key={f.symbol} role="option" aria-selected={i === hi} onMouseEnter={() => setHi(i)} onMouseDown={(e) => { e.preventDefault(); pick(f.symbol); }}
              style={{ padding: "8px 10px", cursor: "pointer", background: i === hi ? "var(--hover)" : "transparent", display: "flex", gap: 8, alignItems: "baseline" }}>
              <b className="mono" style={{ minWidth: 80 }}>{f.symbol}</b>
              <span className="small" style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
              <span className="dim small">{CLASS[f.asset_class] ?? f.asset_class}</span>
            </div>
          ))}
        </div>
      ) : open && q && data && !items.length ? (
        <div style={{ position: "absolute", zIndex: 60, top: 42, left: 0, right: 0, background: "var(--panel-solid)", border: "1px solid var(--border-2)", borderRadius: 4 }} className="nodata">nema takvog elementa</div>
      ) : null}
    </div>
  );
}
