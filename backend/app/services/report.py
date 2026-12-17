"""Poglavlje „Rezultati“ for the thesis: generated from the database and the lab outputs, never written by hand.

Markdown with tables (backtest 70/30, controls, forward test, execution quality, system health, lab rounds).
Everything comes from stored results; missing data is written as "nema podataka".
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ManualTrade, User, UserStrategy
from app.services import ops
from app.services import user_signals as US

DOCS = Path(__file__).resolve().parents[3] / "docs" / "EXPERIMENTS.md"


def _f(v, d: int = 2, pct: bool = False) -> str:
    if v is None:
        return "—"
    return f"{v * 100:.0f} %" if pct else f"{v:.{d}f}"


def _row(label: str, s: dict | None) -> str:
    s = s or {}
    return (
        f"| {label} | {s.get('n', 0)} | {_f(s.get('win'), pct=True)} | {_f(s.get('mean_r'), 3)} | "
        f"{_f(s.get('sum_r'))} | {_f(s.get('pf'))} | {_f(s.get('max_dd_r'))} | {_f(s.get('p'), 3)} |"
    )


def _lab_rounds() -> list[str]:
    if not DOCS.exists():
        return ["nema podataka (docs/EXPERIMENTS.md)"]
    out = []
    for line in DOCS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^## (Krug \d+.*ishod.*)$", line)
        if m:
            out.append(f"- {m.group(1).replace('**', '')}")
    return out or ["nema zapisanih ishoda"]


def results_markdown(db: Session, user: User) -> str:
    now = datetime.now(UTC)
    rows = db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id).order_by(UserStrategy.id)).all()
    n_trades = len(db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id)).all())
    L: list[str] = [
        "# Rezultati",
        "",
        f"_Generirano automatski {now:%Y-%m-%d %H:%M} UTC iz baze aplikacije SmartTrade (korisnik: {user.name})._",
        "_Informativno, nije financijski savjet. Nijedna strategija nije potvrđena dok forward test ne prođe._",
        "",
        "## Metodologija (sažetak)",
        "- Strategije su izgrađene iz ručnih tradeova na suho (replay, budućnost skrivena) ili ručno.",
        "- Backtest: kronološki 70/30 (in-sample / out-of-sample), troškovi uključeni (spread + slippage).",
        "- Kriterij OOS i forward testa (unaprijed zapisan, krug 26): n ≥ 30, Ø R > 0, jednostrani p < 0,05.",
        "- Kontrole: (1) isti ulaz u suprotnom smjeru, (2) isti broj ulaza u nasumično vrijeme (30 ponavljanja).",
        "- PF > 2 ili win > 70 % tretira se kao greška dok se ne dokaže suprotno.",
        "",
        f"Ručnih tradeova na suho: **{n_trades}**. Strategija: **{len(rows)}**.",
        "",
    ]
    if not rows:
        L += ["Nema spremljenih strategija (nema podataka).", ""]
    for st in rows:
        bt = st.backtest or {}
        fw = US.forward(db, st)
        L += [
            f"## {st.name}",
            "",
            f"- Obitelj: `{st.family}` · tržišta: {', '.join(st.symbols or [])} · ulazni TF: {st.tf} · "
            f"izvor: {st.source} · status: {st.status}",
            f"- Pravila: {'; '.join((st.rules_text or '').splitlines()) or '—'}",
            "",
            "### Backtest 70/30",
            "",
        ]
        if bt.get("status") == "ok":
            p0, p1 = bt.get("period", [None, None])
            per = (
                f"{datetime.fromtimestamp(p0, UTC):%Y-%m-%d} – {datetime.fromtimestamp(p1, UTC):%Y-%m-%d}"
                if p0 and p1
                else "—"
            )
            L += [
                f"Razdoblje: {per}. Presuda: {bt.get('verdict', '—')}",
                "",
                "| Dio | n | Win | Ø R | Σ R | PF | Max pad R | p |",
                "|---|---|---|---|---|---|---|---|",
                _row("In-sample (70 %)", bt.get("in_sample")),
                _row("Out-of-sample (30 %)", bt.get("out_of_sample")),
                "",
            ]
            c = bt.get("controls") or {}
            mi, rt = c.get("mirror") or {}, c.get("random_time") or {}
            L += [
                "Kontrole (out-of-sample):",
                "",
                "| Kontrola | Strategija Ø R | Kontrola Ø R | p (strategija bolja) |",
                "|---|---|---|---|",
                f"| Suprotni smjer (n {mi.get('n', 0)}) | {_f(mi.get('mean_real'), 3)} | "
                f"{_f(mi.get('mean_control'), 3)} | {_f(mi.get('p'), 3)} |",
                f"| Nasumično vrijeme ({rt.get('runs', 0)} pon.) | {_f(rt.get('mean_real'), 3)} | "
                f"{_f(rt.get('mean_random'), 3)} (5–95 %: {_f(rt.get('random_p5'), 3)} – "
                f"{_f(rt.get('random_p95'), 3)}) | {_f(rt.get('p'), 3)} |",
                "",
                f"Bolje od slučaja: **{'da' if c.get('beats_chance') else 'ne'}**.",
                "",
            ]
            for s in bt.get("suspicious") or []:
                L.append(f"> Sumnjivo: {s}")
        else:
            L += [f"nema podataka ({bt.get('status', 'nije pokrenut')})", ""]
        cr = fw["criteria"]
        mi = fw.get("control_mirror") or {}
        eq = fw.get("execution_quality") or {}
        L += [
            "### Forward test (uživo)",
            "",
            f"Od: {fw.get('since') or 'nije uključen'}. Signala: {fw['signals']}, zatvoreno: {fw['closed']}, "
            f"Ø R: {_f(fw.get('mean_r'), 3)}, win: {_f(fw.get('win'), pct=True)}, Σ R: {_f(fw.get('sum_r'))}.",
            "",
            "| Kriterij | Treba | Sada | Ispunjeno |",
            "|---|---|---|---|",
            *[
                f"| {k} | {v['need']} | {v['have'] if v['have'] is not None else '—'} | {'da' if v['ok'] else 'ne'} |"
                for k, v in cr.items()
            ],
            "",
            f"Kontrola suprotnog smjera uživo: n {mi.get('n', 0)}, strategija {_f(mi.get('mean_real'), 3)} R, "
            f"kontrola {_f(mi.get('mean_control'), 3)} R, p {_f(mi.get('p'), 3)}.",
            f"Kvaliteta izvršenja: medijan kašnjenja {_f(eq.get('median_lag_s'), 0)} s, medijan slippagea "
            f"{_f(eq.get('median_slip_r'), 3)} R (tržišnih signala: {eq.get('market_signals', 0)}).",
            "",
            f"Faza 4 (nalozi): **zaključano** — {fw['execution']['status']}.",
            "",
        ]
    jobs = ops.jobs_view()
    L += [
        "## Pouzdanost sustava",
        "",
        "| Posao | Status | Pokretanja | Greške |",
        "|---|---|---|---|",
        *[f"| {j['label']} | {j['status']} | {j['runs']} | {j['fails']} |" for j in jobs],
        "",
        "## Laboratorij: ishodi krugova (docs/EXPERIMENTS.md)",
        "",
        *_lab_rounds(),
        "",
    ]
    return "\n".join(L)
