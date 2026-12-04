"""Strategy families. Each ``detect_*`` returns setups known at bar close (causal); exits are applied later.

ICT/SMC ideas are implemented as *hypotheses* with explicit, testable definitions (docs/EXPERIMENTS.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from engine.data import Bars
from engine.strategies.context import Context


@dataclass
class Setup:
    i: int  # decision bar (LTF index)
    direction: int
    entry_type: str
    entry: float
    stop: float
    target_hint: float | None = None  # family-specific natural target (CRT range, BB mid)
    phases: dict[str, int] = field(default_factory=dict)  # phase name -> bar index (for live phase alerts)
    meta: dict = field(default_factory=dict)


SESSIONS = {
    "zg": lambda b, i: 9.0 <= b.zg_hour[i] < 16.0,  # user's assumption: entries 09:00-16:00 Zagreb
    "zg_am": lambda b, i: 9.0 <= b.zg_hour[i] < 12.0,  # London morning only
    "zg_ny": lambda b, i: 14.0 <= b.zg_hour[i] < 17.0,  # London/New York overlap
    "london": lambda b, i: 2.0 <= b.ny_hour[i] < 5.0,  # ICT London killzone (NY time)
    "ny_am": lambda b, i: 7.0 <= b.ny_hour[i] < 11.0,
    "sb_am": lambda b, i: 10.0 < b.ny_hour[i] <= 11.0,  # Silver Bullet 10-11 NY (decision at bar close)
    "sb_all": lambda b, i: (
        (3.0 < b.ny_hour[i] <= 4.0) or (10.0 < b.ny_hour[i] <= 11.0) or (14.0 < b.ny_hour[i] <= 15.0)
    ),
    "all": lambda b, i: not (15.5 <= b.ny_hour[i] < 17.0),  # skip the last 90 min of the trading day
}


def _bias_ok(ctx: Context, tf: str, htf: str | None, i: int, d: int) -> bool:
    if not htf or htf == "none":
        return True
    return int(ctx.bias(tf, htf)[i]) == d


# ---------------------------------------------------------------- FVG in HTF trend (F1)
def detect_fvg_trend(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    bull, bear = ctx.fvgs(tf)
    a = ctx.atr(tf)
    min_zone = p.get("min_zone", 0.0)
    out = []
    for ii in np.flatnonzero(bull | bear):
        i = int(ii)
        d = 1 if bull[i] else -1
        if not sess(b, i) or not _bias_ok(ctx, tf, htf, i, d) or np.isnan(a[i]):
            continue
        if d > 0:
            top, bot = b.l[i], b.h[i - 2]
            stop = min(b.l[i - 2], b.l[i - 1])
            entry = top
        else:
            top, bot = b.l[i - 2], b.h[i]
            stop = max(b.h[i - 2], b.h[i - 1])
            entry = bot
        if top - bot < min_zone * a[i]:
            continue
        out.append(
            Setup(
                i,
                d,
                "limit",
                entry,
                stop,
                phases={"order_ready": i},
                meta={"zone": [float(bot), float(top)], "zone_from": int(i - 2)},
            )
        )
    return out


# ---------------------------------------------------------------- liquidity sweep + CISD machinery
def _cisd_level(b: Bars, i: int, d: int, max_back: int = 12) -> float | None:
    """Open of the first candle of the latest run of opposite candles ending at/before i."""
    j = i
    lo = max(i - max_back, 0)

    def opp(k: int) -> bool:
        return b.c[k] < b.o[k] if d > 0 else b.c[k] > b.o[k]

    while j >= lo and not opp(j):
        j -= 1
    if j < lo:
        return None
    while j - 1 >= lo and opp(j - 1):
        j -= 1
    return float(b.o[j])


def _sweep_then_cisd(
    ctx: Context,
    tf: str,
    levels_below,
    levels_above,
    allowed,
    d_filter,
    window: int = 6,
    once_per_day: bool = False,
    extra_ok=None,
    state_out: dict | None = None,
) -> list[Setup]:
    """Generic: liquidity level taken (wick through), then CISD close within ``window`` bars -> market entry.

    ``levels_below(i)`` / ``levels_above(i)`` return the liquidity level relevant at bar i (or None).
    """
    b = ctx.bars[tf]
    out: list[Setup] = []
    active: dict[int, dict] = {}
    used_day: set[tuple[int, int]] = set()
    for i in range(2, len(b)):
        # progress active sweeps
        for d in (1, -1):
            st = active.get(d)
            if st is None:
                continue
            if b.day[i] != st["day"] or i - st["i"] > window:
                active.pop(d)
                continue
            st["ext"] = min(st["ext"], b.l[i]) if d > 0 else max(st["ext"], b.h[i])
            crossed = b.c[i] > st["cisd"] if d > 0 else b.c[i] < st["cisd"]
            if crossed:
                active.pop(d)
                if allowed(i) and d_filter(i, d) and (extra_ok is None or extra_ok(i, d, st)):
                    phases = {"trigger": st["i"], "order_ready": i}
                    if "zone_i" in st:
                        phases = {"zone_touched": st["zone_i"], **phases}
                    out.append(
                        Setup(
                            i,
                            d,
                            "market",
                            float(b.c[i]),
                            float(st["ext"]),
                            phases=phases,
                            meta={"swept": st["level"], "cisd": st["cisd"], "zone": st.get("zone")},
                        )
                    )
        # new sweeps
        for d, getter in ((1, levels_below), (-1, levels_above)):
            if d in active:
                continue
            lvl = getter(i)
            if lvl is None or np.isnan(lvl):
                continue
            took = b.l[i] < lvl if d > 0 else b.h[i] > lvl
            if not took:
                continue
            if once_per_day:
                key = (int(b.day[i]), d)
                if key in used_day:
                    continue
                used_day.add(key)
            cisd = _cisd_level(b, i, d)
            if cisd is None:
                continue
            st = {"i": i, "day": b.day[i], "level": float(lvl), "cisd": cisd, "ext": b.l[i] if d > 0 else b.h[i]}
            if extra_ok is not None and hasattr(extra_ok, "on_sweep") and not extra_ok.on_sweep(i, d, st):
                continue
            active[d] = st
            # CISD may happen on the sweep bar itself
            crossed = b.c[i] > cisd if d > 0 else b.c[i] < cisd
            if crossed:
                active.pop(d)
                if allowed(i) and d_filter(i, d) and (extra_ok is None or extra_ok(i, d, st)):
                    phases = {"trigger": i, "order_ready": i}
                    if "zone_i" in st:
                        phases = {"zone_touched": st["zone_i"], **phases}
                    out.append(
                        Setup(
                            i,
                            d,
                            "market",
                            float(b.c[i]),
                            float(st["ext"]),
                            phases=phases,
                            meta={"swept": st["level"], "cisd": cisd, "zone": st.get("zone")},
                        )
                    )
    if state_out is not None:
        state_out["active"] = {d: dict(st) for d, st in active.items()}
    return out


def _entry_mode(setups: list[Setup], p: dict) -> list[Setup]:
    """Round 3: optionally enter with a limit order at the CISD level instead of at market (cheaper execution)."""
    if p.get("entry", "market") != "limit":
        return setups
    out = []
    for st in setups:
        lvl = float(st.meta["cisd"])
        if (lvl - st.stop) * st.direction <= 0:
            continue
        st.entry_type, st.entry = "limit", lvl
        out.append(st)
    return out


class LiquidityTracker:
    """Incrementally tracks unswept confirmed swing lows/highs (O(n) overall, causal).

    ``below(i)`` returns the highest unswept swing low known at the close of bar i-1 (the liquidity resting below
    price when bar i opens); ``above(i)`` the lowest unswept swing high.
    """

    def __init__(self, b: Bars, book, lookback: int = 100) -> None:
        self.b, self.book, self.lookback = b, book, lookback
        self.k = book.k
        self.lows: list[tuple[int, float]] = []
        self.highs: list[tuple[int, float]] = []
        self.done = -1  # last bar processed
        self.pl = 0
        self.ph = 0

    def _advance(self, upto: int) -> None:
        b, k = self.b, self.k
        while self.done < upto:
            t = self.done + 1
            # add pivots confirmed at bar t (pivot j = t - k)
            while self.pl < len(self.book.sl_idx) and self.book.sl_idx[self.pl] + k <= t:
                j = int(self.book.sl_idx[self.pl])
                v = float(self.book.sl_px[self.pl])
                if b.l[j + 1 : t + 1].min(initial=np.inf) > v:
                    self.lows.append((j, v))
                self.pl += 1
            while self.ph < len(self.book.sh_idx) and self.book.sh_idx[self.ph] + k <= t:
                j = int(self.book.sh_idx[self.ph])
                v = float(self.book.sh_px[self.ph])
                if b.h[j + 1 : t + 1].max(initial=-np.inf) < v:
                    self.highs.append((j, v))
                self.ph += 1
            # remove swept / stale
            self.lows = [(j, v) for j, v in self.lows if b.l[t] > v and t - j <= self.lookback]
            self.highs = [(j, v) for j, v in self.highs if b.h[t] < v and t - j <= self.lookback]
            self.done = t

    def below(self, i: int):
        self._advance(i - 1)
        return max((v for _, v in self.lows), default=None)

    def above(self, i: int):
        self._advance(i - 1)
        return min((v for _, v in self.highs), default=None)


def _swing_level_getters(ctx: Context, tf: str, lookback: int = 100):
    tr = LiquidityTracker(ctx.bars[tf], ctx.swings(tf), lookback)
    return tr.below, tr.above


# ---------------------------------------------------------------- F7 C1 -> sweep -> CISD on swing liquidity
def detect_sweep_cisd(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    below, above = _swing_level_getters(ctx, tf)
    return _entry_mode(
        _sweep_then_cisd(ctx, tf, below, above, lambda i: sess(b, i), lambda i, d: _bias_ok(ctx, tf, htf, i, d)), p
    )


# ---------------------------------------------------------------- F2 Asia range sweep (London)
def detect_asia_sweep(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    ah, al = ctx.session(tf, 19.0, 24.0, "ny")  # Asia: 19:00-24:00 New York (same trading day)
    return _sweep_then_cisd(
        ctx,
        tf,
        lambda i: al[i] if sess(b, i) else None,
        lambda i: ah[i] if sess(b, i) else None,
        lambda i: sess(b, i),
        lambda i, d: _bias_ok(ctx, tf, htf, i, d),
        once_per_day=True,
    )


# ---------------------------------------------------------------- F3 PDH/PDL sweep
def detect_pdhl_sweep(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    ph, pl = ctx.pdhl(tf)
    setups = _sweep_then_cisd(
        ctx,
        tf,
        lambda i: pl[i] if sess(b, i) else None,
        lambda i: ph[i] if sess(b, i) else None,
        lambda i: sess(b, i),
        lambda i, d: _bias_ok(ctx, tf, htf, i, d),
        once_per_day=True,
    )
    return _entry_mode(setups, p)


# ---------------------------------------------------------------- F8 sweep of 20-bar extreme with SMT divergence
def detect_smt_sweep(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    if ctx.peer is None:
        return []
    b, pb = ctx.bars[tf], ctx.peer.bars[tf]
    pidx = ctx.peer_index(tf)
    n = 20

    def prior_low(x: np.ndarray, i: int) -> float:
        return float(x[max(i - n, 0) : i].min()) if i > 0 else np.nan

    def prior_high(x: np.ndarray, i: int) -> float:
        return float(x[max(i - n, 0) : i].max()) if i > 0 else np.nan

    def smt(i: int, d: int) -> bool:
        j = pidx[i]
        if j < n:
            return False
        if d > 0:  # we made a lower low, peer did not
            return bool(pb.l[j] >= prior_low(pb.l, j))
        return bool(pb.h[j] <= prior_high(pb.h, j))

    class Extra:
        def on_sweep(self, i, d, st):
            return smt(i, d)

        def __call__(self, i, d, st):
            return True

    return _sweep_then_cisd(
        ctx,
        tf,
        lambda i: prior_low(b.l, i),
        lambda i: prior_high(b.h, i),
        lambda i: sess(b, i),
        lambda i, d: _bias_ok(ctx, tf, htf, i, d),
        extra_ok=Extra(),
    )


# ---------------------------------------------------------------- F9 ICT combo: HTF FVG zone -> LTF sweep -> CISD
def detect_ict_combo(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["session"]]
    b, hb = ctx.bars[tf], ctx.bars[htf]
    hidx = ctx.hidx(tf, htf)
    hbull, hbear = ctx.fvgs(htf)
    below, above = _swing_level_getters(ctx, tf)
    max_age = 48  # HTF bars a zone stays valid

    # HTF zones known at each HTF bar: list of (k, d, bot, top)
    zones_by_htf: list[tuple[int, int, float, float]] = []
    for k in np.flatnonzero(hbull | hbear):
        if hbull[k]:
            zones_by_htf.append((int(k), 1, float(hb.h[k - 2]), float(hb.l[k])))
        else:
            zones_by_htf.append((int(k), -1, float(hb.h[k]), float(hb.l[k - 2])))
    zk = np.array([z[0] for z in zones_by_htf], dtype=np.int64)

    def active_zone(i: int, d: int):
        h = hidx[i]
        if h < 0:
            return None
        lo = np.searchsorted(zk, h - max_age, side="left")
        hi = np.searchsorted(zk, h, side="right")
        for z in reversed(zones_by_htf[lo:hi]):
            k, zd, bot, top = z
            if zd != d:
                continue
            # invalidated if an HTF close went through the far side after formation (only closed HTF bars)
            closes = hb.c[k + 1 : h + 1]
            if (d > 0 and (closes < bot).any()) or (d < 0 and (closes > top).any()):
                continue
            inside = b.l[i] <= top and b.h[i] >= bot
            if inside:
                return z
        return None

    class Extra:
        def on_sweep(self, i, d, st):
            z = active_zone(i, d)
            if z is None:
                return False
            # phase 1: first bar of the current contiguous touch of this zone (searching back <= 24 bars)
            j = i
            while j - 1 >= max(i - 24, 0) and active_zone(j - 1, d) == z:
                j -= 1
            st["zone_i"] = j
            st["zone"] = z
            return True

        def __call__(self, i, d, st):
            return True

    below_t, above_t = below, above

    state = p.get("_state_out")
    setups = _sweep_then_cisd(
        ctx,
        tf,
        below_t,
        above_t,
        lambda i: sess(b, i),
        lambda i, d: _bias_ok(ctx, tf, htf, i, d),
        extra_ok=Extra(),
        state_out=state,
    )
    if state is not None and len(b):
        last = len(b) - 1
        state["zones"] = {d: active_zone(last, d) for d in (1, -1) if sess(b, last) and _bias_ok(ctx, tf, htf, last, d)}
        state["zones"] = {d: z for d, z in state["zones"].items() if z is not None}
    return _entry_mode(setups, p)


# ---------------------------------------------------------------- R4: Marko's described strategy (interview)
ZONE_SETS = {"all": ("W", "D", "H4", "H1"), "h4h1": ("H4", "H1"), "dw": ("W", "D"), "h4": ("H4",), "h1": ("H1",)}


def _newest_zone(ctx: Context, ltf: str, ztf: str, i: int, d: int, cache: dict):
    """Newest FVG on ``ztf`` in direction d, formed on closed bars, trend (close vs SMA50) agrees, not invalidated."""
    hb = ctx.bars[ztf]
    h = int(ctx.hidx(ltf, ztf)[i])
    if h < 2 or int(ctx.bias(ltf, ztf)[i]) != d:
        return None
    key = (ztf, d)
    if key not in cache:
        bull, bear = ctx.fvgs(ztf)
        cache[key] = np.flatnonzero(bull if d > 0 else bear)
    ks = cache[key]
    pos = np.searchsorted(ks, h, side="right") - 1
    if pos < 0:
        return None
    k = int(ks[pos])
    bot, top = (float(hb.h[k - 2]), float(hb.l[k])) if d > 0 else (float(hb.h[k]), float(hb.l[k - 2]))
    closes = hb.c[k + 1 : h + 1]
    if (d > 0 and (closes < bot).any()) or (d < 0 and (closes > top).any()):
        return None
    return (ztf, k, bot, top)


def htf_liquidity_target(ctx: Context, ltf: str, i: int, d: int, entry: float, risk: float, min_rr: float = 2.0):
    """Nearest HTF liquidity beyond entry with RR >= min_rr: unswept H1/H4 swings, previous day / week high-low."""
    b = ctx.bars[ltf]
    cands: list[float] = []
    for tf in ("H1", "H4"):
        hb = ctx.bars[tf]
        h = int(ctx.hidx(ltf, tf)[i])
        if h < 0:
            continue
        book = ctx.swings(tf)
        idx, px = book.highs_known_at(h, 120) if d > 0 else book.lows_known_at(h, 120)
        start_ltf = int(np.searchsorted(b.ct, hb.ct[h], side="right"))
        for j, v in zip(idx, px, strict=True):
            if d > 0:
                swept = (
                    hb.h[j + 1 : h + 1].max(initial=-np.inf) >= v or b.h[start_ltf : i + 1].max(initial=-np.inf) >= v
                )
            else:
                swept = hb.l[j + 1 : h + 1].min(initial=np.inf) <= v or b.l[start_ltf : i + 1].min(initial=np.inf) <= v
            if not swept:
                cands.append(float(v))
    ph, pl = ctx.pdhl(ltf)
    if not np.isnan(ph[i]):
        cands.append(float(ph[i] if d > 0 else pl[i]))
    w = ctx.bars["W"]
    hw = int(ctx.hidx(ltf, "W")[i])
    if hw >= 0:
        cands.append(float(w.h[hw] if d > 0 else w.l[hw]))
    ok = [c for c in cands if (c - entry) * d >= min_rr * risk]
    if not ok:
        return None
    return min(ok) if d > 0 else max(ok)


def _delta(b: Bars) -> np.ndarray | None:
    if b.v is None or b.vb is None:
        return None
    return 2.0 * b.vb - b.v


SWEEP_RULES = (
    "close_back",
    "reject_wick",
    "shallow",
    "fast",
    "displacement",
    "no_close_beyond",
    "close_shallow",
    "strict",
)


def _sweep_ok(b: Bars, atr14: np.ndarray, st: Setup, rule: str) -> bool:
    """Round 9: rules telling a liquidity sweep (rejected) from a breakout (continued). Causal: bars <= CISD."""
    d, sw, c = st.direction, int(st.phases.get("trigger", st.i)), st.i
    lvl, ext = float(st.meta["swept"]), float(st.stop)
    a_s, a_c = atr14[sw], atr14[c]
    if np.isnan(a_s) or np.isnan(a_c):
        return False
    closes = b.c[sw:c]  # sweep bar .. bar before CISD
    close_back = b.c[sw] > lvl if d > 0 else b.c[sw] < lvl
    rng = b.h[sw] - b.l[sw]
    wick = (min(b.o[sw], b.c[sw]) - b.l[sw]) if d > 0 else (b.h[sw] - max(b.o[sw], b.c[sw]))
    shallow = abs(lvl - ext) <= 0.5 * a_s
    no_close_beyond = bool((closes > lvl).all()) if d > 0 else bool((closes < lvl).all())
    displacement = abs(b.c[c] - b.o[c]) >= 1.0 * a_c
    checks = {
        "close_back": close_back,
        "reject_wick": close_back and rng > 0 and wick >= 0.5 * rng,
        "shallow": shallow,
        "fast": c - sw <= 3,
        "displacement": displacement,
        "no_close_beyond": no_close_beyond,
        "close_shallow": close_back and shallow,
        "strict": no_close_beyond and displacement,
    }
    return bool(checks[rule])


def detect_ict_marko(ctx: Context, p: dict) -> list[Setup]:
    """HTF zone (newest FVG on W/D/H4/H1 in MA trend) -> price enters -> LTF sweep + SMT + CISD -> limit at CISD level,
    SL behind the sweep extreme, TP = next HTF liquidity (RR >= 2), 09-16 Zagreb, held overnight.

    Round-5/6 options (defaults reproduce v2 exactly): ``confl`` (zones from >= N timeframes overlapping),
    ``entry`` (limit | market), ``stop`` (sweep | zone), ``min_rr``, ``min_risk_mult`` (x round-trip cost),
    ``one_per_day``, ``smt`` (bool), ``of`` (order-flow filter: none | delta_cisd | delta_div).
    """
    tf, sess = p["tf"], SESSIONS[p["session"]]
    ztfs = ZONE_SETS[p["zones"]]
    confl = int(p.get("confl", 1))
    use_smt = bool(p.get("smt", True))
    of = p.get("of", "none")
    b = ctx.bars[tf]
    if use_smt and ctx.peer is None:
        return []
    pb = ctx.peer.bars[tf] if ctx.peer is not None else None
    pidx = ctx.peer_index(tf) if ctx.peer is not None else None
    below, above = _swing_level_getters(ctx, tf)
    zcache: dict = {}
    delta = _delta(b)
    if of != "none" and delta is None:
        return []
    cvd = np.cumsum(delta) if delta is not None else None

    def zones_at(i: int, d: int) -> list:
        out = []
        for ztf in ztfs:
            z = _newest_zone(ctx, tf, ztf, i, d, zcache)
            if z is not None and b.l[i] <= z[3] and b.h[i] >= z[2]:
                out.append(z)
        return out

    def zone_at(i: int, d: int):
        zs = zones_at(i, d)
        return zs[0] if len(zs) >= confl else None

    def smt(i: int, d: int) -> bool:
        if not use_smt:
            return True
        assert pb is not None and pidx is not None
        j = pidx[i]
        if j < 20:
            return False
        if d > 0:  # we swept a low; peer did not make a new 20-bar low
            return bool(pb.l[j] >= pb.l[j - 20 : j].min())
        return bool(pb.h[j] <= pb.h[j - 20 : j].max())

    def of_on_sweep(i: int, d: int) -> bool:
        if of != "delta_div" or i < 21:
            return True
        assert cvd is not None
        # price makes a new 20-bar extreme but cumulative delta does not -> absorption / divergence
        if d > 0:
            return bool(cvd[i] > cvd[i - 20 : i].min())
        return bool(cvd[i] < cvd[i - 20 : i].max())

    class Extra:
        def on_sweep(self, i, d, st):
            z = zone_at(i, d)
            if z is None or not smt(i, d) or not of_on_sweep(i, d):
                return False
            j = i
            while j - 1 >= max(i - 48, 0) and zone_at(j - 1, d) == z:
                j -= 1
            st["zone_i"], st["zone"] = j, z
            return True

        def __call__(self, i, d, st):
            if of == "delta_cisd":
                assert delta is not None
                return bool(delta[i] * d > 0)
            return True

    state = p.get("_state_out")
    setups = _sweep_then_cisd(
        ctx, tf, below, above, lambda i: sess(b, i), lambda i, d: True, extra_ok=Extra(), state_out=state
    )
    min_rr = float(p.get("min_rr", 2.0))
    min_risk = float(p.get("min_risk_mult", 2.0)) * ctx.cost.round_trip
    used_days: set[int] = set()
    out = []
    rule = p.get("sweep_rule", "none")
    atr14 = ctx.atr(tf, 14)
    for st in setups:
        if p.get("one_per_day") and int(b.day[st.i]) in used_days:
            continue
        if rule != "none" and not _sweep_ok(b, atr14, st, rule):
            continue
        d = st.direction
        entry = float(st.meta["cisd"]) if p.get("entry", "limit") == "limit" else float(b.c[st.i])
        if p.get("stop", "sweep") == "zone":
            z = zone_at(st.phases.get("zone_touched", st.i), d) or zone_at(st.i, d)
            if z is not None:
                st.stop = float(min(st.stop, z[2])) if d > 0 else float(max(st.stop, z[3]))
        risk = (entry - st.stop) * d
        if risk <= 0 or risk < min_risk:
            continue
        if p.get("tp", "htf") == "fixed":  # fixed-RR target applied later in finalize (exit="rrX")
            tgt = None
        else:
            tgt = htf_liquidity_target(ctx, tf, st.i, d, entry, risk, min_rr)
            if tgt is None:
                continue
        st.entry_type = "limit" if p.get("entry", "limit") == "limit" else "market"
        st.entry, st.target_hint = entry, tgt
        st.meta["min_rr"] = min_rr
        used_days.add(int(b.day[st.i]))
        out.append(st)
    if state is not None and len(b):
        last = len(b) - 1
        state["zones"] = {d: z for d in (1, -1) if sess(b, last) and (z := zone_at(last, d)) is not None}
    return out


# ---------------------------------------------------------------- R10: Marko v3 (zone priority + narrative timeframe)
V3_MAP = {"W": ("H4", "M15"), "D": ("H1", "M5"), "H4": ("M15", "M15"), "H1": ("M5", "M5")}  # zone -> (narrative, entry)
V3_ORDER = ("W", "D", "H4", "H1")


def _narrative_confirms(ctx: Context, tf: str, d: int) -> np.ndarray:
    """Narrative confirmation on ``tf``: a CISD close or a structure break (close through the last confirmed swing)."""

    def build() -> np.ndarray:
        nb = ctx.bars[tf]
        n = len(nb)
        out = np.zeros(n, bool)
        book = ctx.swings(tf, 3)
        for k in range(2, n):
            lvl = _cisd_level(nb, k - 1, d)
            cisd = lvl is not None and ((nb.c[k] > lvl >= nb.c[k - 1]) if d > 0 else (nb.c[k] < lvl <= nb.c[k - 1]))
            if d > 0:
                _, px = book.highs_known_at(k - 1, 60)
                bos = len(px) > 0 and nb.c[k] > px[-1] >= nb.c[k - 1]
            else:
                _, px = book.lows_known_at(k - 1, 60)
                bos = len(px) > 0 and nb.c[k] < px[-1] <= nb.c[k - 1]
            out[k] = bool(cisd or bos)
        return out

    return ctx.cached(("narr", tf, d), build)


def wick_cisd(b: Bars, start: int, d: int, window: int = 12, last: int | None = None):
    """Marko's CISD (from his drawing). Bearish: a candle B sweeps the HIGH of the previous candle A with its wick only
    (body stays at/below A.high); later a candle closes its body below A.low -> CISD level = A.low. Bullish = mirror.

    Searches from ``start``; returns (cisd_bar, level, extreme) or None. Causal: uses bars <= cisd_bar only.
    """
    n = len(b) if last is None else last + 1
    a_lvl = None  # level of the latest wick-swept candle A (A.high for bullish, A.low for bearish)
    for k in range(max(start, 1), min(start + window, n)):
        a = k - 1
        if d > 0:
            if a_lvl is not None and b.c[k] > a_lvl:
                return k, float(a_lvl), float(b.l[start : k + 1].min())
            if b.l[k] < b.l[a] and min(b.o[k], b.c[k]) >= b.l[a]:
                a_lvl = b.h[a]
        else:
            if a_lvl is not None and b.c[k] < a_lvl:
                return k, float(a_lvl), float(b.h[start : k + 1].max())
            if b.h[k] > b.h[a] and max(b.o[k], b.c[k]) <= b.h[a]:
                a_lvl = b.l[a]
    return None


def detect_ict_marko_v31(ctx: Context, p: dict) -> list[Setup]:
    """Marko v3.1 = v3 zones/narrative + liquidity sweep with SMT, then HIS wick-CISD; limit at the CISD level, SL at
    the extreme from the sweep to the CISD, TP = first liquidity (no minimum RR) or a fixed RR."""
    tf, sess = p["tf"], SESSIONS[p["session"]]
    if ctx.peer is None and bool(p.get("smt", True)):
        return []
    b = ctx.bars[tf]
    pb = ctx.peer.bars[tf] if ctx.peer is not None else None
    pidx = ctx.peer_index(tf) if ctx.peer is not None else None
    zcache: dict = {}
    window = int(p.get("cisd_window", 12))
    liq_tf = p.get("liq", "ltf")
    if liq_tf == "ltf":
        tracker = LiquidityTracker(b, ctx.swings(tf), 100)
        get_below, get_above = tracker.below, tracker.above
    else:  # significant liquidity: confirmed swings of a higher timeframe (e.g. H1), still untouched
        htr = LiquidityTracker(ctx.bars[liq_tf], ctx.swings(liq_tf), 120)
        hix = ctx.hidx(tf, liq_tf)
        hct = ctx.bars[liq_tf].ct

        def _htf_level(i: int, d: int):
            h = int(hix[i - 1])  # HTF bars closed before bar i opened (bar i must not "see" its own sweep)
            if h < 0:
                return None
            lvl = htr.below(h + 1) if d > 0 else htr.above(h + 1)
            if lvl is None:
                return None
            k0 = int(np.searchsorted(b.ct, hct[h], side="right"))  # entry bars after the last closed HTF bar
            if k0 < i and ((b.l[k0:i].min() < lvl) if d > 0 else (b.h[k0:i].max() > lvl)):
                return None  # already taken earlier in this hour
            return lvl

        def get_below(i: int):
            return _htf_level(i, 1)

        def get_above(i: int):
            return _htf_level(i, -1)

    def zone_for(i: int, d: int):
        for ztf in V3_ORDER:
            z = _newest_zone(ctx, tf, ztf, i, d, zcache)
            if z is None:
                continue
            if (z[3] < b.l[i]) if d > 0 else (z[2] > b.h[i]):
                return None
            if b.l[i] <= z[3] and b.h[i] >= z[2]:
                return z if V3_MAP[ztf][1] == tf else None
        return None

    use_smt = bool(p.get("smt", True))
    use_narr = bool(p.get("narrative", True))

    def smt(i: int, d: int) -> bool:
        if not use_smt:
            return True
        assert pb is not None and pidx is not None
        j = pidx[i]
        if j < 20:
            return False
        return bool(pb.l[j] >= pb.l[j - 20 : j].min()) if d > 0 else bool(pb.h[j] <= pb.h[j - 20 : j].max())

    def narrative_ok(i: int, d: int, z, touch_i: int) -> bool:
        ntf, etf = V3_MAP[z[0]]
        if ntf == etf or not use_narr:
            return True
        conf = _narrative_confirms(ctx, ntf, d)
        hidx = ctx.hidx(tf, ntf)
        k_now, k_touch = int(hidx[i]), int(hidx[touch_i])
        return k_now >= 0 and bool(conf[max(k_touch, k_now - 24) : k_now + 1].any())

    clean = bool(p.get("clean", False))
    zg_date = ctx.cached(
        ("zg_date", tf),
        lambda: (
            pd.to_datetime(b.ct, unit="s", utc=True).tz_convert("Europe/Zagreb").normalize().asi8 // 86_400_000_000_000
        ),
    )
    first_touch: dict = {}
    used_zones: set = set()

    def zone_first_touch(z) -> int:
        """First entry-TF bar overlapping the zone after the zone was formed (fresh-zone rule)."""
        if z not in first_touch:
            zb = ctx.bars[z[0]]
            k0 = int(np.searchsorted(b.ct, zb.ct[z[1]], side="left"))
            hit = np.flatnonzero((b.l[k0:] <= z[3]) & (b.h[k0:] >= z[2]))
            first_touch[z] = k0 + int(hit[0]) if len(hit) else -1
        return first_touch[z]

    def clean_ok(i: int, z) -> bool:
        """Clean trade: first visit of a fresh zone, sweep in the first 09-16 session after the first touch."""
        if z in used_zones:
            return False
        ft = zone_first_touch(z)
        if ft < 0 or ft > i:
            return False
        # still the first visit: price has not left the zone between the first touch and now
        seg_l, seg_h = b.l[ft : i + 1], b.h[ft : i + 1]
        if not ((seg_l <= z[3]) & (seg_h >= z[2])).all():
            return False
        first_day = zg_date[ft] if b.zg_hour[ft] < 16.0 else zg_date[ft] + 1
        nxt = np.flatnonzero(zg_date[ft : i + 1] >= first_day)
        session_day = zg_date[ft + int(nxt[0])] if len(nxt) else first_day
        return bool(zg_date[i] == session_day)

    out: list[Setup] = []
    busy = {1: -1, -1: -1}
    for i in range(2, len(b)):
        for d, getter in ((1, get_below), (-1, get_above)):
            lvl = getter(i)
            if lvl is None or i <= busy[d]:
                continue
            if not ((b.l[i] < lvl) if d > 0 else (b.h[i] > lvl)):
                continue
            z = zone_for(i, d)
            if z is None and p.get("zone_mode", "inside") == "recent":
                # sweep may poke through the zone: accept a zone touched within the last 24 entry bars
                for jj in range(i - 1, max(i - 24, 0), -1):
                    z = zone_for(jj, d)
                    if z is not None:
                        break
            if z is None or not smt(i, d):
                continue
            if clean and not clean_ok(i, z):
                continue
            j = zone_first_touch(z) if clean else i
            if not clean:
                while j - 1 >= max(i - 288, 0) and zone_for(j - 1, d) == z:
                    j -= 1
            if not narrative_ok(i, d, z, j):
                continue
            res = wick_cisd(b, i, d, window)
            if res is None:
                busy[d] = i + window
                continue
            c, level, ext = res
            busy[d] = c
            if not sess(b, c) or b.day[c] != b.day[i]:
                continue
            risk = (level - ext) * d
            if risk <= 0 or risk < 2.0 * ctx.cost.round_trip:
                continue
            st = Setup(
                c,
                d,
                "limit",
                level,
                ext,
                phases={"zone_touched": j, "trigger": i, "order_ready": c},
                meta={"swept": float(lvl), "cisd": level, "zone": z},
            )
            if p.get("tp", "first") != "fixed":
                tgt = htf_liquidity_target(ctx, tf, c, d, level, risk, 1e-6)
                if tgt is None:
                    continue
                st.target_hint = tgt
                st.meta["min_rr"] = 1e-6
            if clean:
                used_zones.add(z)
            out.append(st)
    return out


def detect_ict_marko_v3(ctx: Context, p: dict) -> list[Setup]:
    """Marko v3: highest-timeframe FVG wins (wait if a higher-TF FVG lies ahead), narrative confirmation on the mapped
    narrative TF (CISD or structure break, whichever first), then entry-TF sweep + SMT + CISD -> limit at CISD."""
    tf, sess = p["tf"], SESSIONS[p["session"]]
    if ctx.peer is None:
        return []
    b, pb = ctx.bars[tf], ctx.peer.bars[tf]
    pidx = ctx.peer_index(tf)
    below, above = _swing_level_getters(ctx, tf)
    zcache: dict = {}
    max_narr_age = int(p.get("narr_age", 24))

    def zone_for(i: int, d: int):
        price_lo, price_hi = b.l[i], b.h[i]
        for ztf in V3_ORDER:
            z = _newest_zone(ctx, tf, ztf, i, d, zcache)
            if z is None:
                continue
            inside = price_lo <= z[3] and price_hi >= z[2]
            ahead = (z[3] < price_lo) if d > 0 else (z[2] > price_hi)  # unfilled higher-TF zone still to come
            if ahead:
                return None  # a higher timeframe has priority: wait for it
            if inside:
                return z if V3_MAP[ztf][1] == tf else None
        return None

    def smt(i: int, d: int) -> bool:
        j = pidx[i]
        if j < 20:
            return False
        if d > 0:
            return bool(pb.l[j] >= pb.l[j - 20 : j].min())
        return bool(pb.h[j] <= pb.h[j - 20 : j].max())

    def narrative_ok(i: int, d: int, z, touch_i: int) -> bool:
        ntf, etf = V3_MAP[z[0]]
        if ntf == etf:
            return True  # the entry CISD is the narrative confirmation
        conf = _narrative_confirms(ctx, ntf, d)
        hidx = ctx.hidx(tf, ntf)
        k_now, k_touch = int(hidx[i]), int(hidx[touch_i])
        if k_now < 0:
            return False
        lo = max(k_touch, k_now - max_narr_age)
        return bool(conf[lo : k_now + 1].any())

    class Extra:
        def on_sweep(self, i, d, st):
            z = zone_for(i, d)
            if z is None or not smt(i, d):
                return False
            j = i
            while j - 1 >= max(i - 288, 0) and zone_for(j - 1, d) == z:
                j -= 1
            if not narrative_ok(i, d, z, j):
                return False
            st["zone_i"], st["zone"] = j, z
            return True

        def __call__(self, i, d, st):
            return True

    state = p.get("_state_out")
    setups = _sweep_then_cisd(
        ctx, tf, below, above, lambda i: sess(b, i), lambda i, d: True, extra_ok=Extra(), state_out=state
    )
    min_risk = 2.0 * ctx.cost.round_trip
    out = []
    for st in setups:
        d = st.direction
        entry = float(st.meta["cisd"])
        risk = (entry - st.stop) * d
        if risk <= 0 or risk < min_risk:
            continue
        st.entry_type, st.entry = "limit", entry
        if p.get("tp", "htf") != "fixed":
            tgt = htf_liquidity_target(ctx, tf, st.i, d, entry, risk, 2.0)
            if tgt is None:
                continue
            st.target_hint = tgt
        out.append(st)
    if state is not None and len(b):
        last = len(b) - 1
        state["zones"] = {d: z for d in (1, -1) if sess(b, last) and (z := zone_for(last, d)) is not None}
    return out


# ---------------------------------------------------------------- R20: Quarterly Theory (Daye) — AMD on the NY clock
QT_MODELS = {"ny_am": (6.0, 1.5), "london": (0.0, 1.5), "daily": (18.0, 6.0)}  # (cycle start NY hour, quarter hours)


def detect_quarterly(ctx: Context, p: dict) -> list[Setup]:
    """Quarterly Theory: Q1 accumulation range; Q2 manipulation sweeps one side of Q1 (true open = start of Q2);
    entry in Q2/Q3 when price reclaims the true open (or Marko's wick-CISD); SL at the manipulation extreme;
    TP = opposite side of Q1 ("range") or a fixed RR; exit at the end of the cycle (Q4)."""
    tf = p["tf"]
    b = ctx.bars[tf]
    start, ql = QT_MODELS[p["model"]]
    bar_h = (b.ct - b.t) / 3600.0
    rel = ((b.ny_hour - bar_h) - start) % 24.0  # hours since the cycle start (bar open)
    of = p.get("of", "none")
    delta = _delta(b)
    if of != "none" and delta is None:
        return []
    out: list[Setup] = []
    n = len(b)
    i = 0
    while i < n:
        # find the first bar of a cycle
        if not (rel[i] < ql and (i == 0 or rel[i - 1] >= rel[i] or b.day[i] != b.day[i - 1] or rel[i - 1] >= 4 * ql)):
            i += 1
            continue
        k = i
        q1h, q1l = -np.inf, np.inf
        while k < n and rel[k] < ql and (k == i or rel[k] > rel[k - 1]):
            q1h, q1l = max(q1h, b.h[k]), min(q1l, b.l[k])
            k += 1
        if k >= n or not (ql <= rel[k] < 2 * ql) or not np.isfinite(q1h):
            i = k + 1 if k == i else k
            continue
        true_open = float(b.o[k])
        swept_low = swept_high = None
        done = False
        j = k
        while j < n and rel[j] < 3 * ql and (rel[j] > rel[j - 1]) and not done:
            if rel[j] < 2 * ql:  # manipulation happens in Q2
                if b.l[j] < q1l and swept_low is None:
                    swept_low = j
                if b.h[j] > q1h and swept_high is None:
                    swept_high = j
            for d, sw in ((1, swept_low), (-1, swept_high)):
                if sw is None or done:
                    continue
                if p.get("entry", "true_open") == "true_open":
                    ok = (b.c[j] > true_open) if d > 0 else (b.c[j] < true_open)
                    lvl = float(b.c[j])
                    if j == sw or not ok:
                        continue
                else:
                    res = wick_cisd(b, sw, d, window=36, last=j)
                    if res is None or res[0] != j:
                        continue
                    lvl = res[1]
                if of == "delta" and delta is not None and delta[j] * d <= 0:
                    continue
                ext = float(b.l[sw : j + 1].min()) if d > 0 else float(b.h[sw : j + 1].max())
                end = j
                while end + 1 < n and rel[end + 1] > rel[end] and rel[end + 1] < 4 * ql:
                    end += 1
                tgt = q1h if d > 0 else q1l
                st = Setup(
                    j,
                    d,
                    "market" if p.get("entry", "true_open") == "true_open" else "limit",
                    lvl,
                    ext,
                    target_hint=float(tgt),
                    phases={"trigger": sw, "order_ready": j},
                    meta={"max_hold": max(end - j - 1, 0), "true_open": true_open},
                )
                out.append(st)
                done = True
            j += 1
        i = max(j, k + 1)
    return out


# ---------------------------------------------------------------- R6: pure order-flow ideas (crypto, needs volume)
def detect_cvd_div(ctx: Context, p: dict) -> list[Setup]:
    """New 20-bar price extreme that cumulative delta does NOT confirm, with a rejection close -> fade it."""
    tf, sess = p["tf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    delta = _delta(b)
    if delta is None:
        return []
    cvd = np.cumsum(delta)
    lo20, hi20 = rolling_min_prev(b.l, 20), rolling_max_prev(b.h, 20)
    clo, chi = rolling_min_prev(cvd, 20), rolling_max_prev(cvd, 20)
    out = []
    for i in range(21, len(b)):
        if not sess(b, i):
            continue
        rng = b.h[i] - b.l[i]
        if rng <= 0:
            continue
        if b.l[i] < lo20[i] and cvd[i] > clo[i] and b.c[i] > b.l[i] + 0.5 * rng:
            out.append(Setup(i, 1, "market", float(b.c[i]), float(b.l[i]), phases={"order_ready": i}))
        elif b.h[i] > hi20[i] and cvd[i] < chi[i] and b.c[i] < b.h[i] - 0.5 * rng:
            out.append(Setup(i, -1, "market", float(b.c[i]), float(b.h[i]), phases={"order_ready": i}))
    return out


def detect_delta_climax(ctx: Context, p: dict) -> list[Setup]:
    """Extreme bar delta (|z| > 3 vs the last 100 bars) that price rejects (absorption) -> trade against the delta."""
    tf, sess = p["tf"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    delta = _delta(b)
    if delta is None:
        return []
    from engine.features import rolling_std, sma

    mu, sd = sma(delta, 100), rolling_std(delta, 100)
    out = []
    for i in range(101, len(b)):
        if not sess(b, i) or not sd[i - 1] > 0:
            continue
        z = (delta[i] - mu[i - 1]) / sd[i - 1]
        rng = b.h[i] - b.l[i]
        if rng <= 0:
            continue
        if z < -3 and b.c[i] > b.l[i] + 0.6 * rng:  # aggressive selling absorbed
            out.append(Setup(i, 1, "market", float(b.c[i]), float(b.l[i]), phases={"order_ready": i}))
        elif z > 3 and b.c[i] < b.h[i] - 0.6 * rng:  # aggressive buying absorbed
            out.append(Setup(i, -1, "market", float(b.c[i]), float(b.h[i]), phases={"order_ready": i}))
    return out


def detect_cvd_trend(ctx: Context, p: dict) -> list[Setup]:
    """Price trend and cumulative-delta trend (30 bars) start agreeing -> follow, 2 ATR stop, trailing exit."""
    tf = p["tf"]
    b = ctx.bars[tf]
    use_cvd = bool(p.get("cvd", True))
    delta = _delta(b)
    if delta is None:
        if use_cvd:
            return []
        delta = np.zeros(len(b))  # price-only variant does not need volume
    cvd = np.cumsum(delta)
    a = ctx.atr(tf, 20)
    n = int(p.get("n", 30))
    out = []
    prev = 0
    for i in range(n + 1, len(b)):
        pr = b.c[i] - b.c[i - n]
        fl = (cvd[i] - cvd[i - n]) if use_cvd else pr
        state = 1 if pr > 0 and fl > 0 else -1 if pr < 0 and fl < 0 else 0
        if state != 0 and state != prev and not np.isnan(a[i]):
            out.append(
                Setup(i, state, "market", float(b.c[i]), float(b.c[i] - state * 2 * a[i]), phases={"order_ready": i})
            )
        prev = state
    return out


def rolling_min_prev(x: np.ndarray, n: int) -> np.ndarray:
    """min of x[i-n .. i-1] (strictly previous bars)."""
    from engine.features import rolling_min

    out = np.full(len(x), np.nan)
    out[1:] = rolling_min(x, n)[:-1]
    return out


def rolling_max_prev(x: np.ndarray, n: int) -> np.ndarray:
    from engine.features import rolling_max

    out = np.full(len(x), np.nan)
    out[1:] = rolling_max(x, n)[:-1]
    return out


# ---------------------------------------------------------------- F4 Silver Bullet
def detect_silver_bullet(ctx: Context, p: dict) -> list[Setup]:
    """First FVG inside the window that forms after the window started, in the direction of an earlier sweep of
    the session's running high/low (liquidity draw).  Limit at the FVG proximal edge."""
    tf, htf, sess = p["tf"], p["htf"], SESSIONS[p["window"]]
    b = ctx.bars[tf]
    bull, bear = ctx.fvgs(tf)
    out = []
    used: set[tuple[int, int]] = set()
    day_hi, day_lo, cur = -np.inf, np.inf, None
    swept_low_at, swept_high_at = -1, -1
    for i in range(3, len(b)):
        if b.day[i] != cur:
            cur, day_hi, day_lo = b.day[i], -np.inf, np.inf
            swept_low_at = swept_high_at = -1
        prev_hi, prev_lo = day_hi, day_lo
        day_hi, day_lo = max(day_hi, b.h[i]), min(day_lo, b.l[i])
        if np.isfinite(prev_lo) and b.l[i] < prev_lo:
            swept_low_at = i
        if np.isfinite(prev_hi) and b.h[i] > prev_hi:
            swept_high_at = i
        if not sess(b, i):
            continue
        hour_key = int(b.ny_hour[i] - 1e-9)
        for d, flag in ((1, bull[i]), (-1, bear[i])):
            if not flag or (int(b.day[i]), hour_key * d) in used:
                continue
            swept = swept_low_at if d > 0 else swept_high_at
            if swept < 0 or i - swept > 12 or not _bias_ok(ctx, tf, htf, i, d):
                continue
            used.add((int(b.day[i]), hour_key * d))
            if d > 0:
                entry, stop = b.l[i], min(b.l[i - 2], b.l[i - 1])
            else:
                entry, stop = b.h[i], max(b.h[i - 2], b.h[i - 1])
            out.append(Setup(i, d, "limit", float(entry), float(stop), phases={"trigger": swept, "order_ready": i}))
    return out


# ---------------------------------------------------------------- F5 Candle Range Theory
def detect_crt(ctx: Context, p: dict) -> list[Setup]:
    tf, htf, sess = p["tf"], p["htf_c"], SESSIONS[p["session"]]
    b, hb = ctx.bars[tf], ctx.bars[htf]
    # LTF bar that closes the HTF bar k: last LTF bar with ct <= hb.ct[k]
    end_i = np.searchsorted(b.ct, hb.ct, side="right") - 1
    out = []
    for k in range(1, len(hb)):
        i = int(end_i[k])
        if i < 0 or b.ct[i] != hb.ct[k]:
            continue
        if not sess(b, i):
            continue
        c1h, c1l = hb.h[k - 1], hb.l[k - 1]
        if hb.h[k] > c1h and c1l < hb.c[k] < c1h:
            out.append(
                Setup(
                    i,
                    -1,
                    "market",
                    float(b.c[i]),
                    float(hb.h[k]),
                    target_hint=float(c1l),
                    phases={"trigger": i, "order_ready": i},
                )
            )
        elif hb.l[k] < c1l and c1l < hb.c[k] < c1h:
            out.append(
                Setup(
                    i,
                    1,
                    "market",
                    float(b.c[i]),
                    float(hb.l[k]),
                    target_hint=float(c1h),
                    phases={"trigger": i, "order_ready": i},
                )
            )
    return out


# ---------------------------------------------------------------- F6 Turtle Soup
def detect_turtle_soup(ctx: Context, p: dict) -> list[Setup]:
    tf, sess, n = p["tf"], SESSIONS[p["session"]], p.get("n", 20)
    b = ctx.bars[tf]
    out = []
    for i in range(n + 1, len(b)):
        if not sess(b, i):
            continue
        win_h = b.h[i - n : i]
        win_l = b.l[i - n : i]
        ph, pl = win_h.max(), win_l.min()
        # previous extreme must be at least 4 bars old (classic Turtle Soup rule)
        if b.h[i] > ph and b.c[i] < ph and (n - 1 - int(np.argmax(win_h))) >= 3:
            out.append(Setup(i, -1, "market", float(b.c[i]), float(b.h[i]), phases={"trigger": i, "order_ready": i}))
        elif b.l[i] < pl and b.c[i] > pl and (n - 1 - int(np.argmin(win_l))) >= 3:
            out.append(Setup(i, 1, "market", float(b.c[i]), float(b.l[i]), phases={"trigger": i, "order_ready": i}))
    return out


# ---------------------------------------------------------------- O1 Donchian breakout (trend following)
def detect_donchian(ctx: Context, p: dict) -> list[Setup]:
    tf, n, htf = p["tf"], p["n"], p["htf"]
    b = ctx.bars[tf]
    a = ctx.atr(tf, 20)
    out = []
    for i in range(n + 1, len(b)):
        if np.isnan(a[i]):
            continue
        hh, ll = b.h[i - n : i].max(), b.l[i - n : i].min()
        if b.c[i] > hh and b.c[i - 1] <= hh and _bias_ok(ctx, tf, htf, i, 1):
            out.append(
                Setup(
                    i,
                    1,
                    "market",
                    float(b.c[i]),
                    float(b.c[i] - 2 * a[i]),
                    phases={"trigger": i, "order_ready": i},
                    meta={"atr": float(a[i])},
                )
            )
        elif b.c[i] < ll and b.c[i - 1] >= ll and _bias_ok(ctx, tf, htf, i, -1):
            out.append(
                Setup(
                    i,
                    -1,
                    "market",
                    float(b.c[i]),
                    float(b.c[i] + 2 * a[i]),
                    phases={"trigger": i, "order_ready": i},
                    meta={"atr": float(a[i])},
                )
            )
    return out


# ---------------------------------------------------------------- O2 Bollinger mean reversion
def detect_bollinger(ctx: Context, p: dict) -> list[Setup]:
    from engine.features import rolling_std

    tf, z, sess = p["tf"], p["z"], SESSIONS[p["session"]]
    b = ctx.bars[tf]
    m = ctx.sma(tf, 20)
    sd = ctx.cached(("std", tf, 20), lambda: rolling_std(b.c, 20))
    a = ctx.atr(tf)
    out = []
    for i in range(21, len(b)):
        if np.isnan(m[i]) or np.isnan(a[i]) or not sess(b, i):
            continue
        lo, hi = m[i] - z * sd[i], m[i] + z * sd[i]
        if b.c[i] < lo and b.c[i - 1] >= m[i - 1] - z * sd[i - 1]:
            out.append(
                Setup(
                    i,
                    1,
                    "market",
                    float(b.c[i]),
                    float(b.c[i] - 1.5 * a[i]),
                    target_hint=float(m[i]),
                    phases={"trigger": i, "order_ready": i},
                )
            )
        elif b.c[i] > hi and b.c[i - 1] <= m[i - 1] + z * sd[i - 1]:
            out.append(
                Setup(
                    i,
                    -1,
                    "market",
                    float(b.c[i]),
                    float(b.c[i] + 1.5 * a[i]),
                    target_hint=float(m[i]),
                    phases={"trigger": i, "order_ready": i},
                )
            )
    return out


# ---------------------------------------------------------------- O3 Opening range breakout (Zagreb 09:00)
def detect_orb(ctx: Context, p: dict) -> list[Setup]:
    tf, minutes = p["tf"], p["range_min"]
    b = ctx.bars[tf]
    end_h = 9.0 + minutes / 60.0
    out = []
    cur, rh, rl, done = None, -np.inf, np.inf, False
    for i in range(len(b)):
        if b.day[i] != cur:
            cur, rh, rl, done = b.day[i], -np.inf, np.inf, False
        open_h = b.zg_hour[i] - (b.ct[i] - b.t[i]) / 3600.0
        if 9.0 <= open_h < end_h:
            rh, rl = max(rh, b.h[i]), min(rl, b.l[i])
            continue
        if done or not np.isfinite(rh) or not (end_h <= b.zg_hour[i] < 16.0):
            continue
        if b.c[i] > rh:
            out.append(Setup(i, 1, "market", float(b.c[i]), float(rl), phases={"trigger": i, "order_ready": i}))
            done = True
        elif b.c[i] < rl:
            out.append(Setup(i, -1, "market", float(b.c[i]), float(rh), phases={"trigger": i, "order_ready": i}))
            done = True
    return out


# ---------------------------------------------------------------- R22: opening range breakout (literature versions)
ORB_SESSIONS = {"ny_open": (9.5, 16.0), "ny_fx": (8.0, 16.0), "london": (3.0, 11.5)}  # (open, close) NY hour


def detect_orb2(ctx: Context, p: dict) -> list[Setup]:
    """ORB on a session open (NY clock). rule="first_candle" (Zarattini & Aziz 2023): direction of the opening range
    candle(s), market entry at its close, stop at its opposite extreme, skip doji. rule="breakout": first close beyond
    the range before the cutoff, stop at the opposite side ("range") or the range middle ("mid"). One trade per day,
    flat at the session close."""
    b = ctx.bars[p["tf"]]
    o_h, c_h = ORB_SESSIONS[p["session"]]
    r_h = o_h + p["range_min"] / 60.0
    cutoff = min(o_h + 3.0, c_h - 1.0)
    bar_h = (b.ct - b.t) / 3600.0
    open_h = (b.ny_hour - bar_h) % 24.0
    out: list[Setup] = []
    n = len(b)
    cur, rh, rl, ro, rc, done = None, -np.inf, np.inf, None, None, False
    for i in range(n):
        if b.day[i] != cur:
            cur, rh, rl, ro, rc, done = b.day[i], -np.inf, np.inf, None, None, False
        if o_h - 1e-9 <= open_h[i] < r_h - 1e-9:
            if ro is None:
                ro = float(b.o[i])
            rh, rl, rc = max(rh, b.h[i]), min(rl, b.l[i]), float(b.c[i])
            if p["rule"] == "first_candle" and open_h[i] + bar_h[i] >= r_h - 1e-9 and not done:
                done = True
                rng = rh - rl
                if ro is None or rng <= 0 or abs(rc - ro) < 0.1 * rng:
                    continue
                d = 1 if rc > ro else -1
                out.append(_orb_setup(b, i, d, rc, rl if d > 0 else rh, c_h, open_h, bar_h))
            continue
        if done or not np.isfinite(rh) or not (r_h - 1e-9 <= open_h[i] < cutoff):
            continue
        if p["rule"] != "breakout":
            continue
        d = 1 if b.c[i] > rh else -1 if b.c[i] < rl else 0
        if d == 0:
            continue
        done = True
        stop = (rl if d > 0 else rh) if p.get("stop", "range") == "range" else (rh + rl) / 2.0
        out.append(_orb_setup(b, i, d, float(b.c[i]), float(stop), c_h, open_h, bar_h))
    return out


def _orb_setup(b: Bars, i: int, d: int, entry: float, stop: float, close_h: float, open_h, bar_h) -> Setup:
    end = i
    while end + 1 < len(b) and b.day[end + 1] == b.day[i] and open_h[end + 1] + bar_h[end + 1] <= close_h + 1e-9:
        end += 1
    return Setup(
        i, d, "market", entry, float(stop), phases={"trigger": i, "order_ready": i}, meta={"max_hold": max(end - i, 0)}
    )


# ---------------------------------------------------------------- O4 NR7 volatility-compression breakout
def detect_nr7(ctx: Context, p: dict) -> list[Setup]:
    tf, htf_c, htf = p["tf"], p["htf_c"], p["htf"]
    b, hb = ctx.bars[tf], ctx.bars[htf_c]
    hidx = ctx.hidx(tf, htf_c)
    rng = hb.h - hb.l
    nr7 = np.zeros(len(hb), bool)
    for k in range(6, len(hb)):
        nr7[k] = rng[k] <= rng[k - 6 : k + 1].min()
    out = []
    used: set[int] = set()
    for i in range(1, len(b)):
        k = hidx[i]
        if k < 6 or not nr7[k] or k in used or hidx[i] != k:
            continue
        if b.c[i] > hb.h[k] and _bias_ok(ctx, tf, htf, i, 1):
            used.add(int(k))
            out.append(Setup(i, 1, "market", float(b.c[i]), float(hb.l[k]), phases={"trigger": i, "order_ready": i}))
        elif b.c[i] < hb.l[k] and _bias_ok(ctx, tf, htf, i, -1):
            used.add(int(k))
            out.append(Setup(i, -1, "market", float(b.c[i]), float(hb.h[k]), phases={"trigger": i, "order_ready": i}))
    return out


# ---------------------------------------------------------------- R2: moving-average crossover (trend following)
def detect_ma_cross(ctx: Context, p: dict) -> list[Setup]:
    tf, fast, slow = p["tf"], p["fast"], p["slow"]
    b = ctx.bars[tf]
    f, s_ = ctx.sma(tf, fast), ctx.sma(tf, slow)
    a = ctx.atr(tf, 20)
    out = []
    for i in range(slow + 1, len(b)):
        if np.isnan(s_[i - 1]) or np.isnan(a[i]):
            continue
        if f[i] > s_[i] and f[i - 1] <= s_[i - 1]:
            out.append(Setup(i, 1, "market", float(b.c[i]), float(b.c[i] - 2 * a[i]), phases={"order_ready": i}))
        elif f[i] < s_[i] and f[i - 1] >= s_[i - 1]:
            out.append(Setup(i, -1, "market", float(b.c[i]), float(b.c[i] + 2 * a[i]), phases={"order_ready": i}))
    return out


# ---------------------------------------------------------------- R2: Asia direction follow / fade at 09:00 Zagreb
def detect_asia_dir(ctx: Context, p: dict) -> list[Setup]:
    tf, mode = p["tf"], p["mode"]
    b = ctx.bars[tf]
    ah, al = ctx.session(tf, 19.0, 24.0, "ny")
    bar_h = (b.ct - b.t) / 3600.0
    open_ny = (b.ny_hour - bar_h) % 24
    out = []
    cur, a_open, a_close, done = None, np.nan, np.nan, False
    for i in range(len(b)):
        if b.day[i] != cur:
            cur, a_open, a_close, done = b.day[i], np.nan, np.nan, False
        if 19.0 <= open_ny[i] < 24.0:
            if np.isnan(a_open):
                a_open = b.o[i]
            a_close = b.c[i]
            continue
        if done or np.isnan(a_open) or np.isnan(ah[i]) or not (9.0 <= b.zg_hour[i] < 9.5):
            continue
        done = True
        move = 1 if a_close > a_open else -1
        d = move if mode == "follow" else -move
        stop = al[i] if d > 0 else ah[i]
        bars_to_16 = int(round((16.0 - b.zg_hour[i]) / bar_h[i]))
        out.append(
            Setup(i, d, "market", float(b.c[i]), float(stop), phases={"order_ready": i}, meta={"max_hold": bars_to_16})
        )
    return out


# ---------------------------------------------------------------- R3: London breakout of the Asia range
def detect_asia_breakout(ctx: Context, p: dict) -> list[Setup]:
    tf, stop_mode = p["tf"], p["stop"]
    b = ctx.bars[tf]
    ah, al = ctx.session(tf, 19.0, 24.0, "ny")
    out = []
    used: set[int] = set()
    for i in range(1, len(b)):
        if np.isnan(ah[i]) or not (2.0 <= b.ny_hour[i] < 5.0) or int(b.day[i]) in used:
            continue
        mid = (ah[i] + al[i]) / 2
        if b.c[i] > ah[i]:
            used.add(int(b.day[i]))
            stop = al[i] if stop_mode == "opposite" else mid
            out.append(Setup(i, 1, "market", float(b.c[i]), float(stop), phases={"order_ready": i}))
        elif b.c[i] < al[i]:
            used.add(int(b.day[i]))
            stop = ah[i] if stop_mode == "opposite" else mid
            out.append(Setup(i, -1, "market", float(b.c[i]), float(stop), phases={"order_ready": i}))
    return out


# ---------------------------------------------------------------- R3: daily short-term mean reversion
def detect_daily_mr(ctx: Context, p: dict) -> list[Setup]:
    """Close at a new N-day closing low (high) -> long (short), optionally only with the SMA200 trend."""
    b = ctx.bars["D"]
    n, filt = p.get("n", 5), p["filter"]
    a = ctx.atr("D", 20)
    m200 = ctx.sma("D", 200)
    out = []
    for i in range(n + 1, len(b)):
        if np.isnan(a[i]):
            continue
        lo, hi = b.c[i - n : i].min(), b.c[i - n : i].max()
        if b.c[i] < lo and (filt == "none" or (not np.isnan(m200[i]) and b.c[i] > m200[i])):
            out.append(Setup(i, 1, "market", float(b.c[i]), float(b.c[i] - 2 * a[i]), phases={"order_ready": i}))
        elif b.c[i] > hi and (filt == "none" or (not np.isnan(m200[i]) and b.c[i] < m200[i])):
            out.append(Setup(i, -1, "market", float(b.c[i]), float(b.c[i] + 2 * a[i]), phases={"order_ready": i}))
    return out


# ---------------------------------------------------------------- O5 time-series momentum (daily)
def detect_tsmom(ctx: Context, p: dict) -> list[Setup]:
    b = ctx.bars["D"]
    lb, hold = p["lookback"], p["hold"]
    a = ctx.atr("D", 20)
    out = []
    for i in range(lb, len(b)):
        if i % hold != 0 or np.isnan(a[i]):
            continue
        d = 1 if b.c[i] > b.c[i - lb] else -1
        k = float(p.get("stop_atr", 2.0))
        out.append(
            Setup(i, d, "market", float(b.c[i]), float(b.c[i] - d * k * a[i]), phases={"trigger": i, "order_ready": i})
        )
    return out


# ------------------------------------------------------- R29: Marko v4 (H4 IRL -> ERL bias, CISD + SMT on M15/M30/M5)
V4_TFS = (("M15", 900), ("M30", 1800), ("M5", 300))  # priority on a tie (same M5 bar)
V4_WINDOW_S = 3 * 3600
V4_SMT_LOOKBACK = 20
V4_KILLZONES = {"ldn_ny": ((8.0, 11.0), (13.0, 16.0))}  # round 30: Zagreb time, London 08-11 and New York 13-16


def v4_killzone_end(kz: str | None, zg_hour: float) -> float | None:
    """End hour of the killzone containing a bar that closes at ``zg_hour`` (None = outside every killzone)."""
    for a, e in V4_KILLZONES.get(kz or "", ()):
        if a < zg_hour <= e:
            return e
    return None


def qt_quarters(ny_hour: float) -> tuple[int, int]:
    """Quarterly Theory position (display only): daily cycle from 18:00 New York in 6 h quarters, and the 90-minute
    quarter inside that 6 h block."""
    rel = (ny_hour - 18.0) % 24.0
    return int(rel // 6.0) + 1, int((rel % 6.0) // 1.5) + 1


class _Agg:
    """Higher-TF bars built from M5 (bucket = open time // seconds); ``last`` = M5 index that closes each bucket."""

    def __init__(self, b: Bars, sec: int) -> None:
        bid = b.t // sec
        first = np.flatnonzero(np.r_[True, bid[1:] != bid[:-1]])
        last = np.r_[first[1:] - 1, len(bid) - 1]
        self.bid, self.first, self.last = bid[first], first, last
        self.o = b.o[first]
        self.c = b.c[last]
        self.h = np.maximum.reduceat(b.h, first)
        self.l = np.minimum.reduceat(b.l, first)  # noqa: E741
        complete_last = len(bid) and b.ct[last[-1]] >= (self.bid[-1] + 1) * sec
        self.last_ok = len(first) - 1 if complete_last else len(first) - 2  # the newest bucket may still be forming

    def __len__(self) -> int:
        return len(self.first)

    def at(self, i: int) -> int:
        """Bucket containing M5 bar i."""
        return int(np.searchsorted(self.first, i, side="right")) - 1


def _v4_aggs(ctx: Context) -> dict[str, _Agg]:
    def build() -> dict[str, _Agg]:
        b = ctx.bars["M5"]
        return {name: _Agg(b, sec) for name, sec in V4_TFS}

    return ctx.cached(("v4_aggs",), build)


def v4_smt(a: _Agg, p: _Agg, s: int, k: int, d: int, lookback: int = V4_SMT_LOOKBACK) -> bool:
    """SMT between the touch bucket s and the CISD bucket k: exactly one of the pair breaks the extreme of the
    ``lookback`` buckets before the touch (lows for longs, highs for shorts)."""
    if s < lookback:
        return False
    ps = int(np.searchsorted(p.bid, a.bid[s], side="left"))
    pk = int(np.searchsorted(p.bid, a.bid[k], side="right")) - 1
    if ps < lookback or pk < ps:
        return False
    if d > 0:
        ours = a.l[s : k + 1].min() < a.l[s - lookback : s].min()
        peer = p.l[ps : pk + 1].min() < p.l[ps - lookback : ps].min()
    else:
        ours = a.h[s : k + 1].max() > a.h[s - lookback : s].max()
        peer = p.h[ps : pk + 1].max() > p.h[ps - lookback : ps].max()
    return bool(ours != peer)


def v4_fvg_events(ctx: Context) -> list[tuple[int, int, float, float, float | None]]:
    """Every H4 FVG as (k, direction, bottom, top, ERL) - ERL = nearest unswept confirmed H4 swing in the direction,
    known at the close of bar k (None = no external liquidity -> no bias)."""

    def build():
        hb = ctx.bars["H4"]
        bull, bear = ctx.fvgs("H4")
        tracker = LiquidityTracker(hb, ctx.swings("H4"), 120)
        out = []
        for kk in np.flatnonzero(bull | bear):
            k = int(kk)
            d = 1 if bull[k] else -1
            erl = tracker.above(k + 1) if d > 0 else tracker.below(k + 1)
            bot, top = (float(hb.h[k - 2]), float(hb.l[k])) if d > 0 else (float(hb.h[k]), float(hb.l[k - 2]))
            out.append((k, d, bot, top, None if erl is None else float(erl)))
        return out

    return ctx.cached(("v4_events",), build)


def detect_marko_v4(ctx: Context, p: dict) -> list[Setup]:
    """Marko v4 (round 29, docs/EXPERIMENTS.md): newest H4 FVG = bias, valid only from the FVG (IRL) to the first
    external liquidity (ERL). First touch of the FVG -> within 3 h a wick-CISD with SMT on M15, else M30, else M5
    (first confirmed; tie -> M15 > M30 > M5) -> limit at the CISD level, SL beyond the extreme since the touch, TP = ERL
    (R:R >= 1). One trade per FVG at most."""
    if ctx.peer is None or "M5" not in ctx.peer.bars:
        return []
    b = ctx.bars["M5"]
    if len(b) < 50:
        return []
    hb = ctx.bars["H4"]
    hidx = ctx.hidx("M5", "H4")
    kz = p.get("kz")
    aggs, paggs = _v4_aggs(ctx), _v4_aggs(ctx.peer)
    events = v4_fvg_events(ctx)
    act = np.searchsorted(hidx, [e[0] for e in events], side="left")  # first M5 bar that knows the FVG
    out: list[Setup] = []
    n = len(b)
    for ei, (k, d, bot, top, erl) in enumerate(events):
        a0 = int(act[ei])
        end = int(act[ei + 1]) - 1 if ei + 1 < len(events) else n - 1  # a newer H4 FVG replaces this bias
        if erl is None or a0 >= n or end < a0:
            continue
        seg = slice(a0, end + 1)
        touch = (b.l[seg] <= top) if d > 0 else (b.h[seg] >= bot)
        erl_hit = (b.h[seg] >= erl) if d > 0 else (b.l[seg] <= erl)
        hs = hidx[seg]
        hclose = hb.c[np.maximum(hs, 0)]
        inval = (hs > k) & ((hclose < bot) if d > 0 else (hclose > top))
        stop_bias = erl_hit | inval

        def first(mask: np.ndarray) -> int:
            nz = np.flatnonzero(mask)
            return int(nz[0]) if len(nz) else -1

        t_rel, s_rel = first(touch), first(stop_bias)
        if t_rel < 0 or (0 <= s_rel <= t_rel):
            continue  # never touched, or the bias ended (ERL taken / FVG invalidated) before the touch
        ti = a0 + t_rel
        w_end = int(np.searchsorted(b.ct, b.t[ti] + V4_WINDOW_S, side="right")) - 1
        if s_rel > t_rel:
            w_end = min(w_end, a0 + s_rel - 1)  # ERL taken or FVG invalidated: no entry after that
        w_end = min(w_end, n - 1)
        best = None
        for name, _sec in V4_TFS:
            a, pa = aggs[name], paggs[name]
            s = a.at(ti)
            last = min(a.at(w_end), a.last_ok)
            if a.last[last] > w_end:
                last -= 1  # bucket not closed inside the window
            start = s
            while start <= last:
                res = wick_cisd(a, start, d, window=last - start + 1, last=last)  # type: ignore[arg-type]
                if res is None:
                    break
                kc, level, _ext = res
                known = int(a.last[kc])
                in_kz = kz is None or v4_killzone_end(kz, float(b.zg_hour[known])) is not None
                if in_kz and v4_smt(a, pa, s, kc, d):
                    if best is None or known < best[0]:
                        best = (known, name, float(level))
                    break
                start = kc + 1
        if best is None:
            continue
        known, name, level = best
        ext = float(b.l[ti : known + 1].min()) if d > 0 else float(b.h[ti : known + 1].max())
        risk = (level - ext) * d
        if risk <= 0 or risk < 2.0 * ctx.cost.round_trip or (erl - level) * d < risk:
            continue
        out.append(
            Setup(
                known,
                d,
                "limit",
                level,
                ext,
                target_hint=erl,
                phases={"zone_touched": ti, "order_ready": known},
                meta={
                    "zone": ("H4", k, bot, top),
                    "erl": erl,
                    "cisd": level,
                    "cisd_tf": name,
                    "min_rr": 1.0,
                    "qt": qt_quarters(float(b.ny_hour[known]) - 5 / 60),
                    **({"window_end_hour": v4_killzone_end(kz, float(b.zg_hour[known]))} if kz else {}),
                },
            )
        )
    out.sort(key=lambda s: s.i)
    return out
