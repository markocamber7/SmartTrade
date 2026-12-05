"""Round 23: models publicly taught by ICT-style mentors, written as explicit, causal, testable rules.

These are *our* readings of publicly described concepts (ICT 2022 model, OTE, Judas swing, Power of 3 / AMD,
market-maker buy/sell model, TTrades-style CRT + CISD). They are hypotheses, not the mentors' exact private rules;
docs/EXPERIMENTS.md "Krug 23" holds the definitions. Every detector only uses bars closed at the decision bar.
"""

from __future__ import annotations

import numpy as np

from engine.data import Bars
from engine.strategies.context import Context
from engine.strategies.families import SESSIONS, LiquidityTracker, Setup, _bias_ok, _cisd_level


def _open_ny(b: Bars) -> np.ndarray:
    bar_h = (b.ct - b.t) / 3600.0
    return (b.ny_hour - bar_h) % 24


def _midnight_open(b: Bars) -> np.ndarray:
    """NY midnight opening price of the current trading day, available from the 00:00 NY bar on (NaN before)."""
    on = _open_ny(b)
    out = np.full(len(b), np.nan)
    cur, val = None, np.nan
    for i in range(len(b)):
        if b.day[i] != cur:
            cur, val = b.day[i], np.nan
        if np.isnan(val) and 0.0 <= on[i] < 12.0:
            val = b.o[i]
        out[i] = val
    return out


def _liquidity(ctx: Context, tf: str, kind: str):
    """Return (below(i), above(i)) liquidity getters known when bar i opens."""
    b = ctx.bars[tf]
    if kind == "asia":
        ah, al = ctx.session(tf, 19.0, 24.0, "ny")
        prev_hi = np.r_[np.nan, ah[:-1]]
        prev_lo = np.r_[np.nan, al[:-1]]
        return (lambda i: None if np.isnan(prev_lo[i]) else float(prev_lo[i])), (
            lambda i: None if np.isnan(prev_hi[i]) else float(prev_hi[i])
        )
    if kind == "pdhl":
        ph, pl = ctx.pdhl(tf)
        return (lambda i: None if np.isnan(pl[i]) else float(pl[i])), (
            lambda i: None if np.isnan(ph[i]) else float(ph[i])
        )
    if kind == "swing":
        tr = LiquidityTracker(b, ctx.swings(tf), 100)
        return tr.below, tr.above
    # higher-timeframe swing liquidity (e.g. "H1", "H4"), only HTF bars closed before bar i opened
    htr = LiquidityTracker(ctx.bars[kind], ctx.swings(kind), 120)
    hix = ctx.hidx(tf, kind)

    def get(i: int, d: int):
        h = int(hix[i - 1]) if i > 0 else -1
        if h < 0:
            return None
        return htr.below(h + 1) if d > 0 else htr.above(h + 1)

    return (lambda i: get(i, 1)), (lambda i: get(i, -1))


# ---------------------------------------------------------------- ICT 2022 model (+ OTE, + MMXM as variants)
def detect_ict2022(ctx: Context, p: dict) -> list[Setup]:
    """Liquidity sweep -> displacement that closes beyond the last confirmed opposite swing (MSS) and leaves an FVG
    -> limit entry in that FVG (proximal edge "fvg", consequent encroachment "ce") or at the OTE 70.5 % retracement
    of the displacement leg ("ote"). SL beyond the sweep extreme. ``target="origin"`` (MMXM approximation): target the
    origin of the run into the sweep (highest high / lowest low of the ``origin_bars`` before the sweep)."""
    tf, sess = p["tf"], SESSIONS[p["session"]]
    htf = p.get("htf", "none")
    window = int(p.get("window", 12))
    entry_mode = p.get("entry", "fvg")
    target_mode = p.get("target", "none")
    origin_bars = int(p.get("origin_bars", 48))
    b = ctx.bars[tf]
    bull, bear = ctx.fvgs(tf)
    book = ctx.swings(tf)
    below, above = _liquidity(ctx, tf, p.get("liq", "swing"))
    out: list[Setup] = []
    active: dict[int, dict] = {}
    used: set[tuple[int, int]] = set()
    for i in range(3, len(b)):
        for d in (1, -1):
            st = active.get(d)
            if st is not None and (b.day[i] != st["day"] or i - st["i"] > window):
                active.pop(d)
                st = None
            if st is not None:
                st["ext"] = min(st["ext"], b.l[i]) if d > 0 else max(st["ext"], b.h[i])
                if bull[i] if d > 0 else bear[i]:
                    st["fvg"] = i
                broke = b.c[i] > st["mss"] if d > 0 else b.c[i] < st["mss"]
                if broke and st["fvg"] is not None and sess(b, i) and _bias_ok(ctx, tf, htf, i, d):
                    key = (int(b.day[i]), d)
                    active.pop(d)
                    if key in used:
                        continue
                    j = st["fvg"]
                    if d > 0:
                        top, bot = b.l[j], b.h[j - 2]
                        leg_hi = float(b.h[st["i"] : i + 1].max())
                    else:
                        top, bot = b.l[j - 2], b.h[j]
                        leg_lo = float(b.l[st["i"] : i + 1].min())
                    if entry_mode == "fvg":
                        entry = top if d > 0 else bot
                    elif entry_mode == "ce":
                        entry = (top + bot) / 2
                    else:  # ote 70.5 %
                        entry = (
                            leg_hi - 0.705 * (leg_hi - st["ext"]) if d > 0 else leg_lo + 0.705 * (st["ext"] - leg_lo)
                        )
                    stop = st["ext"]
                    if (entry - stop) * d <= 0 or (b.c[i] - entry) * d < 0:
                        continue
                    hint = st["origin"] if target_mode == "origin" else None
                    used.add(key)
                    out.append(
                        Setup(
                            i,
                            d,
                            "limit",
                            float(entry),
                            float(stop),
                            target_hint=hint,
                            phases={"trigger": st["i"], "order_ready": i},
                            meta={"zone": [float(bot), float(top)], "zone_from": int(j - 2)},
                        )
                    )
            # new sweep
            lvl = below(i) if d > 0 else above(i)
            if lvl is None:
                continue
            if not (b.l[i] < lvl if d > 0 else b.h[i] > lvl):
                continue
            if d > 0:
                _, px = book.highs_known_at(i, 60)
            else:
                _, px = book.lows_known_at(i, 60)
            if len(px) == 0:
                continue
            lo0 = max(i - origin_bars, 0)
            origin = float(b.h[lo0:i].max()) if d > 0 else float(b.l[lo0:i].min())
            active[d] = {
                "i": i,
                "day": b.day[i],
                "ext": float(b.l[i] if d > 0 else b.h[i]),
                "mss": float(px[-1]),
                "fvg": None,
                "origin": origin,
            }
    return out


