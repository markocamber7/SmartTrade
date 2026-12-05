"""Pre-registered experiment grids (docs/EXPERIMENTS.md). Never edit a round after it was run."""

from __future__ import annotations

from itertools import product

from engine.strategies.registry import StrategyConfig


def grid(family: str, **axes) -> list[StrategyConfig]:
    keys = list(axes)
    return [StrategyConfig(family, dict(zip(keys, vals, strict=True))) for vals in product(*axes.values())]


TF = ["M5", "M15"]
EXITS = ["rr2", "liq"]
BE = [False, True]

ROUND1: list[StrategyConfig] = (
    grid("fvg_trend", tf=TF, htf=["H1", "H4"], session=["zg", "all"], exit=EXITS, be=BE)  # 32
    + grid("sweep_cisd", tf=TF, htf=["H1", "H4"], session=["zg", "all"], exit=EXITS, be=BE)  # 32
    + grid("ict_combo", tf=TF, htf=["H1", "H4"], session=["zg", "all"], exit=EXITS, be=BE)  # 32
    + grid("asia_sweep", tf=TF, htf=["none", "H4"], session=["london", "zg"], exit=EXITS, be=BE)  # 32
    + grid("pdhl_sweep", tf=TF, htf=["none", "H4"], session=["zg", "ny_am"], exit=EXITS, be=BE)  # 32
    + grid("smt_sweep", tf=TF, htf=["H1"], session=["zg", "all"], exit=EXITS, be=BE)  # 16
    + grid("silver_bullet", tf=["M5"], htf=["none", "H1"], window=["sb_am", "sb_all"], exit=EXITS, be=BE)  # 16
    + grid("crt", tf=["M15"], htf_c=["H1", "H4", "D"], session=["zg", "all"], exit=["crt", "rr2"], be=BE)  # 24
    + grid("turtle_soup", tf=["M15", "H1"], session=["zg", "all"], exit=EXITS, be=BE)  # 16
    + grid("donchian", tf=["H1", "H4"], n=[20, 55], htf=["none", "D"], exit=["rr3", "trail"], be=[False])  # 16
    + grid("bollinger", tf=["M15", "H1"], z=[2.0, 2.5], session=["zg", "all"], exit=["mid", "rr1.5"], be=[False])  # 16
    + grid("orb", tf=TF, range_min=[30, 60], exit=["rr2", "time"], be=BE)  # 16
    + grid("nr7", tf=["H1"], htf_c=["D", "H4"], htf=["none", "D"], exit=["rr2", "trail"], be=BE)  # 16
    + grid("tsmom", lookback=[20, 60, 120], hold=[3, 5], exit=["time"], be=[False])  # 6
)

# Marko's ICT strategy as described (H1 FVG zone in trend -> M5 sweep -> CISD, 09-16 Zagreb, target = nearest swing
# with RR >= 2, no BE, no partial). It is part of ROUND1 and is the strategy the app ships if nothing passes.
ICT_USER = StrategyConfig("ict_combo", dict(tf="M5", htf="H1", session="zg", exit="liq", be=False))

