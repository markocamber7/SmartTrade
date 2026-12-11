"""Round 127: paper tracking of the index volatility risk premium (short 30-day ATM straddle). Signals + push only.

Rule (unchanged from lab/vrp127.py): every 30 calendar days sell a 30-day at-the-money straddle on NASDAQ-100, S&P 500
and Dow Jones. Modelled premium = 0.8 × σ × √(days/365) with σ = 0.93 × VXN / VIX / VXD; payoff = |S_end/S_start − 1|;
cost 0.15 % of S. Backtest (FRED, NDX 2001-26, SPX/DJIA 2016-26): n 550, +0.39 % of S per cycle, p 0.005, worst
−26.6 %. Fragile: with σ = 0.90 × index or cost 0.30 % it is only +0.24 % (p 0.06). NEPOTVRĐENO, tail risk.

Round 145 (same cycles): sell only the 30-day ATM put (= covered call). Premium 0.4 × σ × √(days/365), payoff
max(0, 1 − S_end/S_start), cost 0.10 %. Backtest +0.66 % of S per cycle (n 550, p < 0.0001, win 78 %), Sharpe 0.20 vs
0.17 buy-and-hold, worst −21.7 %: mostly index exposure plus the premium. Tracked alongside as "put".
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify
from app.services.rsi2_index import fetch

CATEGORY = "INDEX_VRP"
URL = "/tocnost"
FORWARD_START = "2026-12-11"
MARKETS = {
    "US100": ("NASDAQ100", "VXNCLS", "Nasdaq 100"),
    "US500": ("SP500", "VIXCLS", "S&P 500"),
    "US30": ("DJIA", "VXDCLS", "Dow Jones"),
}
K_IV, COST, DAYS = 0.93, 0.0015, 30
PUT_COST = 0.0010
MIN_N = 36
BACKTEST = {"mean_pct": 0.39, "worst_pct": -26.6}
RULE = (
    "Svakih 30 dana prodaj 30-dnevni ATM straddle (call + put na trenutnoj cijeni). Premija se procjenjuje iz indeksa "
    "volatilnosti (0,93 × VXN / VIX / VXD), gubitak = koliko se indeks pomakne u bilo kojem smjeru. Trošak 0,15 %. "
    "Neograničen rizik: veliki pad ili rast pojede više mjeseci premije."
)


def premium(iv: float, days: int) -> float:
    return 0.8 * K_IV * iv / 100 * math.sqrt(days / 365)


def put_premium(iv: float, days: int) -> float:
    return 0.4 * K_IV * iv / 100 * math.sqrt(days / 365)


def track(px: pd.Series, iv: pd.Series, forward_start: str = FORWARD_START) -> dict[str, Any]:
    df = pd.DataFrame({"px": px, "iv": iv}).dropna()
    df = df[df.index >= pd.Timestamp(forward_start)]
    if df.empty:
        return {"status": "ok", "closed": [], "open": None, "note": "čeka prvo zatvaranje nakon početka"}
    idx, closed, i = df.index, [], 0
    while True:
        t0 = idx[i]
        j = idx.searchsorted(t0 + pd.Timedelta(days=DAYS))
        if j >= len(df):
            break
        s0, s1 = float(df.px.iloc[i]), float(df.px.iloc[j])
        prem = premium(float(df.iv.iloc[i]), (idx[j] - t0).days)
        move = abs(s1 / s0 - 1)
        pp = put_premium(float(df.iv.iloc[i]), (idx[j] - t0).days)
        closed.append(
            {
                "start": str(t0.date()),
                "end": str(idx[j].date()),
                "s0": s0,
                "s1": s1,
                "iv": float(df.iv.iloc[i]),
                "premium_pct": prem * 100,
                "move_pct": move * 100,
                "net_pct": (prem - move - COST) * 100,
                "put_net_pct": (pp - max(0.0, 1 - s1 / s0) - PUT_COST) * 100,
            }
        )
        i = j
    t0 = idx[i]
    s0, now = float(df.px.iloc[i]), float(df.px.iloc[-1])
    prem = premium(float(df.iv.iloc[i]), DAYS)
    op = {
        "start": str(t0.date()),
        "end_due": str((t0 + pd.Timedelta(days=DAYS)).date()),
        "s0": s0,
        "iv": float(df.iv.iloc[i]),
        "premium_pct": prem * 100,
        "breakeven_low": s0 * (1 - prem + COST),
        "breakeven_high": s0 * (1 + prem - COST),
        "last": now,
        "unrealised_pct": (prem - abs(now / s0 - 1) - COST) * 100,
        "put_premium_pct": put_premium(float(df.iv.iloc[i]), DAYS) * 100,
        "put_breakeven": s0 * (1 - put_premium(float(df.iv.iloc[i]), DAYS) + PUT_COST),
        "put_unrealised_pct": (put_premium(float(df.iv.iloc[i]), DAYS) - max(0.0, 1 - now / s0) - PUT_COST) * 100,
    }
    return {
        "status": "ok",
        "date": str(idx[-1].date()),
        "price": now,
        "iv_now": float(df.iv.iloc[-1]),
        "open": op,
        "closed": closed,
    }


def summary(markets: list[dict[str, Any]], field: str = "net_pct") -> dict[str, Any]:
    x = np.array([c[field] for m in markets for c in m.get("closed", []) if field in c], float)
    n = len(x)
    out: dict[str, Any] = {"n": n}
    if n:
        out.update(
            mean_pct=float(x.mean()), win=float((x > 0).mean()), sum_pct=float(x.sum()), worst_pct=float(x.min())
        )
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        p = 0.5 * math.erfc(x.mean() / (x.std(ddof=1) / math.sqrt(n)) / math.sqrt(2))
    out["p"] = p
    if n < MIN_N:
        out["state"] = "premalo"
        out["text"] = f"{n}/{MIN_N} zatvorenih ciklusa. Do tada je rezultat slučajnost, ne dokaz."
    elif out["mean_pct"] > 0 and p is not None and p < 0.05:
        out["state"] = "prolaz"
        out["text"] = "Forward test potvrđuje backtest (Ø > 0, p < 0,05). Rizik repa ostaje; bez automatskih naloga."
    elif out["mean_pct"] <= 0:
        out["state"] = "pad"
        out["text"] = f"Forward Ø ≤ 0 nakon {MIN_N} ciklusa: premija uživo ne postoji."
    else:
        out["state"] = "nejasno"
        out["text"] = "Ø > 0, ali još nije značajno; praćenje se nastavlja."
    return out


def run(client: httpx.Client | None = None, get: Any = None) -> dict[str, Any]:
    get = get or (lambda sid: fetch(sid, client))
    markets = []
    for sym, (pxid, ivid, name) in MARKETS.items():
        try:
            st = track(get(pxid), get(ivid))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            st = {"status": f"nedostupno: {exc}"[:120], "closed": []}
        markets.append({"symbol": sym, "name": name, "source": f"FRED {pxid} / {ivid}", **st})
    return {
        "round": 127,
        "rule": RULE,
        "forward_start": FORWARD_START,
        "criteria": f"prolaz: ≥ {MIN_N} ciklusa, Ø neto > 0, p < 0,05",
        "backtest": BACKTEST,
        "markets": markets,
        "summary": summary(markets),
        "put_summary": summary(markets, "put_net_pct"),
        "put_rule": "Krug 145: isti ciklusi, prodaje se samo ATM put (= pokriveni call). Backtest +0,66 % po ciklusu, "
        "Sharpe 0,20 vs 0,17 kupi-i-drži, najgori −21,7 %; to je uglavnom izloženost indeksu + premija.",
        "updated_at": datetime.now(UTC).isoformat(),
    }


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        if m.get("status") != "ok":
            continue
        sym, op = m["symbol"], m.get("open")
        if op:
            out.append(
                (
                    f"ivrp:in:{sym}:{op['start']}",
                    f"NEPOTVRĐENO · {sym}: prodaja 30-dnevnog straddlea",
                    f"{m['name']} {op['start']} zatvorio na {op['s0']:,.0f}, volatilnost {op['iv']:.1f}. Premija "
                    f"{op['premium_pct']:.1f} %; dobit ako je {op['end_due']} između {op['breakeven_low']:,.0f} i "
                    f"{op['breakeven_high']:,.0f}. Samo put (krug 145): premija {op['put_premium_pct']:.1f} %, "
                    f"dobit iznad {op['put_breakeven']:,.0f}. Papirnato, bez naloga. Rizik repa.",
                )
            )
        for c in m.get("closed", []):
            out.append(
                (
                    f"ivrp:close:{sym}:{c['start']}",
                    f"{sym} straddle zatvoren: {c['net_pct']:+.2f} % od nominala",
                    f"{c['start']} → {c['end']}: premija {c['premium_pct']:.1f} %, pomak {c['move_pct']:.1f} %. "
                    f"Samo put: {c.get('put_net_pct', 0):+.2f} %.",
                )
            )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "index_vrp.json"


def run_and_notify(db: Session) -> dict:
    data = run()
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1, default=str))
    msgs = messages(data)
    sent = 0
    for u in db.scalars(select(User)):
        for key, title, body in msgs:
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "messages": len(msgs), "sent": sent, "n": data["summary"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {
            "status": "čeka",
            "message": "Radnik još nije pokrenuo praćenje (svaki dan u 14:13 UTC).",
            "markets": [],
        }
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