# ---------------------------------------------------------------- Judas swing / Power of 3 (AMD)
def detect_judas(ctx: Context, p: dict) -> list[Setup]:
    """Accumulation = Asia range (19-24 NY). Manipulation = in the window price takes the Asia high (low) and trades
    above (below) the NY midnight open. Distribution = first bar that closes back below (above) the midnight open ->
    market entry the other way, SL at the manipulation extreme. ``bias``: "none"; "D" = only with the daily trend;
    "pd" = only in the direction of the previous day's close vs its midpoint. ``target="pdhl"`` (Power of 3):
    target the previous day's low/high (needs exit "range")."""
    tf = p["tf"]
    win = {"london": (2.0, 5.0), "ny_am": (7.0, 11.0), "both": (2.0, 11.0)}[p["window"]]
    bias = p.get("bias", "none")
    b = ctx.bars[tf]
    ah, al = ctx.session(tf, 19.0, 24.0, "ny")
    mo = _midnight_open(b)
    on = _open_ny(b)
    ph, pl = ctx.pdhl(tf)
    pdb = None
    if bias == "pd":
        d_ = ctx.bars["D"]
        k = ctx.hidx(tf, "D")
        mid_prev = (d_.h + d_.l) / 2
        dirs = np.where(d_.c >= mid_prev, 1, -1)
        pdb = np.where(k >= 0, dirs[np.clip(k, 0, len(d_) - 1)], 0)
    out: list[Setup] = []
    cur = None
    hi_run = lo_run = 0.0
    took_hi = took_lo = done = False
    for i in range(1, len(b)):
        if b.day[i] != cur:
            cur, hi_run, lo_run, took_hi, took_lo, done = b.day[i], -np.inf, np.inf, False, False, False
        if not (win[0] <= on[i] < win[1]) or np.isnan(ah[i]) or np.isnan(mo[i]):
            continue
        hi_run, lo_run = max(hi_run, b.h[i]), min(lo_run, b.l[i])
        took_hi = took_hi or (b.h[i] > ah[i] and hi_run > mo[i])
        took_lo = took_lo or (b.l[i] < al[i] and lo_run < mo[i])
        if done:
            continue
        for d, took, ext in ((-1, took_hi, hi_run), (1, took_lo, lo_run)):
            if not took:
                continue
            back = b.c[i] < mo[i] if d < 0 else b.c[i] > mo[i]
            if not back:
                continue
            if bias == "D" and not _bias_ok(ctx, tf, "D", i, d):
                continue
            if pdb is not None and pdb[i] != d:
                continue
            hint = None
            if p.get("target") == "pdhl":
                hint = float(pl[i]) if d < 0 else float(ph[i])
                if np.isnan(hint):
                    continue
            out.append(Setup(i, d, "market", float(b.c[i]), float(ext), target_hint=hint, phases={"order_ready": i}))
            done = True
            break
    return out


