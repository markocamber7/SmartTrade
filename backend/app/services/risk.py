"""Per-instrument risk score: 30d volatility, 12-month max drawdown, correlation, liquidity.

Every factor comes with "why" and "what would change it" so the score is explainable, not a black box.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

LEVELS = ["Nizak", "Srednji", "Visok"]

# (low/mid boundary, mid/high boundary). Values are documented in docs/DECISIONS.md.
VOL_T = (0.15, 0.35)  # annualised volatility
DD_T = (0.15, 0.35)  # max drawdown over 12 months
CORR_T = (0.5, 0.8)  # correlation with the benchmark / rest of portfolio
LIQ_T = (100e6, 5e6)  # average daily traded value (USD); higher = less risk
WEIGHTS = {"volatility": 2.0, "drawdown": 2.0, "correlation": 1.0, "liquidity": 1.0}
PERIODS_PER_YEAR = {"stock": 252, "etf": 252, "metal": 252, "fx": 260, "index": 252, "crypto": 365}


@dataclass
class Factor:
    key: str
    label: str
    value: float | None
    display: str
    points: int | None  # 0 low, 1 mid, 2 high, None = no data
    why: str
    what_would_change: str


@dataclass
class RiskScore:
    level: str | None
    score: float | None
    factors: list[Factor] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _bucket(value: float, t: tuple[float, float], higher_is_riskier: bool = True) -> int:
    lo, hi = t
    if higher_is_riskier:
        return 0 if value < lo else 1 if value < hi else 2
    return 0 if value >= lo else 1 if value >= hi else 2


def annualised_vol(closes: np.ndarray, periods_per_year: int, window: int = 30) -> float | None:
    if len(closes) < window + 1:
        return None
    r = np.diff(np.log(closes[-(window + 1) :]))
    return float(np.std(r, ddof=1) * np.sqrt(periods_per_year))


def max_drawdown(closes: np.ndarray) -> float | None:
    if len(closes) < 2:
        return None
    peak = np.maximum.accumulate(closes)
    return float(np.max(1 - closes / peak))


def correlation(a: np.ndarray, b: np.ndarray, window: int = 90) -> float | None:
    n = min(len(a), len(b), window + 1)
    if n < 20:
        return None
    ra = np.diff(np.log(a[-n:]))
    rb = np.diff(np.log(b[-n:]))
    if np.std(ra) == 0 or np.std(rb) == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def _pct(v: float) -> str:
    return f"{v * 100:.1f} %".replace(".", ",")


def _vol_factor(vol: float | None) -> Factor:
    if vol is None:
        return Factor(
            "volatility",
            "Volatilnost (30 d)",
            None,
            "nema podataka",
            None,
            "Nema dovoljno dnevnih cijena (treba 31 dan).",
            "Više povijesnih podataka.",
        )
    p = _bucket(vol, VOL_T)
    why = (
        f"Godišnja volatilnost zadnjih 30 dana je {_pct(vol)}; "
        + [
            "cijena se mirno kreće.",
            "uobičajene su dnevne promjene od nekoliko posto.",
            "česti su veliki dnevni skokovi i padovi.",
        ][p]
    )
    change = {
        0: f"Rizik bi porastao kad bi volatilnost prešla {_pct(VOL_T[0])}.",
        1: f"Pala bi na Nizak ispod {_pct(VOL_T[0])}, a porasla na Visok iznad {_pct(VOL_T[1])}.",
        2: f"Pala bi na Srednji kad bi se volatilnost smirila ispod {_pct(VOL_T[1])}.",
    }[p]
    return Factor("volatility", "Volatilnost (30 d)", vol, _pct(vol), p, why, change)


def _dd_factor(dd: float | None) -> Factor:
    if dd is None:
        return Factor(
            "drawdown",
            "Najveći pad (12 mj.)",
            None,
            "nema podataka",
            None,
            "Nema dovoljno povijesti cijena.",
            "Više povijesnih podataka.",
        )
    p = _bucket(dd, DD_T)
    why = f"Od najvišeg vrha u zadnjih 12 mjeseci cijena je u jednom trenutku pala {_pct(dd)}."
    change = {
        0: f"Porastao bi kad bi pad od vrha prešao {_pct(DD_T[0])}.",
        1: f"Nizak bi bio uz pad manji od {_pct(DD_T[0])}; Visok uz pad veći od {_pct(DD_T[1])}.",
        2: "Spustio bi se tek kad stari pad izađe iz 12-mjesečnog prozora, a novi padovi ostanu ispod "
        f"{_pct(DD_T[1])}.",
    }[p]
    return Factor("drawdown", "Najveći pad (12 mj.)", dd, _pct(dd), p, why, change)


def _corr_factor(corr: float | None, against: str) -> Factor:
    if corr is None:
        return Factor(
            "correlation",
            f"Korelacija ({against})",
            None,
            "nema podataka",
            None,
            f"Nema dovoljno zajedničkih podataka s: {against}.",
            "Više zajedničke povijesti.",
        )
    p = _bucket(abs(corr), CORR_T)
    why = (
        f"Korelacija dnevnih promjena s {against} je {corr:.2f}".replace(".", ",")
        + "; "
        + [
            "kretanja su uglavnom neovisna (dobra diverzifikacija).",
            "djelomično se kreću zajedno.",
            "kreću se gotovo zajedno — malo diverzifikacije.",
        ][p]
    )
    change = (
        "Manja korelacija (ispod 0,5) smanjila bi rizik koncentracije."
        if p
        else "Rizik bi porastao kad bi se počeli kretati zajedno (korelacija iznad 0,5)."
    )
    return Factor(
        "correlation", f"Korelacija ({against})", corr, f"{corr:.2f}".replace(".", ","), p, why, change
    )


def _liq_factor(dollar_volume: float | None, asset_class: str) -> Factor:
    if asset_class == "fx":
        return Factor(
            "liquidity",
            "Likvidnost",
            None,
            "vrlo visoka",
            0,
            "Glavni valutni parovi su među najlikvidnijim tržištima na svijetu.",
            "Likvidnost pada oko praznika i izvan glavnih sesija.",
        )
    if dollar_volume is None or dollar_volume <= 0:
        return Factor(
            "liquidity",
            "Likvidnost",
            None,
            "nema podataka",
            None,
            "Izvor ne daje volumen trgovanja.",
            "Izvor s podacima o volumenu.",
        )
    p = _bucket(dollar_volume, LIQ_T, higher_is_riskier=False)
    disp = f"{dollar_volume / 1e6:,.0f} M USD/dan".replace(",", ".")
    why = (
        f"Prosječno se dnevno istrguje oko {disp}; "
        + [
            "lako je ući i izaći bez utjecaja na cijenu.",
            "uz veće naloge moguć je osjetan spread.",
            "nalog može pomaknuti cijenu, a izlaz u panici može biti skup.",
        ][p]
    )
    change = (
        "Veći prosječni promet (iznad 100 M USD/dan) smanjio bi ovaj rizik."
        if p
        else "Rizik bi porastao kad bi promet pao ispod 100 M USD/dan."
    )
    return Factor("liquidity", "Likvidnost", dollar_volume, disp, p, why, change)


def score_risk(
    closes: list[float] | np.ndarray,
    volumes: list[float] | np.ndarray | None,
    asset_class: str,
    benchmark_closes: list[float] | np.ndarray | None = None,
    benchmark_name: str = "S&P 500 (SPY)",
) -> RiskScore:
    c = np.asarray(closes, dtype=float)
    ppy = PERIODS_PER_YEAR.get(asset_class, 252)
    vol = annualised_vol(c, ppy)
    dd = max_drawdown(c[-ppy:]) if len(c) >= 60 else None
    corr = correlation(c, np.asarray(benchmark_closes, dtype=float)) if benchmark_closes is not None else None
    dv = None
    if volumes is not None and len(volumes) >= 20:
        v = np.asarray(volumes, dtype=float)[-20:]
        dv = float(np.mean(v * (c[-20:] if asset_class != "crypto" else 1.0)))
    factors = [
        _vol_factor(vol),
        _dd_factor(dd),
        _corr_factor(corr, benchmark_name),
        _liq_factor(dv, asset_class),
    ]
    scored = [(f, WEIGHTS[f.key]) for f in factors if f.points is not None]
    core = [f for f in factors if f.key in ("volatility", "drawdown") and f.points is not None]
    if not core:
        return RiskScore(None, None, factors, "Nema dovoljno podataka za ocjenu rizika.")
    score = sum(f.points * w for f, w in scored) / sum(w for _, w in scored)  # type: ignore[operator]
    idx = 0 if score < 0.5 else 1 if score < 1.25 else 2
    if any(f.points == 2 for f in core):
        idx = max(idx, 1)  # a single extreme core factor can never be "low risk"
    level = LEVELS[idx]
    worst = max(scored, key=lambda fw: (fw[0].points or 0) * fw[1])[0]
    summary = f"Rizik: {level}. Najviše doprinosi: {worst.label.lower()} ({worst.display})."
    return RiskScore(level, round(score, 2), factors, summary)
