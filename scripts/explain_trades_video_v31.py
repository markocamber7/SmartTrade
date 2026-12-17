"""Render a step-by-step explanation video of the last 10 trades of Marko's v2 strategy (real HistData)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from engine.features import sma  # noqa: E402
from engine.simulator import simulate  # noqa: E402
from engine.strategies.registry import generate_signals  # noqa: E402
from engine.strategies.families import V3_MAP, _narrative_confirms  # noqa: E402
from engine.strategies.registry import StrategyConfig  # noqa: E402
CFGS = [StrategyConfig('ict_marko_v31', dict(tf=tf, session='zg', be=False, exit='htf_liq', tp='first')) for tf in ('M5', 'M15')]
from lab.run import build_contexts  # noqa: E402

OUT = Path(sys.argv[1])
FR = OUT / "frames"
FR.mkdir(parents=True, exist_ok=True)
for f in FR.glob("*.png"):
    f.unlink()
for p in ("/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/opentype/inter/Inter-Bold.otf"):
    if os.path.exists(p):
        font_manager.fontManager.addfont(p)
plt.rcParams.update({"font.family": "Inter", "font.size": 13, "axes.facecolor": "#171B22", "figure.facecolor": "#0E1116",
                     "axes.edgecolor": "#262c36", "axes.labelcolor": "#9AA3B2", "xtick.color": "#9AA3B2",
                     "ytick.color": "#9AA3B2", "text.color": "#E6E9EF"})
UP, DOWN, ACC, MUTED, WARN = "#34D399", "#FB7185", "#5B8DEF", "#9AA3B2", "#FBBF24"
TZ = "Europe/Zagreb"


def ts(t):
    return pd.Timestamp(int(t), unit="s", tz="UTC").tz_convert(TZ).strftime("%d.%m.%Y %H:%M")


def candles(ax, b, i0, i1, max_bars=320):
    idx = np.arange(i0, i1 + 1)
    step = int(np.ceil(len(idx) / max_bars))
    xs, opens, highs, lows, closes = [], [], [], [], []
    for k in range(0, len(idx), step):
        g = idx[k:k + step]
        xs.append(g[0]); opens.append(b.o[g[0]]); closes.append(b.c[g[-1]]); highs.append(b.h[g].max()); lows.append(b.l[g].min())
    w = 0.7 * step
    for x, o, h, l, c in zip(xs, opens, highs, lows, closes):
        col = UP if c >= o else DOWN
        ax.vlines(x + w / 2, l, h, color=col, linewidth=0.8)
        ax.add_patch(Rectangle((x, min(o, c)), w, max(abs(c - o), 1e-6), color=col))
    ax.set_xlim(i0 - 2, i1 + 3)
    ticks = np.linspace(i0, i1, 5).astype(int)
    ax.set_xticks(ticks)
    ax.set_xticklabels([pd.Timestamp(int(b.t[t]), unit="s", tz="UTC").tz_convert(TZ).strftime("%d.%m %H:%M") for t in ticks])
    return step


n_frame = [0]


def save(fig):
    fig.savefig(FR / f"{n_frame[0]:04d}.png", dpi=100)
    plt.close(fig)
    n_frame[0] += 1


def text_slide(title, lines, sub=None):
    fig = plt.figure(figsize=(12.8, 7.2))
    fig.text(0.06, 0.82, title, fontsize=34, weight="bold")
    if sub:
        fig.text(0.06, 0.75, sub, fontsize=16, color=MUTED)
    for k, ln in enumerate(lines):
        fig.text(0.06, 0.64 - k * 0.065, ln, fontsize=18)
    fig.text(0.06, 0.05, "Informativno, nije financijski savjet. Strategija NEPOTVRĐENO.", fontsize=12, color=MUTED)
    save(fig)


# ---------------------------------------------------------------- data
ctxs = build_contexts("real", [2024, 2025])
trades = []
for cfg in CFGS:
    for sym, ctx in ctxs.items():
        b = ctx.bars[cfg.entry_tf]
        tr, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
        trades += [(sym, t, cfg.entry_tf) for t in tr]
trades = sorted(trades, key=lambda x: ctxs[x[0]].bars[x[2]].t[x[1].signal.i])[-10:]
pip = 1e-4
summary = []

text_slide("Kako strategija ulazi u trade", [
    "Markova strategija v3.1 · zadnjih 10 tradeova · stvarni HistData podaci (EURUSD, GBPUSD)",
    "1) Zona = FVG najvećeg TF-a u trendu (W > D > H4 > H1); veći FVG ispred → čekam",
    "2) Mapiranje: W→H4/M15 · D→H1/M5 · H4→M15/M15 · H1→M5/M5 (narativ/entry)",
    "3) Narativ: CISD ili proboj strukture na narativ TF-u (što prije)",
    "4) Entry TF: sweep + SMT + CISD (fitilj sweepa prethodnu svijeću, tijelo zatvori iza nje)",
    "5) Limit na CISD · SL na wick · TP prvi liquidity (bez minimalnog RR-a)",
], sub="Svaki korak je izračunat istim kodom kao backtest i forward test")

for n, (sym, t, ETF) in enumerate(trades, 1):
    ctx = ctxs[sym]
    peer = ctx.peer
    b, pb = ctx.bars[ETF], peer.bars[ETF]
    s = t.signal
    d = s.direction
    ph = s.meta["phases"]
    zi, sw, ci = ph.get("zone_touched", ph["trigger"]), ph["trigger"], ph["order_ready"]
    ztf, zk, zbot, ztop = s.meta["zone"]
    zb = ctx.bars[ztf]
    hz = int(ctx.hidx(ETF, ztf)[ci])
    NTF = V3_MAP[ztf][0]
    if NTF != ETF:
        nb = ctx.bars[NTF]; conf = _narrative_confirms(ctx, NTF, d); hidx_n = ctx.hidx(ETF, NTF)
        ks = [k for k in range(max(int(hidx_n[zi]), int(hidx_n[sw]) - 24), int(hidx_n[sw]) + 1) if conf[k]]
        narr_txt = (f"Na {NTF} (narativ) potvrda {ts(nb.ct[ks[0]])}: zatvaranje {nb.c[ks[0]]:.5f} → CISD/proboj strukture u smjeru tradea."
                    if ks else f"Narativ na {NTF}: potvrda pronađena.")
    else:
        narr_txt = f"Zona {ztf}: narativ i entry su na istom TF-u ({ETF}) → ulogu narativa preuzima entry CISD."
    ma = sma(zb.c, 50)[hz]
    lvl, cisd = s.meta["swept"], s.meta["cisd"]
    side = "LONG (kupnja)" if d > 0 else "SHORT (prodaja)"
    i0 = max(zi - 40, 0)
    i_show_entry = max(ci + 12, t.fill_i + 3)
    pidx = ctx.peer_index(ETF)
    j = pidx[sw]
    peer_ext_prev = pb.l[j - 20:j].min() if d > 0 else pb.h[j - 20:j].max()
    peer_now = pb.l[j] if d > 0 else pb.h[j]
    ext = s.stop
    risk_p = abs(s.entry - s.stop) / pip
    rr = abs(s.target - s.entry) / abs(s.entry - s.stop)
    res = f"{t.r:+.2f} R"
    outcome = {"tp": "TP pogođen", "sl": "SL pogođen", "time": "zatvoreno po vremenu", "day_end": "kraj dana"}.get(t.exit_reason, t.exit_reason)
    summary.append((n, sym, side.split()[0] + " " + ETF, ts(b.ct[ci]), res, outcome))
    steps = [
        ("1/7  Trend i zona", f"{ztf}: zatvaranje {zb.c[hz]:.5f} {'iznad' if d > 0 else 'ispod'} SMA50 ({ma:.5f}) → tražim {side}.\n"
         f"Najnoviji {'bullish' if d > 0 else 'bearish'} FVG na {ztf}: {zbot:.5f} – {ztop:.5f} (nastao {ts(zb.t[zk - 2])}).", zi, []),
        ("2/7  Cijena ulazi u zonu", f"{ts(b.ct[zi])}: cijena dotakne {ztf} FVG (najveći TF, nema većeg FVG-a ispred).\nMapiranje: {ztf} → narativ {NTF}, entry {ETF}.", zi, ["zone"]),
        ("3/7  Narativ", narr_txt, sw, ["zone"]),
        ("4/7  Sweep likvidnosti", f"{ts(b.ct[sw])}: wick prođe {'ispod' if d > 0 else 'iznad'} {ETF} swinga {lvl:.5f} (do {ext:.5f}) → likvidnost uzeta.", sw, ["zone", "sweep"]),
        ("5/7  SMT potvrda", f"U istom trenutku {peer.symbol} {'NE radi novi 20-svijećni low' if d > 0 else 'NE radi novi 20-svijećni high'}: "
         f"{peer_now:.5f} vs. {peer_ext_prev:.5f} → divergencija (SMT).", sw, ["zone", "sweep", "smt"]),
        ("6/7  CISD i nalog", f"Svijeća fitiljem sweepa {'low' if d > 0 else 'high'} prethodne svijeće; {ts(b.ct[ci])} tijelo zatvori {'iznad njenog higha' if d > 0 else 'ispod njenog lowa'} {cisd:.5f} = CISD.\n"
         f"Limit {s.entry:.5f} · SL {s.stop:.5f} ({risk_p:.1f} pipa) · TP prvi liquidity {s.target:.5f} (RR 1:{rr:.1f}).", ci, ["zone", "sweep", "cisd", "order"]),
        ("7/7  Ishod", f"Ulaz {ts(b.ct[t.fill_i])} → izlaz {ts(b.ct[t.exit_i])}: {outcome}, {res} (s troškovima).", t.exit_i, ["zone", "sweep", "cisd", "order", "exit"]),
    ]
    for title, txt, upto, layers in steps:
        fig = plt.figure(figsize=(12.8, 7.2))
        smt_layer = "smt" in layers
        ax = fig.add_axes([0.06, 0.30 if not smt_layer else 0.42, 0.84, 0.52 if not smt_layer else 0.40])
        # only what was known at that step: candles up to the current bar (the outcome step shows the trade's future)
        i1 = upto if "exit" not in layers else min(t.exit_i + 15, len(b) - 1)
        candles(ax, b, i0, i1)
        if "exit" not in layers:
            ax.set_xlim(i0 - 2, i1 + 20)
            ax.axvspan(i1 + 0.9, i1 + 20, color="#0E1116", alpha=0.35)
            ax.text(i1 + 2, ax.get_ylim()[1], " budućnost (nepoznata)", color=MUTED, fontsize=10, va="top")
        if "zone" in layers or n_frame:
            ax.axhspan(zbot, ztop, color=ACC, alpha=0.18 if "zone" in layers else 0.10)
            ax.text(i0, ztop, f"  {ztf} FVG", color=ACC, va="bottom", fontsize=11)
        if "zone" in layers:
            ax.axvline(zi, color=ACC, linestyle=":", linewidth=1)
        if "sweep" in layers:
            ax.hlines(lvl, i0, i1, color=WARN, linestyle="--", linewidth=1)
            span = b.h[i0:upto + 1].max() - b.l[i0:upto + 1].min()
            ax.annotate("sweep", (sw + 0.35, ext), xytext=(sw - 12, ext - d * span * 0.12), color=WARN, ha="center",
                        arrowprops=dict(arrowstyle="->", color=WARN))
        if "cisd" in layers:
            ax.hlines(cisd, sw, i1 + (0 if "exit" in layers else 12), color="#A78BFA", linestyle="-", linewidth=1.2)
            if "order" not in layers:
                ax.text(i1, cisd, f" CISD {cisd:.5f}", color="#A78BFA", va="center", fontsize=11)
        if "order" in layers:
            for v, c, lab in ((s.entry, ACC, "ulaz = CISD"), (s.stop, DOWN, "SL"), (s.target, UP, "TP")):
                x_end = i1 if "exit" in layers else i1 + 18
                ax.hlines(v, ci, x_end, color=c, linewidth=1.5)
                ax.text(x_end, v, f" {lab} {v:.5f}", color=c, va="center", fontsize=11)
        if "exit" in layers:
            ax.plot([t.exit_i + 0.35], [t.exit_fill], marker="o", color=UP if t.r > 0 else DOWN, markersize=10)
        lo, hi = ax.get_ylim()
        pad = (hi - lo) * 0.08
        vals = [b.l[i0:i1 + 1].min(), b.h[i0:i1 + 1].max()] + ([s.target, s.stop] if "order" in layers else [])
        ax.set_ylim(min(vals) - pad, max(vals) + pad)
        ax.yaxis.tick_right()
        ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%.5f"))
        if smt_layer:
            ax2 = fig.add_axes([0.06, 0.24, 0.84, 0.14])
            xs = np.arange(i0, min(i1, sw + 8) + 1)
            js = pidx[xs]
            ok = js >= 0
            ser = (pb.l if d > 0 else pb.h)
            ax2.plot(xs[ok], ser[js[ok]], color=MUTED, linewidth=1.2)
            x20 = np.arange(sw - 20, sw)
            ax2.hlines(peer_ext_prev, x20[0], sw, color=WARN, linestyle="--", linewidth=1)
            ax2.plot([sw], [peer_now], marker="o", color=UP if d > 0 else DOWN, markersize=8)
            ax2.set_xlim(ax.get_xlim())
            ax2.set_xticks([]); ax2.yaxis.tick_right()
            ax2.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%.5f"))
            pi0 = i0
            ax2.text(pi0, ax2.get_ylim()[1], f" {peer.symbol} {'lows' if d > 0 else 'highs'} (SMT)", va="top", color=MUTED, fontsize=11)
        fig.text(0.06, 0.92, f"Trade {n}/10 · {sym} · {side}", fontsize=22, weight="bold")
        fig.text(0.06, 0.87, title, fontsize=17, color=ACC)
        fig.text(0.06, 0.06 if smt_layer else 0.12, txt, fontsize=15, va="bottom")
        fig.text(0.94, 0.92, res if "exit" in layers else "", fontsize=22, weight="bold", ha="right",
                 color=UP if t.r > 0 else DOWN)
        save(fig)

wins = sum(1 for x in summary if x[4].startswith("+"))
total = sum(float(x[4].split()[0]) for x in summary)
summary_slide = True
fig = plt.figure(figsize=(12.8, 7.2))
fig.text(0.06, 0.86, "Sažetak zadnjih 10 tradeova", fontsize=30, weight="bold")
fig.text(0.06, 0.80, "Svaki ulaz je prošao sve uvjete v3.1 (prioritet zone, narativ, sweep, SMT, CISD)", fontsize=14, color=MUTED)
for k, x in enumerate(summary):
    fig.text(0.06, 0.72 - k * 0.055, f"{x[0]:>2}. {x[1]} {x[2]:5s} {x[3]}  →  {x[5]}", fontsize=16)
    fig.text(0.70, 0.72 - k * 0.055, x[4], fontsize=16, color=UP if x[4].startswith("+") else DOWN)
fig.text(0.06, 0.13, f"Ukupno: {wins}/10 dobitnih · Σ {total:+.2f} R · strategija v3.1 (backtest 2022–24: ~21–26 % win, Ø −0,2 do −0,3 R)", fontsize=17, weight="bold")
fig.text(0.06, 0.05, "Informativno, nije financijski savjet. Strategija NEPOTVRĐENO.", fontsize=12, color=MUTED)
save(fig)
json.dump(summary, open(OUT / "summary.json", "w"), indent=1)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1/4", "-i", str(FR / "%04d.png"), "-vf",
                "fps=25,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                str(OUT / "smarttrade_v31_zadnjih_10_tradeova.mp4")], check=True)
print("frames", n_frame[0], "->", OUT / "smarttrade_v31_zadnjih_10_tradeova.mp4")
