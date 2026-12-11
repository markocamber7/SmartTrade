# ruff: noqa: E501
"""Jutarnji pregled: sve strategije koje su prošle (ručni dio + tablica noćnog lova) → docs/NOCNI_LOV.md.

PYTHONPATH=. python -m lab.night_summary
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

O = Path(__file__).parent / "output"
DOC = Path(__file__).parents[2] / "docs" / "NOCNI_LOV.md"
LABEL = {
    "kripto": "Kripto (dnevno)",
    "kripto_h4": "Kripto (4 sata)",
    "zlato": "Zlato (4 sata)",
    "zlato_h1": "Zlato (1 sat)",
    "forex_h4": "Forex (4 sata)",
    "forex_h1": "Forex (1 sat)",
    "indeksi": "Indeksi (dnevno)",
    "forex": "Forex (dnevno)",
    "kripto_h1": "Kripto BTC/ETH (1 sat)",
    "zlato_d": "Zlato (dnevno)",
    "kripto_novi": "Kripto, novi svemir coinova (dnevno)",
    "kripto_novi_h4": "Kripto, novi svemir coinova (4 sata)",
}
TF = {
    "kripto_novi_h4": "H4",
    "kripto_h4": "H4",
    "kripto_h1": "H1",
    "zlato": "H4",
    "zlato_h1": "H1",
    "forex_h4": "H4",
    "forex_h1": "H1",
}

HEAD = """# Noćni lov — sve strategije koje su prošle

**NEPOTVRĐENO. Informativno, nije financijski savjet.** Sve ispod prošlo je predregistrirane testove na povijesnim
podacima (detalji i kriteriji u `docs/EXPERIMENTS.md`). Prošlost ne jamči budućnost; svaka strategija je u
papirnatom praćenju i tek forward test pokazuje radi li uživo. Nema automatskih naloga.

## 0. Ukratko

- **Ukupno prošlo: 8 posebnih strategija + 110 pravila iz noćnog lova** (zlato 4, kripto 106). Indeksi: 3 posebne
  strategije (RSI(2), premija volatilnosti, prodaja puta). **Forex: 0** — ništa nije prošlo ni nakon > 40 000 pravila.
- **Najjači dokaz u noćnom lovu: zlato H4 #993 i #801** — drže na razini mjeseci (p ≤ 0,004), na pomaknutim
  svijećama (krug 158) i sa susjednim parametrima (krug 161); međusobna korelacija 0,59, pa se mogu pratiti zajedno.
- **Kripto:** puno pravila, sva iste obitelji (trend, uglavnom LONG). Robusna na pomak svijeća (89/90 dnevno, 15/15 H4)
  i na parametre (105/105), trend se ponavlja i na 87 neviđenih coinova (krug 156) — ali **na razini mjeseci dokaz je
  slab** (dobitak iz malo bikovskih mjeseci; 0 / 105 prolazi BH na mjesečnom zbroju). Biraj 1–2 i drži mali rizik.
- **Novo pred jutro (krug 162): 162-418** — kripto H4 na 87 neviđenih coinova, proboj iz mirnog tržišta **četvrtkom**,
  oba smjera: n 1 286, +0,15 R, p mjesečno 0,00005, 72 % pozitivnih mjeseci, svaka godina > 0. Jedino kripto pravilo
  koje drži na razini mjeseci — ali radi samo četvrtkom i tek od 2023. (prije ≈ 0), pa je moguć prolazni režim.
- **Novo (krug 175): zlato 175-1963** — LONG iznad SMA135 kad je RSI(3) > 80, H4, izlaz za najviše 16 h: test n 164,
  +0,10 R, p mjesečno 0,013, robusno na pomak svijeća i susjede (12/12), bolje od nasumičnih long ulaza (p 0,003);
  ali na treningu 2020–22 ≈ 0 → radi u uzlaznom trendu zlata.
- **Prijedlog za praćenje (ne savjet):** zlato #993 + #801; indeksi RSI(2) (krug 81) i prodaja puta (krug 145);
  kripto jedno pravilo s kratke liste (npr. 147-567 ili 139-334) uz glavni dnevni trend (krug 51).