# ---- Round 2 (pre-registered after round 1 on train+val only; docs/EXPERIMENTS.md "Krug 2")
_MGMT_TF = dict(tf=["M15"], htf=["H4"], session=["zg"])
ROUND2: list[StrategyConfig] = (
    # A) trade management study requested by Marko: partial TP 50 % at 1R, minimum FVG size 0.5 x ATR
    grid("sweep_cisd", **_MGMT_TF, exit=EXITS, be=BE, partial=[True])  # 4
    + grid("ict_combo", **_MGMT_TF, exit=EXITS, be=BE, partial=[True])  # 4
    + grid("pdhl_sweep", **_MGMT_TF, exit=EXITS, be=BE, partial=[True])  # 4
    + grid("fvg_trend", **_MGMT_TF, exit=EXITS, be=BE, partial=[True], min_zone=[0.0])  # 4
    + grid("fvg_trend", **_MGMT_TF, exit=EXITS, be=BE, partial=[False, True], min_zone=[0.5])  # 8
    + grid("ict_combo", tf=["M5"], htf=["H1"], session=["zg"], exit=["liq"], be=BE, partial=[True])  # 2
    # B) ICT ideas on higher timeframes (stops large relative to costs), multi-day holds
    + grid("fvg_trend", tf=["H1"], htf=["H4", "D"], session=["all"], exit=EXITS, be=BE)  # 8
    + grid("sweep_cisd", tf=["H1"], htf=["H4", "D"], session=["all"], exit=EXITS, be=BE)  # 8
    + grid("ict_combo", tf=["M15", "H1"], htf=["D"], session=["all"], exit=EXITS, be=BE)  # 8
    + grid("crt", tf=["H1"], htf_c=["H4", "D"], session=["all"], exit=["crt", "rr2"], be=[False])  # 4
    # C) trend following variants
    + grid("donchian", tf=["D"], n=[20, 55], htf=["none"], exit=["trail", "rr3"], be=[False])  # 4
    + grid("ma_cross", tf=["H4", "D"], fast=[10, 20], slow=[50, 100], exit=["trail"], be=[False])  # 8
    + grid("tsmom", lookback=[10, 40, 250], hold=[3, 5], exit=["time"], be=[False])  # 6
    + grid("tsmom", lookback=[20, 60], hold=[3, 5], stop_atr=[5.0], exit=["time"], be=[False])  # 4
    # D) new idea: Asia session direction at 09:00 Zagreb, follow or fade, exit by 16:00
    + grid("asia_dir", tf=["M15"], mode=["follow", "fade"], exit=["rr1.5", "time"], be=[False])  # 4
)

# ---- Round 3 (final; pre-registered after round 2 on train+val only; docs/EXPERIMENTS.md "Krug 3")
ROUND3: list[StrategyConfig] = (
    # A) trend / momentum: more trades and longer channels
    grid("tsmom", lookback=[5, 10, 20], hold=[1, 2], exit=["time"], be=[False])  # 6
    + grid("donchian", tf=["H4"], n=[55, 100], htf=["none", "D"], exit=["rr4"], be=[False])  # 4
    + grid("donchian", tf=["H4"], n=[100], htf=["none"], exit=["rr3", "trail"], be=[False])  # 2
    + grid("nr7", tf=["M15"], htf_c=["H4"], htf=["D"], exit=["trail", "rr3"], be=[False])  # 2
    + grid("nr7", tf=["H1"], htf_c=["H4"], htf=["D"], exit=["rr3"], be=[False])  # 1
    + grid("ma_cross", tf=["H4"], fast=[20, 50], slow=[200], exit=["trail"], be=[False])  # 2
    # B) ICT with a limit entry at the CISD level (cheaper execution than market)
    + grid("sweep_cisd", tf=["M15"], htf=["H4"], session=["zg", "all"], exit=EXITS, be=[False], entry=["limit"])  # 4
    + grid("ict_combo", tf=["M15"], htf=["H4"], session=["zg", "all"], exit=EXITS, be=[False], entry=["limit"])  # 4
    + grid("pdhl_sweep", tf=["M15"], htf=["none"], session=["zg", "all"], exit=EXITS, be=[False], entry=["limit"])
    + grid("ict_combo", tf=["M5"], htf=["H1"], session=["zg"], exit=["liq"], be=[False], entry=["limit"])  # 1
    # C) London breakout of the Asia range
    + grid("asia_breakout", tf=["M15"], stop=["opposite", "mid"], exit=["rr1", "rr2", "time"], be=[False])  # 6
    # D) daily short-term mean reversion
    + grid("daily_mr", filter=["sma200", "none"], hold=[2, 5], exit=["time"], be=[False])  # 4
)

# ---- Round 4 (added on Marko's explicit request after the search ended; rules from his interview, not from data)
ROUND4: list[StrategyConfig] = grid(
    "ict_marko", tf=["M5", "M15"], zones=["all", "h4h1"], session=["zg"], exit=["htf_liq"], be=[False]
)  # 4
ICT_MARKO = StrategyConfig("ict_marko", dict(tf="M5", zones="all", session="zg", exit="htf_liq", be=False))

