"""Round 37: verdicts on the GitHub projects from the user's screenshots, with the numbers from the lab runs.

The lab runs (lab/ai_tools.py, lab/smc_lib.py) need torch/timesfm/Kronos and run offline; the app only reads their
small JSON reports from lab/output/ai_tools/. Nothing here forecasts or trades.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parents[2] / "lab" / "output" / "ai_tools"
DISCLAIMER = "Informativno, nije financijski savjet."

# (project, what it claims, status, why) — status: testirano | u aplikaciji | ne testira se
PROJECTS: list[dict[str, str]] = [
    {
        "name": "Kronos",
        "claim": "AI model treniran na svijećama, 1000 putanja cijene",
        "status": "testirano",
        "key": "kronos",
    },
    {"name": "timesfm", "claim": "Google model za prognozu vremenskih nizova", "status": "testirano", "key": "timesfm"},
    {
        "name": "timesfm (volatilnost)",
        "claim": "„TimesFM vol → manja pozicija“",
        "status": "testirano",
        "key": "timesfm_vol",
    },
    {
        "name": "smart-money-concepts",
        "claim": "ICT/SMC u Pythonu (BOS, CHoCH, FVG)",
        "status": "testirano",
        "key": "smc",
    },
    {
        "name": "hummingbot / JaneStreetETC22",
        "claim": "market making bot, „$8M challenge winner“",
        "status": "ne prolazi analitički",
        "why": "Kotiranje ±10 $ na BTC ≈ 60 000 $ hvata ~1,7 bp po punjenju, a Binance maker naknada je 7,5–10 bp. "
        "Gubi prije ikakvog rizika; slika sama piše „no fees“. JaneStreetETC22 je bot za simuliranu burzu jednodnevnog "
        "natjecanja studenata, ne za stvarno tržište. Uz to izvršava naloge (zabranjeno u aplikaciji).",
    },
    {
        "name": "ccxt + flowsurface",
        "claim": "knjiga naloga, delta, open interest, zidovi",
        "status": "u aplikaciji",
        "why": "Delta i CVD su testirani u krugu 25: bruto ±0,02 % po tradeu, neto −0,16 do −0,23 % → nema ruba. "
        "Zidovi knjige naloga su dodani kao prikaz (Kvant → Order flow), ali bez povijesti nisu testirani kao signal.",
    },
    {
        "name": "lightweight-charts",
        "claim": "TradingView open-source chart",
        "status": "u aplikaciji",
        "why": "Aplikacija ga već koristi za sve chartove.",
    },
    {
        "name": "RD-Agent, Gemini-TradingAgents",
        "claim": "AI izmišlja/debatira strategije 24/7",
        "status": "ne testira se",
        "why": "Trebaju plaćeni LLM API (pravilo: ništa plaćeno). Isto već radi Agentski stol (bik, medvjed, risk, "
        "sudac) uz papirnato mjerenje. „Izmisli 6 ideja po rundi i zadrži pobjednike“ je bez korekcije za višestruko "
        "testiranje recept za lažne pobjednike — laboratorij zato predregistrira i koristi Bonferroni.",
    },
    {
        "name": "day-trader-skill, AI Chart Trader",
        "claim": "Claude vještine / „AI setup score > 70“",
        "status": "ne testira se",
        "why": "Ocjena je zbroj običnih indikatora bez objavljenog testa; trebao bi plaćeni API. Slični zbrojevi "
        "(konfluencija, krug 32) ovdje nisu prošli.",
    },
    {
        "name": "freqtrade",
        "claim": "backtest + trgovanje 24/7",
        "status": "ne testira se",
        "why": "Izvršava naloge (zabranjeno). Vlastiti backtest motor s istim pravilima troškova već imamo.",
    },
    {
        "name": "OpenBB + textual",
        "claim": "„Bloomberg terminal“",
        "status": "ne testira se",
        "why": "Knjižnice za podatke i prikaz; većina izvora traži ključeve. "
        "Puls tržišta, Makro i Vijesti pokrivaju isto.",
    },
]


def _read(name: str) -> dict[str, Any] | None:
    f = OUT / name
    return json.loads(f.read_text()) if f.exists() else None


def _fmt_model(r: dict[str, Any] | None, mom: float | None) -> tuple[str, str]:
    if not r:
        return "čeka", "nema podataka: laboratorij još nije pokrenut"
    hr = r.get("hit_rate")
    mr = r.get("mean_net_ret")
    txt = (
        f"Pogodak smjera 24 h: {hr * 100:.1f} % na {r['n_dir']} prognoza (p {r['p_hit']:.3f}; naivni momentum "
        f"{(mom or 0) * 100:.1f} %). Tradeovi: {r['n_trades']}, Ø neto {mr * 100:+.2f} % po tradeu "
        f"(p {r['p_trades']:.3f})."
        if hr is not None and mr is not None
        else "premalo prognoza"
    )
    return ("prolazi" if r.get("passes") else "ne prolazi"), txt


def view() -> dict[str, Any]:
    rep = _read("report.json")
    smc = _read("smc_report.json")
    rows = []
    for p in PROJECTS:
        row = dict(p)
        key = p.get("key")
        if key in ("kronos", "timesfm"):
            row["status"], row["why"] = _fmt_model(
                rep.get(key) if rep else None, rep.get("momentum_hit") if rep else None
            )
        elif key == "timesfm_vol":
            v = rep.get("timesfm_vol") if rep else None
            row["status"] = "čeka" if not v else ("prolazi" if v["passes"] else "ne prolazi")
            row["why"] = (
                "nema podataka: laboratorij još nije pokrenut"
                if not v
                else f"Spearman s budućom 24 h volatilnošću: TimesFM {v['spearman_timesfm']:.2f}, obični EWMA "
                f"{v['spearman_ewma']:.2f} (p {v['p']:.3f})."
            )
        elif key == "smc":
            if not smc:
                row["status"], row["why"] = "čeka", "nema podataka: laboratorij još nije pokrenut"
            else:
                o = smc["oos"]
                row["status"] = "prolazi" if smc["passes"] else "ne prolazi"
                row["why"] = (
                    f"CHoCH ulazi bez gledanja u budućnost, 4 tržišta H1 2022–2025: izvan uzorka {o['n']} tradeova, "
                    f"Ø {o['mean_r'] if o['mean_r'] is not None else 0:+.2f} R (p {o['p']:.3f}). "
                    "Biblioteka sama gleda u budućnost ako se pusti na cijeloj povijesti."
                )
        rows.append(row)
    return {
        "round": 37,
        "projects": rows,
        "n_origins": rep.get("n_origins") if rep else None,
        "alpha": 0.0125,
        "note": "Kriteriji su zapisani prije testa (docs/EXPERIMENTS.md, krug 37). Ništa od ovoga ne šalje naloge.",
        "disclaimer": DISCLAIMER,
    }