## 1. Glavne strategije (posebni testovi, jedna po jedna)

| # | Tržište | Strategija | Ključni rezultat (neto, nakon troškova) | Napomena | Gdje u aplikaciji |
|---|---|---|---|---|---|
| 1 | Indeksi (US100, US500) | **RSI(2) povratak** (krug 81): long kad je RSI(2) nizak iznad SMA200, izlaz na odskoku | NDX 2009–26: n 159, Ø +0,43 %/trade, p 0,001, win 68 %; S&P 500 +0,30 % | ≈ 9 tradeova/god.; Cumulative RSI (krug 82) je 86 % isti tradeovi | Točnost → „RSI(2) povratak na indeksima“ |
| 2 | Indeksi | **Prodaja straddlea, premija volatilnosti** (krug 127) | n 550 ciklusa, Ø +0,39 % od nominala / 30 dana, p 0,005, 19/26 god. > 0 | najgori ciklus −26,6 %; model cijene opcije | Točnost → „Premija volatilnosti indeksa“ |
| 3 | Indeksi | **Prodaja puta / pokriveni call** (krug 145) | n 550, Ø +0,66 %/ciklus, p 1,4·10⁻⁶, win 78 %, Sharpe 0,20 vs 0,17 | uglavnom izloženost indeksu + premija; najgori −21,7 % | Točnost → „Premija volatilnosti indeksa“, red „Samo put“ |
| 4 | Kripto (top 50 coinova) | **Dnevni trend** (krug 51, cvd_trend n 60) | 2018–26 bez pristranosti preživljavanja: n 2 734, +0,098 R, p 0,00004, 7/9 god. > 0 | 2024 −0,22 R; na razini mjeseci (portfelj) p 0,042, 2022–26 p 0,24 → granično | Točnost → „Portfelj bot“ i „Bot danas“ |
| 5 | Kripto BTC+ETH | **Funding carry** (krug 59, cash-and-carry na Deribitu) | ~6 %/god., p < 0,00001, najgori mjesec −0,38 % (B) | tržišno neutralno, mali povrat | Točnost → „Portfelj bot“ i „Bot danas“ |
| 6 | Kripto BTC+ETH | **Tjedni TSMOM long/flat** (krug 119) | 413 tjedana, Ø +0,81 %/tjedan, p 0,005, Sharpe 0,92 vs 0,88 | 2022 −10 %, 2026 −19 %; tek malo iznad kontrole | Točnost → „Tjedni momentum BTC/ETH“ |
| 7 | Kripto BTC+ETH | **DVOL stretch** (krug 101) | n 74, Ø +1,02 %/trade, p 0,023, PF 2,05 | malo tradeova → slab dokaz | Točnost → „DVOL stretch BTC/ETH“ |
| 8 | Kripto BTC/ETH/SOL/BNB 1h | **Supertrend + EMA200** (krug 116, Grok) | n 2 779, +0,28 %/trade, p 0,01 | krhak: druga polovica +0,06 % | Točnost → „Supertrend + EMA200 1h kripto“ |

## 2. Noćni lov (krugovi 138–175): nasumična pravila koja su prošla sito