# ---------------------------------------------------------------- TTrades-style CRT + LTF CISD (fractal model)
def detect_crt_cisd(ctx: Context, p: dict) -> list[Setup]:
    """While HTF candle C2 forms: it trades through C1's high (low), price is back inside C1, and the LTF prints a
    CISD (close beyond the open of the latest opposite run) -> market entry toward C1's other side (target_hint),
    SL at C2's extreme so far. One trade per C2 per direction."""
    tf, htf_c, sess = p["tf"], p["htf_c"], SESSIONS[p.get("session", "all")]
    b, hb = ctx.bars[tf], ctx.bars[htf_c]
    hidx = ctx.hidx(tf, htf_c)
    out: list[Setup] = []
    cur_k, run_hi, run_lo = -2, -np.inf, np.inf
    used: set[tuple[int, int]] = set()
    for i in range(2, len(b)):
        k = int(hidx[i - 1]) if i > 0 else -1  # last HTF bar closed before this LTF bar opened = C1
        if k < 0:
            continue
        if k != cur_k:
            cur_k, run_hi, run_lo = k, -np.inf, np.inf
        run_hi, run_lo = max(run_hi, b.h[i]), min(run_lo, b.l[i])
        if not sess(b, i):
            continue
        c1h, c1l = hb.h[k], hb.l[k]
        if not (c1l < b.c[i] < c1h):
            continue
        for d in (-1, 1):
            if (k, d) in used:
                continue
            if d < 0 and run_hi > c1h:
                lvl = _cisd_level(b, i - 1, -1)  # latest bullish run before this bar
                if lvl is not None and b.c[i] < lvl <= b.c[i - 1]:
                    used.add((k, d))
                    out.append(
                        Setup(
                            i,
                            -1,
                            "market",
                            float(b.c[i]),
                            float(run_hi),
                            target_hint=float(c1l),
                            phases={"trigger": i, "order_ready": i},
                        )
                    )
            elif d > 0 and run_lo < c1l:
                lvl = _cisd_level(b, i - 1, 1)
                if lvl is not None and b.c[i] > lvl >= b.c[i - 1]:
                    used.add((k, d))
                    out.append(
                        Setup(
                            i,
                            1,
                            "market",
                            float(b.c[i]),
                            float(run_lo),
                            target_hint=float(c1h),
                            phases={"trigger": i, "order_ready": i},
                        )
                    )
    return out


# ---------------------------------------------------------------- classic indicator strategies (from non-ICT videos)
def _rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    au, ad = np.full(len(c), np.nan), np.full(len(c), np.nan)
    if len(c) <= n:
        return au
    au[n], ad[n] = up[1 : n + 1].mean(), dn[1 : n + 1].mean()
    for i in range(n + 1, len(c)):  # Wilder smoothing (causal)
        au[i] = (au[i - 1] * (n - 1) + up[i]) / n
        ad[i] = (ad[i - 1] * (n - 1) + dn[i]) / n
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = au / ad
    return np.where(ad == 0, 100.0, 100 - 100 / (1 + rs))


def _ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty(len(x))
    a = 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def detect_rsi_rev(ctx: Context, p: dict) -> list[Setup]:
    """RSI(14) crosses back above `lo` (below `hi`) after being oversold (overbought) -> long (short) at close;
    optional SMA200 trend filter; SL 1.5 x ATR."""
    tf, lo, hi = p["tf"], float(p.get("lo", 30)), float(p.get("hi", 70))
    b = ctx.bars[tf]
    r = ctx.cached(("rsi", tf, 14), lambda: _rsi(b.c, 14))
    a = ctx.atr(tf)
    m = ctx.sma(tf, 200)
    trend = p.get("trend", "none")
    out = []
    for i in range(201, len(b)):
        if np.isnan(r[i]) or np.isnan(r[i - 1]) or np.isnan(a[i]):
            continue
        for d, cond in ((1, r[i - 1] < lo <= r[i]), (-1, r[i - 1] > hi >= r[i])):
            if not cond:
                continue
            if trend == "sma200" and (np.isnan(m[i]) or (b.c[i] - m[i]) * d <= 0):
                continue
            out.append(Setup(i, d, "market", float(b.c[i]), float(b.c[i] - d * 1.5 * a[i]), phases={"order_ready": i}))
    return out


def detect_macd_cross(ctx: Context, p: dict) -> list[Setup]:
    """MACD(12,26) crosses its 9-EMA signal line -> market entry; ``zero=True``: longs only above the zero line and
    shorts only below it (with momentum). SL 2 x ATR."""
    tf = p["tf"]
    b = ctx.bars[tf]

    def build():
        macd = _ema(b.c, 12) - _ema(b.c, 26)
        return macd, _ema(macd, 9)

    macd, sig = ctx.cached(("macd", tf), build)
    a = ctx.atr(tf)
    out = []
    for i in range(35, len(b)):
        if np.isnan(a[i]):
            continue
        up = macd[i] > sig[i] and macd[i - 1] <= sig[i - 1]
        dn = macd[i] < sig[i] and macd[i - 1] >= sig[i - 1]
        for d, cond in ((1, up), (-1, dn)):
            if not cond or (p.get("zero") and macd[i] * d <= 0):
                continue
            out.append(Setup(i, d, "market", float(b.c[i]), float(b.c[i] - d * 2 * a[i]), phases={"order_ready": i}))
    return out
