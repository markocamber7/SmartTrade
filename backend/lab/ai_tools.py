"""Round 37: do the AI forecasting models from the user's screenshots (Kronos, TimesFM) predict crypto 24 h ahead?

Pre-registered in docs/EXPERIMENTS.md (Krug 37) before any model or data was downloaded. Needs torch, timesfm and the
Kronos source (MIT, github.com/shiyu-coder/Kronos) — these are NOT app dependencies; run in a separate venv:

    KRONOS_SRC=/path/to/kronos_src PYTHONPATH=backend <ml-venv>/bin/python -m lab.ai_tools forecast kronos|timesfm
    PYTHONPATH=backend <ml-venv>/bin/python -m lab.ai_tools report

Origins are daily at 00:00 UTC from 2026-01-01 to 2026-11-30, i.e. after both models were released (no training
overlap). Each model only receives the 512 closed H1 candles before the origin.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
FIRST, LAST = pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2026-11-30", tz="UTC")
CTX, H = 512, 24
PATHS = 8  # pre-registered 32; cut to 8 before any evaluation (CPU: 32 paths = ~21 h), see Krug 37 dopuna
COST = 0.0018
ALPHA = 0.05 / 4
OUT = Path(__file__).resolve().parent / "output" / "ai_tools"
UA = {"User-Agent": "SmartTrade-lab/0.1"}


# ------------------------------------------------------------------ data (Binance public H1)
def binance_h1(sym: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    rows: list[list] = []
    t = int(start.timestamp() * 1000)
    stop = int(end.timestamp() * 1000)
    while t < stop:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=1h&limit=1000&startTime={t}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            part = json.loads(r.read())
        if not part:
            break
        rows += part
        t = part[-1][0] + 3_600_000
        time.sleep(0.1)
    idx = pd.to_datetime([k[0] for k in rows], unit="ms", utc=True)
    df = pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
            "volume": [float(k[5]) for k in rows],
            "amount": [float(k[7]) for k in rows],
        },
        index=idx,
    )
    df = df[~df.index.duplicated()].sort_index()
    return df[df.index < end]


def load(sym: str) -> pd.DataFrame:
    f = OUT / f"{sym}_H1.pkl"
    if f.exists():
        return pd.read_pickle(f)
    df = binance_h1(sym, FIRST - pd.Timedelta(hours=CTX + 48), LAST + pd.Timedelta(hours=H + 1))
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


def origins(df: pd.DataFrame) -> list[int]:
    """Positions k such that df.index[k] is a daily 00:00 origin with CTX bars before and H bars after."""
    out = []
    for ts in pd.date_range(FIRST, LAST, freq="1D"):
        if ts not in df.index:
            continue
        k = int(df.index.get_loc(ts))
        if k >= CTX and k + H <= len(df) and df.index[k + H - 1] == ts + pd.Timedelta(hours=H - 1):
            out.append(k)
    return out


# ------------------------------------------------------------------ models
def kronos_runner():
    sys.path.insert(0, os.environ["KRONOS_SRC"])
    import torch
    from model import Kronos, KronosPredictor, KronosTokenizer

    torch.manual_seed(37)
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
    mdl = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    pred = KronosPredictor(mdl, tok, device="cpu", max_context=CTX)

    def run(ctx: pd.DataFrame) -> np.ndarray:
        """PATHS sampled closes at +H (independent samples: one batch row per path)."""
        x_ts = pd.Series(ctx.index.tz_localize(None))
        y_ts = pd.Series(pd.date_range(ctx.index[-1].tz_localize(None) + pd.Timedelta(hours=1), periods=H, freq="1h"))
        frames = [ctx.reset_index(drop=True)] * PATHS
        out = pred.predict_batch(
            frames, [x_ts] * PATHS, [y_ts] * PATHS, pred_len=H, T=1.0, top_p=0.9, sample_count=1, verbose=False
        )
        return np.array([float(o["close"].iloc[-1]) for o in out])

    return run


def timesfm_runner():
    import timesfm
    import torch

    torch.manual_seed(37)
    m = timesfm.TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch")
    m.compile(
        timesfm.ForecastConfig(
            max_context=CTX,
            max_horizon=128,
            normalize_inputs=True,
            use_continuous_quantile_head=True,
            fix_quantile_crossing=True,
        )
    )

    def run(closes: list[np.ndarray]) -> np.ndarray:
        """Quantiles q10..q90 of the close at +H for each context (one batched call; contexts are independent)."""
        _, q = m.forecast(horizon=H, inputs=[c.astype(np.float32) for c in closes])
        return np.asarray(q[:, H - 1, 1:10], float)  # index 0 is the mean, then q10..q90

    return run


def p_up_from_quantiles(q: np.ndarray, price: float) -> float:
    """P(close_H > price) by linear interpolation of the CDF through the deciles (clamped to [0.05, 0.95])."""
    levels = np.arange(0.1, 1.0, 0.1)
    if price <= q[0]:
        return 0.95
    if price >= q[-1]:
        return 0.05
    return float(1 - np.interp(price, q, levels))


def forecast(model: str) -> None:
    """model = 'timesfm' (fast) or 'kronos' (~15 s per origin on 4 CPU cores). Resumes from its own file."""
    run = kronos_runner() if model == "kronos" else timesfm_runner()
    f = OUT / f"forecasts_{model}.json"
    rows: list[dict] = json.loads(f.read_text()) if f.exists() else []
    done = {(r["symbol"], r["origin"]) for r in rows}
    for sym in SYMBOLS:
        df = load(sym)
        if model == "timesfm":
            ks = [k for k in origins(df) if (sym, str(df.index[k])) not in done]
            tfm_q = (
                dict(zip(ks, run([df["close"].iloc[k - CTX : k].to_numpy() for k in ks]), strict=True)) if ks else {}
            )
        for k in origins(df):
            if (sym, str(df.index[k])) in done:
                continue
            ctx = df.iloc[k - CTX : k]
            p0 = float(ctx["close"].iloc[-1])
            fut = df.iloc[k : k + H]
            t0 = time.time()
            row = {"symbol": sym, "origin": str(df.index[k]), "p0": p0, "close_h": float(fut["close"].iloc[-1])}
            if model == "kronos":
                paths = run(ctx[["open", "high", "low", "close", "volume", "amount"]])
                row |= {"kronos_p_up": float((paths > p0).mean()), "kronos_median": float(np.median(paths))}
            else:
                q = tfm_q[k]
                lr = np.diff(np.log(df["close"].iloc[:k].to_numpy()))
                row |= {
                    "mom24": float(p0 / df["close"].iloc[k - 25] - 1),
                    "tfm_q": [float(x) for x in q],
                    "tfm_p_up": p_up_from_quantiles(q, p0),
                    "rv_next": float(np.sqrt(np.sum(np.diff(np.log(np.r_[p0, fut["close"].to_numpy()])) ** 2))),
                    "ewma_vol": float(math.sqrt(ewma_var(lr) * H)),
                }
            row["sec"] = round(time.time() - t0, 1)
            rows.append(row)
            if len(rows) % 10 == 0:
                print(model, sym, row["origin"], row["sec"], "s", len(rows), flush=True)
                f.write_text(json.dumps(rows))
    OUT.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rows))


def ewma_var(lr: np.ndarray, lam: float = 0.94) -> float:
    v = float(np.var(lr[:100]))
    for x in lr[100:]:
        v = lam * v + (1 - lam) * x * x
    return v


# ------------------------------------------------------------------ evaluation (pre-registered)
def binom_p(hits: int, n: int) -> float:
    """One-sided P(X >= hits | p = 0.5), normal approximation with continuity correction."""
    if n == 0:
        return 1.0
    z = (hits - 0.5 - n / 2) / math.sqrt(n / 4)
    return 0.5 * math.erfc(z / math.sqrt(2))


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


def evaluate(rows: list[dict]) -> dict:
    df = pd.DataFrame(rows)
    up = (df["close_h"] > df["p0"]).to_numpy()
    ret = (df["close_h"] / df["p0"] - 1).to_numpy()
    mom_dir = np.sign(df["mom24"].to_numpy())
    mom_hit = float(np.mean((mom_dir > 0) == up))
    out: dict = {"n_origins": len(df), "base_rate_up": float(up.mean()), "momentum_hit": mom_hit}
    for name, col in (("kronos", "kronos_p_up"), ("timesfm", "tfm_p_up")):
        p = df[col].to_numpy()
        dirn = np.sign(p - 0.5)
        m = dirn != 0
        hits = int(np.sum((dirn[m] > 0) == up[m]))
        n = int(m.sum())
        side = np.where(p >= 0.6, 1, np.where(p <= 0.4, -1, 0))
        tr = side[side != 0] * ret[side != 0] - COST
        p_tr = p_value_positive_mean(tr) if len(tr) >= 2 else 1.0
        hit_rate = hits / n if n else None
        res: dict[str, Any] = {
            "n_dir": n,
            "hit_rate": hit_rate,
            "p_hit": binom_p(hits, n),
            "brier": float(np.mean((p - up) ** 2)),
            "n_trades": int(len(tr)),
            "mean_net_ret": float(tr.mean()) if len(tr) else None,
            "p_trades": p_tr,
            "by_symbol": {
                s: float(
                    np.mean((dirn[(df["symbol"] == s).to_numpy() & m] > 0) == up[(df["symbol"] == s).to_numpy() & m])
                )
                for s in SYMBOLS
            },
        }
        res["passes"] = bool(
            res["n_trades"] >= 100
            and (res["mean_net_ret"] or 0) > 0
            and p_tr < ALPHA
            and hit_rate is not None
            and hit_rate > 0.5
            and res["p_hit"] < ALPHA
            and hit_rate > mom_hit
        )
        out[name] = res
    # 37C: TimesFM quantile spread as a volatility forecast vs EWMA
    q = np.array(df["tfm_q"].tolist())
    sig = (q[:, -1] - q[:, 0]) / (2 * 1.2816 * df["p0"].to_numpy())
    rv = df["rv_next"].to_numpy()
    ew = df["ewma_vol"].to_numpy()
    s_t, s_e = spearman(sig, rv), spearman(ew, rv)
    rng = np.random.default_rng(37)
    diffs = []
    for _ in range(2000):
        i = rng.integers(0, len(df), len(df))
        diffs.append(spearman(sig[i], rv[i]) - spearman(ew[i], rv[i]))
    p_vol = float(np.mean(np.array(diffs) <= 0))
    out["timesfm_vol"] = {
        "spearman_timesfm": s_t,
        "spearman_ewma": s_e,
        "p": p_vol,
        "passes": bool(s_t - s_e > 0 and p_vol < ALPHA),
    }
    return out


def merged() -> list[dict]:
    t = {(r["symbol"], r["origin"]): r for r in json.loads((OUT / "forecasts_timesfm.json").read_text())}
    kf = OUT / "forecasts_kronos.json"
    k = {(r["symbol"], r["origin"]): r for r in json.loads(kf.read_text())} if kf.exists() else {}
    return [t[key] | k[key] for key in t if key in k]


def report() -> dict:
    res = evaluate(merged())
    (OUT / "report.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    if sys.argv[1] == "forecast":
        forecast(sys.argv[2])
    else:
        report()
