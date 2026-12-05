"""Strategy registry: config -> signals. Used identically by the backtest lab and the live engine."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from engine.features import liquidity_target
from engine.signals import Signal
from engine.strategies import families as F
from engine.strategies import mentors as M
from engine.strategies.context import Context

# Parameters that only affect exits / management (detection is cached across them).
MGMT_KEYS = {"exit", "be", "partial", "min_rr"}

BARS_PER_DAY = {"M5": 288, "M15": 96, "H1": 24, "H4": 6, "D": 1}


def _intraday_ltf(p: dict) -> bool:
    return p["tf"] in ("M5", "M15")


@dataclass(frozen=True)
class FamilySpec:
    name: str
    detect: Callable[[Context, dict], list[F.Setup]]
    entry_tf: Callable[[dict], str]
    intraday: Callable[[dict], bool]
    hold_days: float = 1.0
    expiry_bars: int = 12
    description: str = ""


FAMILIES: dict[str, FamilySpec] = {
    "fvg_trend": FamilySpec(
        "fvg_trend",
        F.detect_fvg_trend,
        lambda p: p["tf"],
        _intraday_ltf,
        hold_days=3.0,
        description="FVG u smjeru HTF trenda, limit na rubu zone, SL iza C1",
    ),
    "sweep_cisd": FamilySpec(
        "sweep_cisd",
        F.detect_sweep_cisd,
        lambda p: p["tf"],
        _intraday_ltf,
        hold_days=3.0,
        description="C1 → sweep swing likvidnosti → CISD, ulaz na zatvaranju",
    ),
    "asia_sweep": FamilySpec(
        "asia_sweep",
        F.detect_asia_sweep,
        lambda p: p["tf"],
        lambda p: True,
        description="Sweep Asia raspona (19–24 NY) pa CISD",
    ),
    "pdhl_sweep": FamilySpec(
        "pdhl_sweep", F.detect_pdhl_sweep, lambda p: p["tf"], lambda p: True, description="Sweep PDH/PDL pa CISD"
    ),
    "smt_sweep": FamilySpec(
        "smt_sweep",
        F.detect_smt_sweep,
        lambda p: p["tf"],
        lambda p: True,
        description="Sweep 20-bar ekstrema uz SMT divergenciju s EURUSD/GBPUSD pa CISD",
    ),
    "ict_combo": FamilySpec(
        "ict_combo",
        F.detect_ict_combo,
        lambda p: p["tf"],
        _intraday_ltf,
        hold_days=3.0,
        description="HTF FVG zona dodirnuta → LTF sweep → CISD (Markova ICT strategija)",
    ),
    "silver_bullet": FamilySpec(
        "silver_bullet",
        F.detect_silver_bullet,
        lambda p: p["tf"],
        lambda p: True,
        expiry_bars=6,
        description="Silver Bullet: FVG u prozoru nakon sweepa",
    ),
    "crt": FamilySpec(
        "crt",
        F.detect_crt,
        lambda p: p["tf"],
        lambda p: p["htf_c"] == "H1",
        hold_days=3.0,
        description="Candle Range Theory: C2 sweep C1 i zatvaranje unutra",
    ),
    "turtle_soup": FamilySpec(
        "turtle_soup",
        F.detect_turtle_soup,
        lambda p: p["tf"],
        lambda p: p["tf"] != "H1",
        hold_days=2.0,
        description="Turtle Soup: lažni proboj 20-bar ekstrema",
    ),
    "donchian": FamilySpec(
        "donchian",
        F.detect_donchian,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=20.0,
        description="Donchian proboj (trend-following)",
    ),
    "bollinger": FamilySpec(
        "bollinger",
        F.detect_bollinger,
        lambda p: p["tf"],
        lambda p: p["tf"] != "H1",
        hold_days=2.0,
        description="Bollinger povratak sredini (mean reversion)",
    ),
    "orb": FamilySpec(
        "orb",
        F.detect_orb,
        lambda p: p["tf"],
        lambda p: True,
        description="Proboj raspona otvaranja od 09:00 po Zagrebu",
    ),
    "orb2": FamilySpec(
        "orb2",
        F.detect_orb2,
        lambda p: p["tf"],
        lambda p: True,
        description="Opening range breakout na otvaranju sesije (Zarattini & Aziz 2023 i klasični proboj)",
    ),
    "nr7": FamilySpec(
        "nr7",
        F.detect_nr7,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=5.0,
        description="NR7 kompresija volatilnosti pa proboj",
    ),
    "ma_cross": FamilySpec(
        "ma_cross",
        F.detect_ma_cross,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=30.0,
        description="Križanje pomičnih prosjeka (trend-following)",
    ),
    "asia_dir": FamilySpec(
        "asia_dir",
        F.detect_asia_dir,
        lambda p: p["tf"],
        lambda p: True,
        description="Smjer Asia sesije u 09:00 po Zagrebu: prati ili suprotno, izlaz do 16:00",
    ),
    "asia_breakout": FamilySpec(
        "asia_breakout",
        F.detect_asia_breakout,
        lambda p: p["tf"],
        lambda p: True,
        description="London proboj Asia raspona (02–05 NY)",
    ),
    "daily_mr": FamilySpec(
        "daily_mr",
        F.detect_daily_mr,
        lambda p: "D",
        lambda p: False,
        description="Dnevni povratak: zatvaranje na novom 5-dnevnom ekstremu, izlaz po vremenu",
    ),
    "ict_marko": FamilySpec(
        "ict_marko",
        F.detect_ict_marko,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=5.0,
        description="Markova strategija: najnoviji FVG na W/D/H4/H1 u trendu → ulazak u zonu → sweep + SMT + CISD → "
        "limit na CISD, TP sljedeća HTF likvidnost",
    ),
    "cvd_div": FamilySpec(
        "cvd_div",
        F.detect_cvd_div,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=2.0,
        description="Orderflow: novi ekstrem cijene bez potvrde kumulativne delte (divergencija)",
    ),
    "delta_climax": FamilySpec(
        "delta_climax",
        F.detect_delta_climax,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=1.0,
        description="Orderflow: ekstremna delta koju cijena odbije (apsorpcija)",
    ),
    "cvd_trend": FamilySpec(
        "cvd_trend",
        F.detect_cvd_trend,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=20.0,
        description="Orderflow: trend cijene i kumulativne delte se poklope",
    ),
    "ict_marko_v3": FamilySpec(
        "ict_marko_v3",
        F.detect_ict_marko_v3,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=5.0,
        description="Markova v3: prioritet većeg TF FVG-a, narativ (CISD/struktura) na mapiranom TF-u, "
        "entry sweep + SMT + CISD",
    ),
    "ict_marko_v31": FamilySpec(
        "ict_marko_v31",
        F.detect_ict_marko_v31,
        lambda p: p["tf"],
        lambda p: False,
        hold_days=5.0,
        description="Markova v3.1: v3 + njegov CISD (sweep prethodne svijeće fitiljem, zatvaranje tijelom iza nje), "
        "TP prvi liquidity",
    ),
    "marko_v4": FamilySpec(
        "marko_v4",
        F.detect_marko_v4,
        lambda p: "M5",
        lambda p: False,
        hold_days=5.0,
        expiry_bars=12,
        description="Markova v4: najnoviji H4 FVG = bias samo do prve vanjske likvidnosti (IRL → ERL); "
        "prvi dodir FVG-a → CISD + SMT na M15, M30 ili M5 u 3 h; limit na CISD, SL iza ekstrema, TP = ERL",
    ),
    "quarterly": FamilySpec(
        "quarterly",
        F.detect_quarterly,
        lambda p: p["tf"],
        lambda p: p["model"] != "daily",
        hold_days=1.0,
        description="Quarterly Theory (Daye): Q1 raspon, Q2 sweep, povratak preko true opena, izlaz do kraja ciklusa",
    ),
    "tsmom": FamilySpec(
        "tsmom",
        F.detect_tsmom,
        lambda p: "D",
        lambda p: False,
        hold_days=0.0,
        description="Vremenski momentum na dnevnim svijećama",
    ),
    "ict2022": FamilySpec(
        "ict2022",
        M.detect_ict2022,
        lambda p: p["tf"],
        lambda p: True,
        description="ICT 2022 model: sweep, pomak (MSS) s FVG-om, ulaz FVG/CE/OTE (MMXM varijanta: cilj ishodište)",
    ),
    "judas": FamilySpec(
        "judas",
        M.detect_judas,
        lambda p: p["tf"],
        lambda p: True,
        description="Judas swing / Power of 3: Azija, lažni pomak preko ponoćnog opena, povratak i distribucija",
    ),
    "crt_cisd": FamilySpec(
        "crt_cisd",
        M.detect_crt_cisd,
        lambda p: p["tf"],
        lambda p: p["htf_c"] == "H1",
        hold_days=2.0,
        description="CRT + CISD na nižem TF-u (fraktalni model u stilu TTrades)",
    ),
    "rsi_rev": FamilySpec(
        "rsi_rev",
        M.detect_rsi_rev,
        lambda p: p["tf"],
        lambda p: p["tf"] in ("M5", "M15"),
        hold_days=5.0,
        description="RSI povratak iz prekupljenosti/preprodanosti (opcionalno uz SMA200 trend)",
    ),
    "macd_cross": FamilySpec(
        "macd_cross",
        M.detect_macd_cross,
        lambda p: p["tf"],
        lambda p: p["tf"] in ("M5", "M15"),
        hold_days=5.0,
        description="MACD presjek signalne linije (opcionalno samo na strani nulte linije)",
    ),
}


@dataclass(frozen=True)
class StrategyConfig:
    family: str
    params: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        blob = json.dumps({"f": self.family, **self.params}, sort_keys=True)
        return f"{self.family}-{hashlib.sha1(blob.encode()).hexdigest()[:8]}"

    @property
    def label(self) -> str:
        return self.family + "(" + ", ".join(f"{k}={v}" for k, v in sorted(self.params.items())) + ")"

    def __hash__(self) -> int:
        return hash(self.id)

    @property
    def entry_tf(self) -> str:
        return FAMILIES[self.family].entry_tf(self.params)


def _detect_key(cfg: StrategyConfig) -> tuple:
    return ("detect", cfg.family, tuple(sorted((k, v) for k, v in cfg.params.items() if k not in MGMT_KEYS)))


def detect(ctx: Context, cfg: StrategyConfig) -> list[F.Setup]:
    spec = FAMILIES[cfg.family]
    return ctx.cached(_detect_key(cfg), lambda: spec.detect(ctx, cfg.params))


def finalize(ctx: Context, cfg: StrategyConfig, setups: list[F.Setup]) -> list[Signal]:
    spec = FAMILIES[cfg.family]
    p = cfg.params
    tf = cfg.entry_tf
    b = ctx.bars[tf]
    intraday = spec.intraday(p)
    if spec.name in ("tsmom", "daily_mr"):
        max_hold = int(p["hold"]) - 1  # fill at next open, exit at the close `hold` bars after the decision
    else:
        max_hold = BARS_PER_DAY[tf] if intraday else int(spec.hold_days * BARS_PER_DAY[tf])
    exit_mode = p.get("exit", "rr2")
    a = ctx.atr(tf, 20)
    out: list[Signal] = []
    for s in setups:
        risk = abs(s.entry - s.stop)
        if risk < ctx.min_risk or (s.entry - s.stop) * s.direction <= 0:
            continue
        target: float | None
        trail = None
        if exit_mode.startswith("rr"):
            target = s.entry + s.direction * float(exit_mode[2:]) * risk
        elif exit_mode == "liq":
            target = liquidity_target(ctx.swings(tf), b, s.i, s.direction, s.entry, risk, p.get("min_rr", 2.0))
            if target is None:
                continue
        elif exit_mode in ("crt", "mid", "htf_liq", "range"):
            target = s.target_hint
            if target is None and exit_mode == "htf_liq":  # families that do not set it themselves
                target = F.htf_liquidity_target(ctx, tf, s.i, s.direction, s.entry, risk)
            min_rr = float(s.meta.get("min_rr", 2.0)) if exit_mode == "htf_liq" else 1.0
            if target is None or (target - s.entry) * s.direction < min_rr * risk - 1e-12:
                continue
        elif exit_mode == "trail":
            target = None
            trail = 3.0 * float(a[s.i]) if not np.isnan(a[s.i]) else 3.0 * risk
        elif exit_mode == "time":
            target = None
        else:
            raise ValueError(exit_mode)
        out.append(
            Signal(
                i=s.i,
                direction=s.direction,
                entry_type=s.entry_type,
                entry=s.entry,
                stop=s.stop,
                target=target,
                expiry=spec.expiry_bars,
                max_hold=int(s.meta.get("max_hold", max_hold)),
                exit_at_day_end=intraday,
                be_at_r=1.0 if p.get("be") else None,
                partial_at_r=1.0 if p.get("partial") else None,
                trail_atr=trail,
                window_end_hour=s.meta.get("window_end_hour")
                or (16.0 if p.get("session") == "zg" and s.entry_type == "limit" else None),
                tag=cfg.id,
                meta={"phases": s.phases, **s.meta},
            )
        )
    return out


def apply_filters(ctx: Context, cfg: StrategyConfig, sigs: list[Signal]) -> list[Signal]:
    """Generic filters learned from the user's manual trades (keys starting with "f_"); causal, closed bars only.

    f_hours=[a, b]: signal bar closes between a and b o'clock Zagreb time; f_dbias=True: only in the direction of the
    daily bias (last closed D close vs the middle of the D bar before it); f_min_rr=x: reward/risk to target ≥ x.
    """
    p = cfg.params
    if not any(k.startswith("f_") for k in p):
        return sigs
    b = ctx.bars[cfg.entry_tf]
    hours = p.get("f_hours")
    min_rr = p.get("f_min_rr")
    dbias = None
    if p.get("f_dbias") and "D" in ctx.bars:
        d = ctx.bars["D"]
        k = ctx.hidx(cfg.entry_tf, "D")
        mid_prev = np.full(len(d), np.nan)
        mid_prev[1:] = (d.h[:-1] + d.l[:-1]) / 2
        dir_d = np.where(d.c >= mid_prev, 1, -1)
        dbias = np.where(k >= 1, dir_d[np.clip(k, 0, len(d) - 1)], 0)
    out = []
    for s in sigs:
        if hours is not None and not (hours[0] <= b.zg_hour[s.i] <= hours[1]):
            continue
        if dbias is not None and dbias[s.i] != s.direction:
            continue
        if min_rr is not None and s.target is not None:
            risk = abs(s.entry - s.stop)
            if risk <= 0 or (s.target - s.entry) * s.direction < min_rr * risk - 1e-12:
                continue
        out.append(s)
    return out


def generate_signals(ctx: Context, cfg: StrategyConfig) -> list[Signal]:
    return apply_filters(ctx, cfg, finalize(ctx, cfg, detect(ctx, cfg)))


def live_state(ctx: Context, cfg: StrategyConfig) -> dict:
    """Partial setup state at the newest bar (phase alerts before an order exists). Only ict_combo has phases 1-2."""
    fn = {"ict_combo": F.detect_ict_combo, "ict_marko": F.detect_ict_marko, "ict_marko_v3": F.detect_ict_marko_v3}.get(
        cfg.family
    )
    if fn is None:
        return {}
    state: dict = {}
    fn(ctx, {**cfg.params, "_state_out": state})
    return state