Sito: trening → validacija → stabilnost susjednih parametara → test protiv sreće (200 premještanja) → test
razdoblje s BH korekcijom za višestruko testiranje. Brojke u tablici su **test razdoblje** (nikad korišteno za izbor).
„p mjesečno“ = p iz mjesečnog zbroja R portfelja (strože i poštenije: tradeovi na više coinova istog dana nisu
neovisni). **Kripto pravila uglavnom imaju p mjesečno > 0,05** — dobitak dolazi iz malo velikih bikovskih mjeseci;
zlatna pravila drže (p mjesečno ≤ 0,013) i **drže i na pomaknutim 4-satnim svijećama** (+1/+2/+3 h, krug 158:
Ø R > 0 na svim pomacima; #993 i #801 najčvršći). Svih 15 kripto H4 pravila također ostaje pozitivno na pomacima
(krug 159), ali s ≈ 73 % originalnog Ø R — realno očekuj oko ¾ brojke iz tablice. Dnevna kripto pravila drže i kad
dan počinje u 06/12/18 h UTC (krug 160: 89 / 90, omjer ≈ 0,98); jedino označeno „⚠ ovisi o poravnanju svijeća“ pada.
Susjedni parametri (× 0,8 / × 1,2) su u testu pozitivni za svih 108 pravila (krug 161, najmanje 90 % susjeda) —
točni brojevi nisu presudni, ali sva su pravila ista obitelj (trend).
„Pad“ = najveći pad zbroja R u testu (1 R = rizik do stopa). „2× trošak“ = Ø R s dvostrukim troškom. „12 mj.“ =
Ø R zadnjih 12 mjeseci (n). „Drugi coinovi“ = krug 152 (isto pravilo na coinovima na kojima nije pronađeno; ✔ =
prošlo njegov kriterij — nijedno nije). **Pad u R je zbroj svih tradeova svih coinova pravila** (kripto: do 15 coinova
istodobno): uz rizik 0,25 % kapitala po tradeu pad od −48 R znači ≈ −12 % kapitala, uz 1 % ≈ −48 %. Zato za kripto
pravila rizik po tradeu drži malim.

**Važno:** gotovo sva kripto i zlatna pravila su **ista pojava — praćenje trenda, uglavnom LONG** — u razdoblju
snažnog rasta (kripto 2023–24, zlato 2025–26). To nije N neovisnih strategija; izaberi 1–3 i prati ih.
U aplikaciji: Točnost → „Noćni lov · pobjednici“ (filtar po klasi, poredaj po Ø R / p / padu / zadnjih 12 mj.).
"""

TAIL = """
## 3. Kako izabrati (prijedlog, ne savjet)

1. **Raznolikost prije broja:** jedno kripto trend pravilo + jedno zlatno + jedna indeksna (RSI(2) ili prodaja puta)
   daju više od pet kripto trend pravila, jer se kripto pravila preklapaju (isti dani, isti coinovi).
2. Biraj iz kratke liste najrobusnijih (svaka godina > 0, 2× trošak > 0, zadnjih 12 mj. > 0).
3. Gledaj **pad**, ne samo Ø R: pravilo s +1,0 R i padom −45 R je teže izdržati od +0,3 R s padom −15 R.
4. Prati papirnato dok forward test ne skupi ≥ 30 tradeova (ekran Noćni lov, stupac „Papirnato“).

## 4. Što NIJE prošlo noćas

- **Forex: ništa.** ≈ 24 100 nasumičnih pravila (dnevno 1990–2026, tjedno, H4, H1, valute u razvoju, uz VIX/carry/
  dionice) + desetci objavljenih strategija (carry, momentum, vrijednost, fiksing, sezonalnost, COT …): nijedno ne
  drži izvan uzorka nakon troškova. Pošteno: na dostupnim besplatnim podacima forex nema pravilo koje bih preporučio.
- Indeksi kroz nasumični lov (dnevno, tjedno, s indeksom volatilnosti, kreditnim rasponom, nagibom krivulje): 0.
  Za indekse vrijede samo posebni testovi iz dijela 1 (RSI(2), VRP, prodaja puta).
- Nakon noći (krugovi 164–167): forex kros-parovi 0 / 3 000; zlatna pravila na EUR/USD 0 / 3; RSI(2) na 8
  međunarodnih indeksa 0 / 8 (DE, GB, KR blizu, ali ne prolaze); opcije s ograničenim rizikom (put spread, iron
  condor, strangle) 0 / 3 — zaštita pojede premiju.
- Krugovi 168–175 (19 500 + 9 000 nasumičnih pravila i 4 ciljana testa): forex s naftom/prinosima/VIX-om/BTC-om 0,
  forex H4 još 3 000 0, satna sezonalnost EUR/USD (manja od troška) 0, indeksi s naftom/prinosom 0 / 3 000, US
  sektori 0 / 1 500, parovi indeksa (statistička arbitraža) 0 / 9, zlato s GVZ/realnim prinosom/VIX/NASDAQ/BTC 0;
  RSI(2) na US sektorima informativno 2 / 9 (zdravstvo, industrija). Jedini novi prolaz: zlato 175-1963.
- Kripto H4 na 87 novih coinova (krugovi 162–163): 1 / 1 500 (samo 162-418, gore); ostalih 1 499 nema ni p mjesečno
  < 0,05. Zlato H4 i forex H4, još 3 000 + 3 000 pravila (krug 157): 0.
- Kripto na 87 NOVIH coinova (krug 156) s presudom po mjesečnom zbroju R: 0 / 1 500 (trend pozitivan u 121 / 140
  slučajeva, ali mjesečno nije dokazan) — podupire obitelj trend pravila, ali ne dodaje nova.
- Kripto uz BTC kao vanjski signal (krug 155, 161 formalni prolaz): **odbačeno** — jedan BTC signal otvara 14
  tradeova istog dana, pa je p po tradeu napuhan; na mjesečnoj razini 0 / 161 prolazi BH. Zlato uz EUR i forex uz
  zlato (krug 155): 0. Zlato dnevno (PAXG, krug 153): premalo podataka, 0. BTC/ETH 1h (krug 154): 0.
- Tjedan isteka opcija (krug 149), prodaja puta na zlatu/EUR (krug 146), tjedni TSMOM na altcoinima (krug 136): pad.

Informativno, nije financijski savjet. NEPOTVRĐENO.
"""


def main() -> None:
    rank = json.loads((O / "night_rank.json").read_text()) if (O / "night_rank.json").exists() else []
    cc = {}
    if (O / "cluster_check.json").exists():
        cc = {(r["krug"], r["klasa"], r["id"]): r for r in json.loads((O / "cluster_check.json").read_text())}
    for r in rank:
        c = cc.get((r["krug"], r["klasa"], r["id"]))
        r["test"]["p_month"] = c["p_month_sum"] if c else None
        r["test"]["pos_months"] = c["pos_months"] if c else None
    shift = {}
    for sf, cl in (
        ("shift158.json", "zlato"),
        ("shift159.json", "kripto_h4"),
        ("shift160.json", "kripto"),
        ("shift175.json", "zlato"),
    ):
        if (O / sf).exists():
            for x in json.loads((O / sf).read_text()):
                shift[(x["krug"], cl, x["id"])] = x["robusno"]
    from lab.night_winners import NOTES

    for r in rank:
        if NOTES.get((r["krug"], r["klasa"], r["id"])):
            r["pravilo"] += f" ⚠ {NOTES[(r['krug'], r['klasa'], r['id'])]}"
        if shift.get((r["krug"], r["klasa"], r["id"])) is False:
            r["pravilo"] += " ⚠ ovisi o poravnanju svijeća"
    xc = {}
    if (O / "xcoin152.json").exists():
        for r in json.loads((O / "xcoin152.json").read_text())["rules"]:
            xc[r["key"]] = r
    lines = [HEAD]
    by: dict[str, list] = {}
    for r in rank:
        by.setdefault(r["klasa"], []).append(r)
    lines.append(
        "\n### Najrobusniji kandidati (automatski filtar)\n\nUvjeti: svaka godina testa Ø R > 0, zadnjih 12 mj. > 0, "
        "2× trošak > 0, p iz mjesečnog zbroja R < 0,05 (ispravka za istovremene tradeove), kod dnevnog kripta i drugi coinovi Ø R > 0; "
        "unutar klase poredano po mjesečnom p. Ovo je kratka lista za izbor.\n"
    )
    lines.append("| Klasa | # | Pravilo | Test n | Ø R | p | p mjesečno | Pad |")
    lines.append("|---|---|---|---|---|---|---|---|")
    short: dict[str, list] = {}
    for cls, rows in by.items():
        good = []
        for r in rows:
            t = r["test"]
            ys = t.get("years", {})
            x = xc.get(f"{r['krug']}-{r['id']}")
            ok = (
                ys
                and all(v["mean_r"] > 0 for v in ys.values())
                and (t.get("last12_mean_r") or 0) > 0
                and (r.get("dvostruki_trosak_mean_r") or 0) > 0
                and (x is None or (x["test"]["mean_r"] or 0) > 0)
                and (t.get("p_month") or 1) < 0.05
            )
            if ok:
                good.append(r)
        for r in sorted(good, key=lambda r: r["test"].get("p_month") or 1)[:5]:
            short.setdefault(cls, []).append(r)
            t = r["test"]
            txt = r["pravilo"].replace(" dana", f" svijeća ({TF[cls]})") if cls in TF else r["pravilo"]
            lines.append(
                f"| {LABEL.get(cls, cls)} | {r['krug']}-{r['id']} | {txt} | {t['n']} | {t['mean_r']:+.2f} | {r['p_test']:.1e} | {t['p_month']:.3f} | −{t['max_dd_r']:.1f} R |"
            )
    pairs = []
    for rs in short.values():
        for i, a in enumerate(rs):
            for b in rs[i + 1 :]:
                ma, mb = (cc.get((x["krug"], x["klasa"], x["id"]), {}).get("monthly") for x in (a, b))
                if ma and mb and len(ma) == len(mb) and np.std(ma) > 0 and np.std(mb) > 0:
                    pairs.append(f"{a['krug']}-{a['id']} ↔ {b['krug']}-{b['id']}: {np.corrcoef(ma, mb)[0, 1]:.2f}")
    if pairs:
        lines.append(
            "\n**Preklapanje (korelacija mjesečnih rezultata u testu, ista klasa):** "
            + "; ".join(pairs)
            + ". Blizu 1 = gotovo ista strategija — biraj par s nižom korelacijom ili jednu iz klase."
        )
    order = ["zlato", "zlato_h1", "kripto_novi", "kripto", "kripto_h4", "indeksi", "forex", "forex_h4", "forex_h1"]
    for cls in sorted(by, key=lambda c: order.index(c) if c in order else 99):
        rows = sorted(by[cls], key=lambda r: -(r["test"]["mean_r"] or 0))
        lines.append(f"\n### {LABEL.get(cls, cls)} — {len(rows)} pravila\n")
        lines.append(
            "| # | Pravilo | Test n | Ø R | p | p mjesečno | PF | win | Pad | 2× trošak | 12 mj. | Po godinama (Ø R) | Drugi coinovi |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            t = r["test"]
            x = xc.get(f"{r['krug']}-{r['id']}")
            xs = "—"
            if x:
                xt = x["test"]
                xs = f"{xt['mean_r']:+.2f} R (n {xt['n']}){' ✔' if x.get('passes') else ''}"
            l12 = "—" if t.get("last12_mean_r") is None else f"{t['last12_mean_r']:+.2f} ({t['last12_n']})"
            pf = "—" if t.get("pf") is None else f"{t['pf']:.2f}"
            pm = "—" if t.get("p_month") is None else f"{t['p_month']:.3f}"
            dbl = r.get("dvostruki_trosak_mean_r")
            txt = r["pravilo"].replace(" dana", f" svijeća ({TF[cls]})") if cls in TF else r["pravilo"]
            yrs = " ".join(f"{y[2:]}: {v['mean_r']:+.2f}" for y, v in t.get("years", {}).items())
            lines.append(
                f"| {r['krug']}-{r['id']} | {txt} | {t['n']} | {t['mean_r']:+.2f} | {r['p_test']:.1e} | {pm} | {pf} | "
                f"{t['win'] * 100:.0f} % | −{t['max_dd_r']:.1f} R | {dbl:+.2f} | {l12} | {yrs} | {xs} |"
            )
    lines.append(TAIL)
    DOC.write_text("\n".join(lines))
    print(DOC, sum(len(v) for v in by.values()), "pravila")


if __name__ == "__main__":
    main()
