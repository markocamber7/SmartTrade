"""Same T0 rule with our simulation conventions (next-bar open entry, stop on bar low/high, gap fill at open)."""

import sys

import pandas as pd

df = pd.read_csv(sys.argv[1], index_col=0, parse_dates=True)
df["ema"] = df["close"].ewm(span=12, adjust=False).mean()
ny = df.index.tz_convert("America/New_York")
rows = []
idx = {t: i for i, t in enumerate(df.index)}
o, h, l, c, e = (df[k].to_numpy() for k in ("open", "high", "low", "close", "ema"))
for i, t in enumerate(ny):
    if not (t.hour == 9 and t.minute == 35 and t.weekday() < 5) or i + 1 >= len(df):
        continue
    s = 1 if c[i] > e[i] else -1 if c[i] < e[i] else 0
    if s == 0:
        continue
    stop = l[i] if s > 0 else h[i]
    entry, px, why = c[i], None, None
    j = i + 1
    while j < len(df):
        if (l[j] <= stop) if s > 0 else (h[j] >= stop):
            px, why = (min(stop, o[j]) if s > 0 else max(stop, o[j])), "stop"
            break
        tj = ny[j]
        if tj.hour == 15 and tj.minute == 55:
            px, why = c[j], "15:55"
            break
        j += 1
    rows.append({"day": str(t.date()), "side": s, "entry": entry, "exit": px, "why": why, "pnl": (px - entry) * s})
pd.DataFrame(rows).to_csv(sys.argv[2], index=False)
print(len(rows))