# ---- Round 5 (overnight, Marko's request): principled one-change reformulations of ICT_MARKO on FX
_B = dict(tf="M5", zones="all", session="zg", exit="htf_liq", be=False)


def _v(**kw) -> StrategyConfig:
    return StrategyConfig("ict_marko", {**_B, **kw})


ROUND5: list[StrategyConfig] = [
    _v(zones="dw"),
    _v(zones="h4"),
    _v(zones="h1"),
    _v(confl=2),
    _v(entry="market"),
    _v(stop="zone"),
    _v(min_rr=3.0),
    _v(min_risk_mult=6.0),
    _v(session="zg_am"),
    _v(session="zg_ny"),
    _v(one_per_day=True),
    _v(smt=False),
    _v(tf="M15", zones="dw"),
    _v(tf="M15", confl=2),
    _v(tf="M15", stop="zone"),
    _v(tf="M15", stop="zone", min_rr=3.0),
]  # 16

# ---- Round 6 (crypto, Binance M5 with taker-buy volume = order flow). Evaluated with lab.crypto.
ROUND6: list[StrategyConfig] = (
    grid(
        "ict_marko",
        tf=["M5", "M15"],
        zones=["all", "dw"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        market=["crypto"],
    )  # A: Marko v2 ported (SMT = BTC vs ETH)
    + grid(
        "ict_marko",
        tf=["M5", "M15"],
        zones=["all"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd", "delta_div"],
        market=["crypto"],
    )  # B: + order-flow confirmation
    + grid(
        "ict_marko",
        tf=["M15"],
        zones=["dw"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd", "delta_div"],
        market=["crypto"],
    )
    + grid(
        "ict_marko",
        tf=["M5", "M15"],
        zones=["dw"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        min_risk_mult=[6.0],
        of=["none", "delta_div"],
        market=["crypto"],
    )  # C: direction suggested by FX round 5
    + grid("cvd_div", tf=["M5", "M15"], session=["all"], exit=["rr2", "htf_liq"], be=[False])  # D1
    + grid("delta_climax", tf=["M5", "M15"], session=["all"], exit=["rr1.5", "rr2"], be=[False])  # D2
    + grid("cvd_trend", tf=["H1", "H4"], exit=["trail"], be=[False])  # D3
)  # 24
ICT_MARKO_CRYPTO = StrategyConfig(
    "ict_marko", dict(tf="M5", zones="all", session="zg", exit="htf_liq", be=False, market="crypto")
)

# ---- Round 7 (final crypto round; directions from round-6 train+val only)
ROUND7: list[StrategyConfig] = (
    grid("cvd_trend", tf=["H4", "D"], n=[15, 30, 60], cvd=[True, False], exit=["trail"], be=[False])  # 12 (n=30/H4/cvd
    # duplicates a round-6 config by definition -> same id is skipped by all_configs_through)
    + grid(
        "ict_marko",
        tf=["M15"],
        zones=["h4h1"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd"],
        market=["crypto"],
    )
    + grid(
        "ict_marko",
        tf=["M15"],
        zones=["all"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd"],
        confl=[2],
        market=["crypto"],
    )
    + grid(
        "ict_marko",
        tf=["M15"],
        zones=["all"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd"],
        one_per_day=[True],
        market=["crypto"],
    )
    + grid(
        "ict_marko",
        tf=["M15"],
        zones=["all"],
        session=["zg"],
        exit=["htf_liq"],
        be=[False],
        of=["delta_cisd"],
        smt=[False],
        market=["crypto"],
    )
)

# ---- Round 8 (Marko's request): ICT_MARKO with a fixed 1:2 target instead of the next HTF liquidity
ROUND8: list[StrategyConfig] = [
    StrategyConfig("ict_marko", dict(tf=tf, zones="all", session="zg", exit="rr2", be=False, tp="fixed"))
    for tf in ("M5", "M15")
]

# ---- Round 9 (last; budget reaches 500): sweep-vs-breakout rules on both Marko variants
_SWEEP_RULES = [
    "close_back",
    "reject_wick",
    "shallow",
    "fast",
    "displacement",
    "no_close_beyond",
    "close_shallow",
    "strict",
]
ROUND9: list[StrategyConfig] = [
    StrategyConfig("ict_marko", {**base, "sweep_rule": r})
    for base in (
        dict(tf="M5", zones="all", session="zg", exit="htf_liq", be=False),
        dict(tf="M15", zones="all", session="zg", exit="rr2", be=False, tp="fixed"),
    )
    for r in _SWEEP_RULES
]  # 16

# ---- Round 10 (Marko's v3 rules from the trade review, 2026-12-01; outside the original 500 budget, on his request)
ROUND10: list[StrategyConfig] = [
    StrategyConfig("ict_marko_v3", {**dict(tf=tf, session="zg", be=False), **tp})
    for tf in ("M5", "M15")
    for tp in (dict(exit="rr2", tp="fixed"), dict(exit="rr3", tp="fixed"), dict(exit="htf_liq"))
]  # 6

# ---- Round 11 (Marko v3.1: his wick-CISD + first-liquidity TP; 2026-12-01)
ROUND11: list[StrategyConfig] = [
    StrategyConfig("ict_marko_v31", {**dict(tf=tf, session="zg", be=False), **tp})
    for tf in ("M5", "M15")
    for tp in (dict(exit="htf_liq", tp="first"), dict(exit="rr2", tp="fixed"), dict(exit="rr3", tp="fixed"))
]  # 6

# ---- Round 12 (Marko v3.2 = v3.1 + "clean trade": fresh zone, first visit, first 09-16 session, one trade per zone)
ROUND12: list[StrategyConfig] = [
    StrategyConfig("ict_marko_v31", {**dict(tf=tf, session="zg", be=False, clean=True), **tp})
    for tf in ("M5", "M15")
    for tp in (dict(exit="htf_liq", tp="first"), dict(exit="rr2", tp="fixed"), dict(exit="rr3", tp="fixed"))
]  # 6

# ---- Round 13 (overnight, Marko's request: "find the best variant of my strategy"): systematic v3.1 grid
ROUND13: list[StrategyConfig] = [
    StrategyConfig(
        "ict_marko_v31",
        {**dict(tf=tf, session=sess, be=False, clean=clean, cisd_window=w, smt=smt, narrative=narr), **tp},
    )
    for tf in ("M5", "M15")
    for clean in (False, True)
    for tp in (dict(exit="htf_liq", tp="first"), dict(exit="rr2", tp="fixed"))
    for w in (6, 24)
    for sess in ("zg", "all")
    for smt in (True, False)
    for narr in (True, False)
]  # 128

# ---- Round 15 (Marko's 2nd video review: sweep must take SIGNIFICANT (H1 swing) liquidity, may poke through the zone)
ROUND15: list[StrategyConfig] = [
    StrategyConfig("ict_marko_v31", {**dict(tf=tf, session=sess, be=False, clean=clean, liq="H1", zone_mode=zm), **tp})
    for tf in ("M5", "M15")
    for clean in (False, True)
    for tp in (dict(exit="htf_liq", tp="first"), dict(exit="rr2", tp="fixed"))
    for sess in ("zg", "all")
    for zm in ("inside", "recent")
]  # 32 (run on FX, BTC/ETH and gold/PAXG without SMT)
ROUND15_GOLD: list[StrategyConfig] = [StrategyConfig(c.family, {**c.params, "smt": False}) for c in ROUND15]

# ---- Round 20 (Quarterly Theory, Daye: Q1 accumulation, Q2 manipulation sweep, reclaim of the true open)
ROUND20: list[StrategyConfig] = [
    StrategyConfig("quarterly", dict(tf=tf, model=m, entry=e, exit=x, be=False))
    for tf in ("M5", "M15")
    for m in ("ny_am", "london", "daily")
    for e in ("true_open", "cisd")
    for x in ("range", "rr2", "rr3")
]  # 36 (FX, gold, BTC/ETH)
ROUND20_OF: list[StrategyConfig] = [
    StrategyConfig("quarterly", dict(tf="M5", model=m, entry=e, exit=x, be=False, of="delta"))
    for m in ("ny_am", "london", "daily")
    for e in ("true_open", "cisd")
    for x in ("range", "rr2", "rr3")
]  # 18 orderflow-confirmed (needs volume: gold PAXG, BTC/ETH only)

# ---- Round 22 (opening range breakout: Zarattini & Aziz 2023 first-candle rule + classic breakout)
ROUND22: list[StrategyConfig] = [
    StrategyConfig("orb2", dict(tf="M5", session=s, rule="first_candle", range_min=m, exit=x, be=False))
    for s in ("ny_open", "ny_fx", "london")
    for m in (5, 15, 30)
    for x in ("rr10", "rr2", "rr3", "time")
] + [
    StrategyConfig("orb2", dict(tf="M5", session=s, rule="breakout", range_min=m, stop=st, exit=x, be=False))
    for s in ("ny_open", "ny_fx", "london")
    for m in (5, 15, 30)
    for st in ("range", "mid")
    for x in ("rr10", "rr2", "rr3", "time")
]  # 36 + 72 = 108 (FX, gold, BTC/ETH)

# ---- Round 23 (mentor models: ICT 2022 / OTE / MMXM / Judas / Power of 3 / CRT+CISD, variants + combinations)
ROUND23: list[StrategyConfig] = (
    grid(
        "ict2022",
        tf=["M5"],
        session=["ny_am", "london"],
        liq=["swing", "pdhl", "asia"],
        entry=["fvg", "ote"],
        htf=["none", "H4"],
        exit=["rr2", "liq"],
        be=[False],
    )  # 48
    + grid(
        "ict2022",
        tf=["M15"],
        session=["all"],
        liq=["H1", "H4"],
        entry=["fvg", "ote"],
        htf=["none", "D"],
        target=["origin"],
        exit=["htf_liq"],
        be=[False],
    )  # 8  (MMXM approximation)
    + grid(
        "judas",
        tf=["M15"],
        window=["london", "ny_am", "both"],
        bias=["none", "D", "pd"],
        exit=["rr2", "rr3", "time"],
        be=[False],
    )  # 27
    + grid(
        "judas",
        tf=["M15"],
        window=["london", "ny_am", "both"],
        bias=["D", "pd"],
        target=["pdhl"],
        exit=["range"],
        be=[False],
    )  # 6  (Power of 3: target previous day high/low)
    + grid(
        "crt_cisd", tf=["M5", "M15"], htf_c=["H1", "H4"], session=["all", "zg"], exit=["crt", "rr2"], be=[False]
    )  # 16
    # combinations: the same models + the daily-bias filter learned from manual trades
    + grid(
        "ict2022",
        tf=["M5"],
        session=["ny_am", "london"],
        liq=["pdhl", "asia"],
        entry=["fvg"],
        htf=["none"],
        exit=["rr2"],
        be=[False],
        f_dbias=[True],
    )  # 4
    + grid(
        "crt_cisd", tf=["M15"], htf_c=["H1", "H4"], session=["all"], exit=["crt", "rr2"], be=[False], f_dbias=[True]
    )  # 4
)  # 113

ROUNDS: dict[int, list[StrategyConfig]] = {
    1: ROUND1,
    2: ROUND2,
    3: ROUND3,
    4: ROUND4,
    5: ROUND5,
    6: ROUND6,
    7: ROUND7,
    8: ROUND8,
    9: ROUND9,
    10: ROUND10,
    11: ROUND11,
    12: ROUND12,
    13: ROUND13,
    14: [],
    15: ROUND15,
    16: ROUND15_GOLD,
    20: ROUND20,
    21: ROUND20_OF,
    22: ROUND22,
    23: ROUND23,
}


def all_configs_through(round_no: int) -> list[StrategyConfig]:
    out: list[StrategyConfig] = []
    seen: set[str] = set()
    for r in sorted(ROUNDS):
        if r > round_no:
            break
        for c in ROUNDS[r]:
            if c.id not in seen:
                seen.add(c.id)
                out.append(c)
    return out


assert ICT_USER.id in {c.id for c in ROUND1}
