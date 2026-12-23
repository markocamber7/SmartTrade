"""Krug 52: pravila botova iz github.com/freqtrade/freqtrade-strategies, ručno prepisana.

Tuđi kod se ne izvršava: indikatori i uvjeti ulaza/izlaza prepisani su iz izvornih datoteka
(commit od 5. 12. 2026.) u ovaj modul. Indikatori dolaze iz TA-Lib (iste funkcije koje strategije
zovu kroz ``talib.abstract``), a qtpylib pomoćne funkcije prepisane su ispod.

Simulacija prati semantiku freqtrade backtesta: signal na zatvaranju → ulaz na otvaranju sljedeće
svijeće; ``minimal_roi`` tablica, ``stoploss`` (SL prvi ako su oba u istoj svijeći), trailing stop
gdje je uključen, izlazni signal (otvaranje sljedeće svijeće), ``exit_profit_only``. Samo long,
jedna pozicija po paru. Trošak: 0,1 % provizija + 0,02 % slippage po strani.

Pokretanje (TA-Lib mora biti instaliran): ``PYTHONPATH=. python -m lab.freqtrade52``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).parent / "output" / "freqtrade52"
M1_DIR = Path(__file__).parent / "output" / "orderflow44"
PAIRS = ["BTCUSDT", "ETHUSDT"]
START = pd.Timestamp("2023-02-01")
END = pd.Timestamp("2026-12-01")
MID = START + (END - START) / 2
SIDE_COST = 0.001 + 0.0002


def _ta() -> Any:
    import talib  # type: ignore[import-not-found]

    return talib


# ---------------------------------------------------------------- qtpylib prijepisi
def crossed_above(a: pd.Series, b: pd.Series | float) -> pd.Series:
    bb = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a > bb) & (a.shift(1) <= bb.shift(1))


def crossed_below(a: pd.Series, b: pd.Series | float) -> pd.Series:
    bb = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a < bb) & (a.shift(1) >= bb.shift(1))


def typical(df: pd.DataFrame) -> pd.Series:
    return (df["high"] + df["low"] + df["close"]) / 3


def bbands(s: pd.Series, window: int, stds: float) -> tuple[pd.Series, pd.Series, pd.Series]:
    """qtpylib.bollinger_bands: rolling mean ± stds × rolling std (min_periods=1, ddof=1)."""
    mid = s.rolling(window, min_periods=1).mean()
    sd = s.rolling(window, min_periods=1).std()
    return mid - sd * stds, mid, mid + sd * stds


def heikinashi(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    ha_close = ((df["open"] + df["high"] + df["low"] + df["close"]) / 4).to_numpy()
    o = df["open"].to_numpy()
    c = df["close"].to_numpy()
    ha_open = np.empty(len(df))
    ha_open[0] = (o[0] + c[0]) / 2
    for i in range(1, len(df)):
        ha_open[i] = (ha_open[i - 1] + ha_close[i - 1]) / 2
    return pd.Series(ha_open, index=df.index), pd.Series(ha_close, index=df.index)


def binhv45_lower(close: pd.Series, window: int) -> tuple[pd.Series, pd.Series]:
    """Vlastita bollinger_bands funkcija iz BinHV45 (pandas std, ddof=1)."""
    mid = close.rolling(window).mean()
    sd = close.rolling(window).std()
    return mid, mid - sd * 2


# ---------------------------------------------------------------- strategije
@dataclass
class Strat:
    name: str
    tf: str
    roi: dict[int, float]
    sl: float
    rules: Callable[[pd.DataFrame], tuple[pd.Series, pd.Series]]
    exit_profit_only: bool = False
    trailing: dict[str, float | bool] | None = None
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _macd(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    m, s, _ = _ta().MACD(df["close"], 12, 26, 9)
    return m, s


def _adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return _ta().ADX(df["high"], df["low"], df["close"], timeperiod=n)


def _stochf(df: pd.DataFrame, k: int = 5, d: int = 3) -> tuple[pd.Series, pd.Series]:
    fk, fd = _ta().STOCHF(df["high"], df["low"], df["close"], fastk_period=k, fastd_period=d, fastd_matype=0)
    return fk, fd


def adx_smas(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    adx = _adx(df)
    short, long = t.SMA(df["close"], 3), t.SMA(df["close"], 6)
    return (adx > 25) & crossed_above(short, long), (adx < 25) & crossed_above(long, short)


def bband_rsi(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    rsi = _ta().RSI(df["close"], 14)
    lower, _, _ = bbands(typical(df), 20, 2)
    return (rsi < 30) & (df["close"] < lower), rsi > 70


def awesome_macd(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    macd, _ = _macd(df)
    med = (df["high"] + df["low"]) / 2
    ao = med.rolling(5).mean() - med.rolling(34).mean()
    return (
        (macd > 0) & (ao > 0) & (ao.shift() < 0),
        (macd < 0) & (ao < 0) & (ao.shift() > 0),
    )


def adx_momentum(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    adx = _adx(df)
    pdi = t.PLUS_DI(df["high"], df["low"], df["close"], timeperiod=25)
    mdi = t.MINUS_DI(df["high"], df["low"], df["close"], timeperiod=25)
    mom = t.MOM(df["close"], 14)
    return (
        (adx > 25) & (mom > 0) & (pdi > 25) & (pdi > mdi),
        (adx > 25) & (mom < 0) & (mdi > 25) & (pdi < mdi),
    )


def bin_hv45(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    c = df["close"]
    lower, mid, _ = bbands(c, 40, 2)
    bbdelta = (mid - lower).abs()
    closedelta = (c - c.shift()).abs()
    tail = (c - df["low"]).abs()
    entry = (
        lower.shift().gt(0)
        & bbdelta.gt(c * 7 / 1000)
        & closedelta.gt(c * 17 / 1000)
        & tail.lt(bbdelta * 25 / 1000)
        & c.lt(lower.shift())
        & c.le(c.shift())
    )
    return entry, pd.Series(False, index=df.index)


def scalp(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    ema_high, ema_low = t.EMA(df["high"], 5), t.EMA(df["low"], 5)
    fk, fd = _stochf(df)
    adx = _adx(df)
    entry = (df["open"] < ema_low) & (adx > 30) & (fk < 30) & (fd < 30) & crossed_above(fk, fd)
    ex = (df["open"] >= ema_high) | crossed_above(fk, 70) | crossed_above(fd, 70)
    return entry, ex


def smooth_scalp(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    ema_high, ema_low = t.EMA(df["high"], 5), t.EMA(df["low"], 5)
    fk, fd = _stochf(df)
    adx = _adx(df)
    mfi = t.MFI(df["high"], df["low"], df["close"], df["volume"], 14)
    cci = t.CCI(df["high"], df["low"], df["close"], 14)  # druga dodjela u izvoru: ta.CCI(dataframe) → 14
    entry = (
        (df["open"] < ema_low) & (adx > 30) & (mfi < 30) & (fk < 30) & (fd < 30) & crossed_above(fk, fd) & (cci < -150)
    )
    ex = ((df["open"] >= ema_high) | crossed_above(fk, 70) | crossed_above(fd, 70)) & (cci > 150)
    return entry, ex


def cofibit(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    ema_high, ema_low = t.EMA(df["high"], 5), t.EMA(df["low"], 5)
    fk, fd = _stochf(df)
    adx = _adx(df)
    entry = (df["open"] < ema_low) & crossed_above(fk, fd) & (fk < 25) & (fd < 25) & (adx > 25)
    ex = (df["open"] >= ema_high) | crossed_above(fk, 75) | crossed_above(fd, 75)
    return entry, ex


def combined_binh_cluc(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    c = df["close"]
    mid, lower = binhv45_lower(c, 40)
    bbdelta = (mid - lower).abs()
    closedelta = (c - c.shift()).abs()
    tail = (c - df["low"]).abs()
    bb_l, bb_m, _ = bbands(typical(df), 20, 2)
    ema_slow = _ta().EMA(c, 50)
    volmean = df["volume"].rolling(30).mean()
    binh = (
        lower.shift().gt(0)
        & bbdelta.gt(c * 0.008)
        & closedelta.gt(c * 0.0175)
        & tail.lt(bbdelta * 0.25)
        & c.lt(lower.shift())
        & c.le(c.shift())
    )
    cluc = (c < ema_slow) & (c < 0.985 * bb_l) & (df["volume"] < volmean.shift() * 20)
    return binh | cluc, c > bb_m


def clucmay(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    c = df["close"]
    bb_l, bb_m, _ = bbands(typical(df), 20, 2)
    ema = _ta().EMA(c, 50)  # stupac se zove ema100, ali je timeperiod=50
    entry = (c < ema) & (c < 0.985 * bb_l) & (df["volume"] < df["volume"].rolling(30).mean().shift() * 20)
    return entry, c > bb_m


def simple(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    macd, sig = _macd(df)
    rsi = _ta().RSI(df["close"], 7)
    _, _, upper = bbands(df["close"], 12, 2)
    entry = (macd > 0) & (macd > sig) & (upper > upper.shift()) & (rsi > 70)
    return entry, rsi > 80


def macd_crossed(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    macd, sig = _macd(df)
    cci = _ta().CCI(df["high"], df["low"], df["close"], 14)
    return crossed_above(macd, sig) & (cci <= -50), crossed_below(macd, sig) & (cci >= 100)


def quickie(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    tema = t.TEMA(df["close"], 9)
    sma200 = t.SMA(df["close"], 200)
    adx = _adx(df)
    _, mid, _ = bbands(df["close"], 20, 2)
    entry = (adx > 30) & (tema < mid) & (tema > tema.shift()) & (sma200 > df["close"])
    ex = (adx > 70) & (tema > mid) & (tema < tema.shift())
    return entry, ex


def average(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    s, lg = t.EMA(df["close"], 8), t.EMA(df["close"], 21)
    return crossed_above(s, lg), crossed_above(lg, s)


def rockwell(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    macd, sig = _macd(df)
    return (macd > 0) & (macd > sig), macd < sig


def cmc_winner(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    cci = t.CCI(df["high"], df["low"], df["close"], 14)
    mfi = t.MFI(df["high"], df["low"], df["close"], df["volume"], 14)
    cmo = t.CMO(df["close"], 14)
    entry = (cci.shift() < -100) & (mfi.shift() < 20) & (cmo.shift() < -50)
    ex = (cci.shift() > 100) & (mfi.shift() > 80) & (cmo.shift() > 50)
    return entry, ex


def strategy001(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    e20, e50, e100 = t.EMA(df["close"], 20), t.EMA(df["close"], 50), t.EMA(df["close"], 100)
    ha_o, ha_c = heikinashi(df)
    entry = crossed_above(e20, e50) & (ha_c > e20) & (ha_o < ha_c)
    ex = crossed_above(e50, e100) & (ha_c < e20) & (ha_o > ha_c)
    return entry, ex


def strategy002(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    slowk, _ = t.STOCH(df["high"], df["low"], df["close"])
    rsi = t.RSI(df["close"], 14)
    x = 0.1 * (rsi - 50)
    fisher = (np.exp(2 * x) - 1) / (np.exp(2 * x) + 1)
    lower, _, _ = bbands(typical(df), 20, 2)
    sar = t.SAR(df["high"], df["low"])
    hammer = t.CDLHAMMER(df["open"], df["high"], df["low"], df["close"])
    entry = (rsi < 30) & (slowk < 20) & (lower > df["close"]) & (hammer == 100)
    return entry, (sar > df["close"]) & (fisher > 0.3)


def hlhb(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    hl2 = (df["close"] + df["open"]) / 2
    rsi = t.RSI(hl2, 10)
    e5, e10 = t.EMA(df["close"], 5), t.EMA(df["close"], 10)
    adx = _adx(df)
    entry = crossed_above(rsi, 50) & crossed_above(e5, e10) & (adx > 25)
    ex = crossed_below(rsi, 50) & crossed_below(e5, e10) & (adx > 25)
    return entry, ex


def universal_macd(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    t = _ta()
    u = t.EMA(df["close"], 12) / t.EMA(df["close"], 26) - 1
    # sell min (−0,00707) > sell max (−0,02323): between() je uvijek False, kao i u izvoru
    return u.between(-0.01416, -0.01176), u.between(-0.00707, -0.02323)


R5 = {60: 0.01, 30: 0.03, 20: 0.04, 0: 0.05}
STRATS = [
    Strat("ADXMomentum", "1h", {0: 0.01}, -0.25, adx_momentum),
    Strat("AdxSmas", "1h", {0: 0.1}, -0.25, adx_smas),
    Strat("ASDTSRockwellTrading", "5m", R5, -0.3, rockwell),
    Strat("AverageStrategy", "4h", {0: 0.5}, -0.2, average),
    Strat("AwesomeMacd", "1h", {0: 0.1}, -0.25, awesome_macd),
    Strat("BbandRsi", "1h", {0: 0.1}, -0.25, bband_rsi),
    Strat("BinHV45", "1m", {0: 0.0125}, -0.05, bin_hv45),
    Strat("ClucMay72018", "5m", {0: 0.01}, -0.05, clucmay),
    Strat("CMCWinner", "15m", {40: 0.0, 30: 0.02, 20: 0.03, 0: 0.05}, -0.05, cmc_winner),
    Strat("CofiBitStrategy", "5m", {40: 0.05, 30: 0.06, 20: 0.07, 0: 0.10}, -0.25, cofibit),
    Strat("CombinedBinHAndCluc", "5m", {0: 0.05}, -0.05, combined_binh_cluc, exit_profit_only=True),
    Strat("MACDStrategy_crossed", "5m", R5, -0.3, macd_crossed),
    Strat("Quickie", "5m", {100: 0.01, 30: 0.03, 15: 0.06, 10: 0.15}, -0.25, quickie),
    Strat("Scalp", "1m", {0: 0.01}, -0.04, scalp),
    Strat("Simple", "5m", {0: 0.01}, -0.25, simple),
    Strat("SmoothScalp", "1m", {0: 0.01}, -0.5, smooth_scalp),
    Strat("Strategy001", "5m", R5, -0.10, strategy001, exit_profit_only=True),
    Strat("Strategy002", "5m", R5, -0.10, strategy002, exit_profit_only=True),
    Strat(
        "hlhb",
        "4h",
        {0: 0.6225, 703: 0.2187, 2849: 0.0363, 5520: 0},
        -0.3211,
        hlhb,
        trailing={"positive": 0.0117, "offset": 0.0186, "only_offset": True},
    ),
    Strat("UniversalMACD", "5m", {0: 0.213, 27: 0.099, 60: 0.03, 164: 0}, -0.318, universal_macd),
]
SKIPPED = {
    "Low_BB": "izlaz `dataframe.loc[(), 'exit_long'] = 1` je nejasan (izlaz na svakoj svijeći?)",
    "Strategy003/004": "uvjeti ulaza OR/AND u izvoru bez jednoznačnih zagrada nakon prijepisa — nije prepisano",
    "Strategy005, Supertrend, MultiMa, SwingHighToSky, GodStra, Heracles, Diamond, PowerTower, Bandtastic, "
    "TrendRider, mabStra, EMASkipPump, MultiRSI, BinHV27, TDSequential, Reinforced*, CCIStrategy, "
    "CustomStoploss*, BreakEven, FixedRiskRewardLoss, HourBased, Informative/multi_tf, PatternRecognition, "
    "TWAP, AlmgrenChriss, futures/, lookahead_bias/": "hyperopt kategorije, informativni TF, custom_* "
    "funkcije ili demo primjeri — nije prepisano u ovom krugu",
}


# ---------------------------------------------------------------- podaci i simulacija
TF_RULE = {"1m": "1min", "5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h"}


def load_m1(sym: str) -> pd.DataFrame:
    parts = [pd.read_pickle(f) for f in sorted(M1_DIR.glob(f"{sym}_M1_*.pkl"))]
    df = pd.concat(parts).sort_index()
    df = df[~df.index.duplicated()]
    if df.index.tz is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    return df[["open", "high", "low", "close", "volume"]]


def resample(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    if tf == "1m":
        return m1
    g = m1.resample(TF_RULE[tf], label="left", closed="left")
    out = pd.DataFrame(
        {
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "volume": g["volume"].sum(),
        }
    )
    return out.dropna()


def roi_at(roi: dict[int, float], minutes: float) -> float | None:
    keys = [k for k in roi if k <= minutes]
    return roi[max(keys)] if keys else None


def net(entry: float, exit_: float) -> float:
    return exit_ * (1 - SIDE_COST) / (entry * (1 + SIDE_COST)) - 1


def simulate(df: pd.DataFrame, st: Strat, enter: np.ndarray, exit_sig: np.ndarray) -> list[dict[str, Any]]:
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    ts = df.index
    tf_min = (ts[1] - ts[0]).total_seconds() / 60
    minutes = ((ts - ts[0]).total_seconds() / 60).to_numpy()
    sig_idx = np.flatnonzero(enter[:-1])
    start_i = int(np.searchsorted(ts, START))
    end_i = int(np.searchsorted(ts, END))
    rows: list[dict[str, Any]] = []
    i = start_i
    up = (1 + SIDE_COST) / (1 - SIDE_COST)
    while True:
        k = int(np.searchsorted(sig_idx, i - 1))
        if k >= len(sig_idx):
            break
        s = int(sig_idx[k])
        j = s + 1
        if j >= end_i:
            break
        entry = o[j]
        stop = entry * (1 + st.sl)
        hi_max = entry
        exit_px = None
        reason = ""
        m = j
        while m < len(o):
            if m > j and exit_sig[m - 1] and (not st.exit_profit_only or net(entry, c[m - 1]) > 0):
                exit_px, reason = o[m], "signal"
                break
            if st.trailing is not None:
                pos, off = float(st.trailing["positive"]), float(st.trailing["offset"])
                if hi_max / entry - 1 >= off or not st.trailing["only_offset"]:
                    stop = max(stop, hi_max * (1 - pos))
            if lo[m] <= stop:
                exit_px, reason = min(o[m], stop), "stop"
                break
            r = roi_at(st.roi, minutes[m] - minutes[j])
            if r is not None:
                target = entry * (1 + r) * up
                if h[m] >= target:
                    exit_px, reason = (max(o[m], target) if m > j else target), "roi"
                    break
            hi_max = max(hi_max, h[m])
            m += 1
        if exit_px is None:
            break
        rows.append(
            {
                "t": ts[j],
                "ret": net(entry, float(exit_px)),
                "reason": reason,
                "bars": m - j,
                "minutes": (m - j + 1) * tf_min,
            }
        )
        i = m + 1
    return rows


def evaluate(trades: pd.DataFrame, alpha: float) -> dict[str, Any]:
    if trades.empty:
        return {"n": 0, "pass": False}
    r = trades["ret"].to_numpy()
    h1 = trades[trades["t"] < MID]["ret"]
    h2 = trades[trades["t"] >= MID]["ret"]
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    pf = float(wins / losses) if losses > 0 else float("inf")
    no_top5 = float(np.sort(r)[:-5].mean()) if len(r) > 5 else float("nan")
    p = float(p_value_positive_mean(r))
    months = (END - START).days / 30.44
    res = {
        "n": int(len(r)),
        "per_month": round(len(r) / months, 1),
        "mean_pct": round(float(r.mean()) * 100, 4),
        "win": round(float((r > 0).mean()) * 100, 1),
        "pf": round(pf, 2),
        "p": round(p, 5),
        "h1_pct": round(float(h1.mean()) * 100, 4) if len(h1) else None,
        "h2_pct": round(float(h2.mean()) * 100, 4) if len(h2) else None,
        "no_top5_pct": round(no_top5 * 100, 4),
        "compound_pct": round(float(np.prod(1 + r) - 1) * 100, 1),
        "exits": trades["reason"].value_counts().to_dict(),
    }
    res["pass"] = bool(
        res["n"] >= 100
        and r.mean() > 0
        and p < alpha
        and len(h1)
        and h1.mean() > 0
        and len(h2)
        and h2.mean() > 0
        and no_top5 > 0
    )
    res["bug_check"] = bool(r.mean() > 0 and (pf > 2 or res["win"] > 70))
    return res


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    data = {s: load_m1(s) for s in PAIRS}
    alpha = 0.05 / len(STRATS)
    report: dict[str, Any] = {"alpha": alpha, "K": len(STRATS), "skipped": SKIPPED, "strategies": {}}
    for st in STRATS:
        per_pair = []
        for sym, m1 in data.items():
            df = resample(m1, st.tf)
            df = df[df.index < END + pd.Timedelta(days=30)]
            ent, ex = st.rules(df)
            rows = simulate(df, st, ent.fillna(False).to_numpy(bool), ex.fillna(False).to_numpy(bool))
            for r in rows:
                r["pair"] = sym
            per_pair.extend(rows)
        tr = pd.DataFrame(per_pair).sort_values("t") if per_pair else pd.DataFrame(columns=["t", "ret", "reason"])
        res = evaluate(tr, alpha)
        res["tf"] = st.tf
        res["by_pair"] = {
            sym: round(float(tr[tr["pair"] == sym]["ret"].mean()) * 100, 4)
            for sym in PAIRS
            if not tr.empty and (tr["pair"] == sym).any()
        }
        report["strategies"][st.name] = res
        print(st.name, json.dumps({k: v for k, v in res.items() if k != "exits"}), flush=True)
    report["passed"] = [k for k, v in report["strategies"].items() if v.get("pass")]
    (OUT / "report.json").write_text(json.dumps(report, indent=2, default=str))
    return report


if __name__ == "__main__":
    run()
