import type { Page, Route } from "@playwright/test";

/** Mocked API: every /api call is answered in the browser. Unknown paths get 404 (screens must show "nema podataka").
 *  All values below are fixtures for the tests, not market data. */
export type Handler = (route: Route, url: URL) => unknown;

const H = 3600;
const now = Math.floor(Date.now() / 1000);

export const ME = { id: 1, name: "Marko", is_admin: true };

const candles = Array.from({ length: 400 }, (_, i) => {
  const t = 1736146800 + i * 900; // fixed fixture series, 15 min apart
  const c = 1.03 + Math.sin(i / 12) * 0.002 + i * 0.00001;
  return { time: t, open: c - 0.0002, high: c + 0.0006, low: c - 0.0007, close: c };
});

const BOT_T = candles[300].time;
export const BOTS = {
  disclaimer: "Informativno, nije financijski savjet. Botovi samo signaliziraju i papirnato prate; aplikacija ne izvršava naloge.",
  bots: [
    {
      key: "gap", name: "Vikend gap FX", group: "Forex", category: "PORTFELJ217", tf: "1h", markets: ["EURUSD", "GBPUSD"], round: "216 · papirno 217",
      evidence: "prošao backtest · krhko", tone: "amber", rule: "Ako se tjedan otvori s gapom većim od 0,5 ATR, trejd prema zatvaranju gapa.",
      backtest: { period: "2005-01 → 2026-11", win_pct: 65.5, rr: 0.82, expectancy: 0.1886, unit: "R", trades: 661, trades_per_year: 30.2, annual_pct: 5.63, monthly_pct: 0.47,
        positive_months_pct: 36.1, max_dd_pct: -10.6, years: { "2024": 4.1, "2025": -1.2 }, curve: [["2024-01", 0], ["2024-06", 2.5], ["2025-01", 4.1], ["2025-06", 2.9]], note: "Testni podaci za e2e." },
      status: "radi", message: null, open: 1, paper: { since: "2026-12-12", n: 0, mean: null, unit: "R" },
      plans: [{ symbol: "EURUSD", friday: "2026-12-11", friday_close: 1.05, short_above: 1.054, long_below: 1.046 }],
      trades: [{ symbol: "EURUSD", side: "long", state: "otvoren", time: BOT_T, entry: 1.0335, sl: 1.03, tp: 1.037, note: "Gap dolje 0,7 ATR, cilj petkovo zatvaranje." }],
    },
  ],
};
export const FEED = {
  disclaimer: "Informativno, nije financijski savjet. Samo signali; aplikacija ne izvršava naloge.",
  enabled: { TRADING: true, ICT_FVG: false },
  items: [
    { id: "sig:1", source: "ICT_FVG", source_name: "ICT FVG", status: "NIJE PROŠLO TEST", symbol: "EURUSD", side: "short", state: "signal", phase: "order_ready", time: BOT_T,
      entry: 1.034, sl: 1.0355, tp: 1.031, rr: 2, result: null, unit: "R", reason: "Medvjeđi FVG nakon uzimanja likvidnosti iznad azijskog maksimuma.", tf: "5m", is_demo: false, enabled: false, taken: null, smt: false, strategy: "ICT_FVG", push_key: "ICT_FVG" },
    { id: "sig:2", source: "TRADING", source_name: "SimpleICT strategy (zajednička, intraday)", status: "NIJE PROŠLO TEST", symbol: "EURUSD", side: "long", state: "zatvoren", phase: "tp", time: BOT_T - 3600,
      entry: 1.032, sl: 1.031, tp: 1.034, rr: 2, result: 2, unit: "R", reason: "H4 FVG bias gore, CISD na M15.", tf: "5m", is_demo: false, enabled: true, taken: null, smt: true, strategy: "TRADING", push_key: "TRADING" },
  ],
};

const LIVE0 = { n: 0, win_pct: null, rr: null, total: null, worst: null, best: null, unit: "R", open: 0 };
export const HUB = {
  disclaimer: "Informativno, nije financijski savjet.",
  items: [
    { key: "gap", kind: "bot", name: "Vikend gap FX", group: "Botovi", push_key: "PORTFELJ217", status: "prošao backtest · krhko", tone: "amber", tf: "1h",
      markets: ["EURUSD"], rule: "Ako se tjedan otvori s gapom većim od 0,5 ATR, trejd prema zatvaranju gapa.", how: "Bot redovito učita svježe 1h svijeće.",
      backtest: { period: "2005-01 → 2026-11", win_pct: 65.5, rr: 0.82, expectancy: 0.19, unit: "R", trades: 661, total: 5.6, total_label: "godišnje %", max_dd: -10.6, max_dd_unit: "%", note: "" },
      mode: "paper", in_bot: true, push: true, smt: false, push_shared_with: ["IBS indeksi"], live: { ...LIVE0, open: 1 }, last: [] },
    { key: "TRADING", kind: "simpleict", name: "SimpleICT strategy", group: "SimpleICT", push_key: "TRADING", status: "NIJE PROŠLO TEST", tone: "amber", tf: "5m",
      markets: ["EURUSD", "GBPUSD", "XAUUSD"], rule: "W/D/H4/H1 FVG → sweep + SMT + CISD → limit.", how: "Bot redovito učita svježe M5 svijeće.",
      backtest: { period: "test dio", win_pct: 18.5, rr: null, expectancy: -0.3, unit: "R", trades: 252, total: -40.2, max_dd: -29.5, max_dd_unit: "R", note: "test dio" },
      mode: "signal", in_bot: false, push: true, smt: false, push_shared_with: [], live: LIVE0, last: [] },
    { key: "ICT_FVG", kind: "ict", name: "ICT FVG", group: "ICT modeli", push_key: "ICT_FVG", status: "NIJE PROŠLO TEST", tone: "red", tf: "5m",
      markets: ["EURUSD"], rule: "sweep likvidnosti → MSS → ulaz limitom na rubu FVG-a", how: "Bot redovito učita svježe M5 svijeće.",
      backtest: { period: "krug 66", win_pct: 33.2, rr: 2, expectancy: -0.38, unit: "R", trades: 1036, total: -397.3, max_dd: null, max_dd_unit: "R", note: "" },
      mode: "signal", in_bot: false, push: false, smt: false, push_shared_with: [], live: LIVE0, last: [] },
  ],
};
export const REPORT = {
  period: "dan", since: "2026-12-10T12:00:00Z", until: "2026-12-11T12:00:00Z", signals: 2, open: 1,
  total_r: { n: 1, win_pct: 100, rr: null, total: 2, worst: 2 },
  rows: [{ key: "TRADING", name: "SimpleICT strategy", unit: "R", signals: 1, open: 0, n: 1, win_pct: 100, rr: null, total: 2, worst: 2, best: 2, state: "u plusu", enabled: true }],
  note: "Zbrajaju se samo zatvoreni trejdovi.", disclaimer: "Informativno, nije financijski savjet.",
};

export const STRATEGY = {
  id: 7, name: "Donchian BTC", family: "donchian", family_name: "Donchian proboj", params: { n: 20 }, ui_params: {}, symbols: ["BTCUSDT"],
  market: "crypto", tf: "H4", status: "active", source: "manual", rules: ["Ulaz na proboj 20-svijećnog kanala."], created_at: "2026-11-01T10:00:00Z",
  activated_at: "2026-11-01T10:00:00Z", backtest_status: "ok", oos: { n: 41, win: 0.39, mean_r: 0.04, sum_r: 1.6, pf: 1.07, max_dd_r: 6.2, p: 0.38 },
  oos_pass: false, suspicious: [], job: null, validated: false,
  forward: {
    signals: 6, open: 1, closed: 5, mean_r: -0.1, sum_r: -0.5, win: 0.4, p: 0.62, equity: [1, 0, -1, 0.5, -0.5], since: "2026-11-01T10:00:00Z",
    criteria: { n: { need: "≥ 30", have: 5, ok: false }, mean_r: { need: "> 0", have: -0.1, ok: false }, p: { need: "< 0.05", have: 0.62, ok: false } },
    criteria_met: false, execution: { locked: true, status: "zaključano: forward test još nema 30 zatvorenih signala" },
    control_mirror: { n: 5, mean_real: -0.1, mean_control: 0.05, diff: -0.15, p: 0.7 },
    execution_quality: { market_signals: 4, median_lag_s: 42, median_slip_r: 0.012, fresh: 4, note: "Kašnjenje = od zatvaranja svijeće do signala." },
    expected: { mean_r: 0.04, sd_r: 1.3, n_oos: 41 },
  },
  backtest: {
    status: "ok", period: [1640995200, 1764547200], cut: 1735689600, verdict: "Out-of-sample ne prolazi kriterij (p 0,38).",
    in_sample: { n: 96, win: 0.41, mean_r: 0.09, sum_r: 8.6, pf: 1.16, max_dd_r: 7.1, p: 0.21 },
    out_of_sample: { n: 41, win: 0.39, mean_r: 0.04, sum_r: 1.6, pf: 1.07, max_dd_r: 6.2, p: 0.38 },
    equity: [{ t: 1641000000, r: 1 }, { t: 1700000000, r: 6 }, { t: 1735689600, r: 8.6 }, { t: 1764547200, r: 10.2 }],
    trades_per_week: 0.6, sources: { BTCUSDT: "binance" }, suspicious: [],
    controls: {
      mirror: { n: 41, mean_real: 0.04, mean_control: -0.02, diff: 0.06, p: 0.4 },
      random_time: { runs: 30, p: 0.55, mean_real: 0.04, mean_random: 0.05, random_p5: -0.2, random_p95: 0.25 },
      beats_chance: false, note: "Suprotni smjer i nasumično vrijeme.",
    },
  },
  signals: [{ id: 1, symbol: "BTCUSDT", direction: "long", phase: "closed", entry: 90000, stop: 88000, target: 94000, rr: 2, result_r: 1, time: now - 50 * H, created_at: new Date((now - 50 * H) * 1000).toISOString() }],
};

const JOBS = ["user_strategies", "refresh_quotes", "backup"].map((job, k) => ({
  job, label: ["Moje strategije (signali korisnika)", "Cijene", "Backup baze"][k], status: ["radi", "kasni", "greška"][k], expect_s: [1200, 1200, 93600][k],
  last_run: now - 300, last_ok: [now - 300, now - 7200, now - 200000][k], duration: 1.4, runs: 120, fails: [0, 1, 4][k], streak_fail: [0, 0, 3][k],
  last_error: k === 2 ? "PermissionError: lab/output/backups" : null,
}));

export const CHALLENGE = { id: "ab12cd34", title: "Petak EURUSD", symbol: "EURUSD", tf: "M15", around: candles[200].time, created_by: "Marko", created_at: "2026-12-01T10:00:00Z" };

export const PRESJEK = {
  v: 2, key: "2026-W52", title: "PRESJEK TRŽIŠTA | 21.–25. prosinca", from: "2026-12-21", to: "2026-12-25", generated_at: "2026-12-21T05:43:00Z",
  usd: { tone: 2, head: "USD jača – dolar raste, a kratki prinosi SAD-a idu gore (tržište računa na strožiji Fed).", text: "USD jača", as_of: "2026-12-18",
    kpis: [{ label: "Dolar (širok)", value: "121,0", chg: "+1,9 %" }, { label: "US 2Y", value: "4,86 %", chg: "+23 bp" }, { label: "US 10Y", value: "5,02 %", chg: "+10 bp" }] },
  week: { head: "Praznični tjedan – tanka likvidnost, moguće nagle oscilacije.", holidays: [], events: [],
    agenda: [{ date: "2026-12-23", day: "Sri", time: "14:30", ccy: "USD", title: "Core PCE Price Index m/m", kind: "event" }, { date: "2026-12-25", day: "Pet", time: "", ccy: "", title: "Božić – tržišta praktično stoje", kind: "holiday" }] },
  focus: [{ symbol: "EURUSD", dir: -1, head: "EURUSD – SELL bias", lines: [], side: "SELL", why: "ECB golubinji, Fed jastrebovski.", tf_s: "4/4 timeframea bearish, fundamenti se slažu",
    zone_s: "1,073 – 1,078", targets_s: ["1,061 (min prošlog tjedna)", "1,055 (mjesečni min)"], inval_s: "D zatvaranje iznad 1,078" }],
  avoid: [{ symbol: "USDJPY", flag: "", why: "tehnika i fundamenti se ne slažu" }],
  oil: null, oil_kpi: { label: "Nafta WTI", value: "61,20 $", chg: "+7,0 %" },
  rule: "Ulaz tek kad cijena dođe u zonu i pokaže reakciju (CISD, iFVG ili CHoCH na nižem timeframeu, vidi Agentski stol). Ne juriti cijenu, posebno ne pred važne objave. Pazi na rizik i lot.",
  note: "Informativno, nije financijski savjet.", weeks: ["2026-W52", "2026-W51"],
};

const SENT = { strategies: ["Donchian BTC", "SimpleICT strategy"], days: 90, items: [
  { id: "sig:12", strategy: "TRADING", source: "TRADING", push_key: "TRADING", source_name: "SimpleICT strategy", status: "", symbol: "EURUSD", side: "short", state: "signal", phase: "order_ready",
    time: 1764756000, entry: 1.05, sl: 1.052, tp: 1.046, rr: 2, result: null, unit: "R", reason: "", tf: "5m", is_demo: false, enabled: true, taken: null, smt: false, signal_id: 12, decision: null, mine: false, in_bot: false },
  { id: "sig:11", strategy: "USER:7", source: "USER:7", push_key: null, source_name: "Donchian BTC", status: "moja strategija", symbol: "BTCUSDT", side: "long", state: "zatvoren", phase: "closed",
    time: 1764583200, entry: 90000, sl: 88000, tp: 94000, rr: 2, result: 1.8, unit: "R", reason: "", tf: "1d", is_demo: false, enabled: true, taken: null, smt: false, signal_id: 11,
    decision: { decision: "usao", reason: null, tags: [], result_r: null }, mine: true, in_bot: false },
] };

const ROUTES: Record<string, unknown> = {
  "/api/signals/sent": SENT,
  "/api/news-desk/presjek": PRESJEK,
  "/api/trading/signals": { items: [
    { id: 11, decision: { decision: "usao", reason: null, tags: [], result_r: null }, strategy: "Donchian BTC", strategy_id: 7, mine: true, symbol: "BTCUSDT", direction: "long", phase: "closed", entry: 90000, stop: 88000, target: 94000, rr: 2, result_r: 1.8, is_demo: false, created_at: "2026-12-01T10:00:00Z" },
    { id: 12, decision: null, strategy: "markova_v2", strategy_id: null, mine: false, symbol: "EURUSD", direction: "short", phase: "order_ready", entry: 1.05, stop: 1.052, target: 1.046, rr: 2, result_r: null, is_demo: false, created_at: "2026-12-02T10:00:00Z" },
  ] },
  "/api/trading/prop": {
    enabled: true, allowed: false, reasons: [{ code: "news", text: "važna vijest za 10 min: USD: CPI m/m" }],
    rules: { enabled: true, daily_loss_pct: 4, max_loss_pct: 8, max_trades_day: 3, max_losses_row: 3, news_min: 15, risk_pct: 0.5, start: null },
    today_pnl_pct: -1, total_pnl_pct: -1, open_risk_pct: 0.5, day_used_pct: 1.5, day_left_pct: 2.5, total_used_pct: 1.5,
    total_left_pct: 6.5, trades_today: 2, losses_row: 1, source: "tradeovi upisani u Portfelj i dnevnik",
  },
  "/api/trading/discipline": {
    signals: 2, decided: 1, undecided: 1, counts: { usao: 1, preskocio: 0, propustio: 0 }, follow_rate: 1, closed: 1, mean_r_all: 1.8, mean_r_taken: 1.8, mean_r_skipped: null,
    sum_r_taken: 1.8, sum_r_all: 1.8, n_taken: 1, n_skipped: 0, top_reasons: [], verdict: "Premalo zabilježenih zatvorenih signala za zaključak (1/10).", note: "Informativno.",
  },
  "/api/trading/weekly": { title: "Tjedni izvještaj: 2 signala, 1 zatvoreno, Σ +1.80 R", body: "Strategija Donchian BTC: forward 5/30. Sljedeće: čekaj signale.", from: "2026-11-26", to: "2026-12-03" },
  "/api/trading/calendar/next": { items: [{ title: "USD CPI m/m", summary: null, at: new Date(Date.now() + 42 * 60000).toISOString(), in_min: 42, pushed: true, is_demo: false }] },
  "/api/search": { items: [{ symbol: "US500", name: "S&P 500", asset_class: "index", in_watchlist: true }, { symbol: "SPY", name: "SPDR S&P 500 ETF", asset_class: "etf", in_watchlist: false }] },
  "/api/desk/accuracy": {
    puls: { n_recs: 0, n_demo: 12, verdict: "", edge: null, horizons: {} }, prilike: { n_recs: 0, n_demo: 4, verdict: "", edge: null, horizons: {} },
    signals: { n: 0, win: null, avg_r: null }, bench_real: false,
    mine: [{ id: 7, name: "Donchian BTC", status: "active", closed: 5, mean_r: -0.1, win: 0.4, p: 0.62, criteria_met: false, expected_mean_r: 0.04 }],
    why_empty: ["Nema TWELVEDATA_API_KEY: dionice i ETF-ovi su DEMO i ne broje se."], forward: { meta: {}, summary: {} }, note: "",
    trend_h4: {
      status: "ok", name: "A Trend Following · Donchian H4 (krug 36)", rule: "H4 Donchian 20 + EMA 50/200.", criteria: "≥ 100 zatvorenih tradeova",
      forward_start: "2026-12-05T00:00:00+00:00", updated_at: "2026-12-05T11:07:00+00:00", backtest: { mean_r: 0.104, oos_mean_r: 0.132 },
      summary: { n: 0, mean_r: null, sum_r: 0, win: null, p: null, state: "premalo", text: "0/100 zatvorenih tradeova — prije 100 nema zaključka." },
      markets: [
        { symbol: "ETHUSDT", status: "ok", price: 1390.96, open: { direction: "short", entry: 1364.48, sl: 1483.45, entry_time: 1796436000 }, pending: null, closed: [] },
        { symbol: "EURUSD", status: "nema podataka: čeka OANDA_API_KEY", closed: [] },
      ],
    },
  },
  "/api/me": ME,
  "/api/strategies": { items: [STRATEGY], max_active: 5, unlock: { n: 30, mean_r: 0, p: 0.05 }, disclaimer: "Informativno, nije financijski savjet." },
  "/api/strategies/7": STRATEGY,
  "/api/strategies/markets": {
    markets: [
      { symbol: "EURUSD", label: "EUR/USD", kind: "fx", source: "histdata", intraday: true, tfs: ["M5", "M15", "H1", "H4", "D"], start: "2022-01-03", end: "2025-12-31", available: true },
      { symbol: "BTCUSDT", label: "Bitcoin", kind: "crypto", source: "binance", intraday: true, tfs: ["M5", "M15", "H1", "H4", "D"], start: "2020-01-01", end: "", available: true },
    ],
    families: { donchian: { name: "Donchian proboj", params: { n: [20, 55] }, intraday_only: false } }, note: "",
  },
  "/api/backtest/families": { families: { donchian: { name: "Donchian proboj", params: { n: [20, 55] } } }, symbols: ["EURUSD"], years: [2024], active: null },
  "/api/backtest/manual": { items: [], n: 0, sum_r: 0, win: null },
  "/api/challenges": { items: [{ ...CHALLENGE, participants: 2, mine: null }], is_admin: true },
  [`/api/challenges/${CHALLENGE.id}`]: { ...CHALLENGE, tag: `izazov:${CHALLENGE.id}`, results: [{ user: "Ana", user_id: 2, n: 3, sum_r: 2.5, mean_r: 0.83, win: 0.67 }, { user: "Marko", user_id: 1, n: 2, sum_r: -1, mean_r: -0.5, win: 0 }] },
  "/api/mt5/status": {
    symbols: [
      { symbol: "EURUSD", status: "ok", broker_symbol: "EURUSDm", server: "Exness-MT5Trial", bars: 129600, first: "2026-09-08 00:00:00", last: "2026-12-07 13:58:00", received_at: "2026-12-07T13:59:00Z", spread_median_30d: 0.00008, spread_p90_30d: 0.00011, model_spread: 0.00012, ratio_to_model: 0.67 },
      { symbol: "US500", status: "no_data" },
    ],
    note: "Podaci s MT5 DEMO računa, samo čitanje. SmartTrade ne šalje naloge.", disclaimer: "Informativno, nije financijski savjet.",
  },
  "/api/system": {
    jobs: JOBS, summary: { radi: 1, kasni: 1, "greška": 1, "čeka prvo pokretanje": 0 }, worker_started: now - 86400,
    signals_per_day: Array.from({ length: 15 }, (_, i) => ({ day: new Date((now - (14 - i) * 86400) * 1000).toISOString().slice(0, 10), shared: i % 3, users: i % 2 })),
    users: 3, active_strategies: 2, backups: [{ file: "smarttrade_2026-12-02_0219.json.gz", bytes: 52000, at: "2026-12-02T02:19:00Z" }], note: "Upozorenja idu adminu.", is_admin: true,
  },
  "/api/fundamental/deep/US500": {
    symbol: "US500", name: "S&P 500", asset_class: "index", price: 6000, is_demo: false, validated: false,
    note: "Informativno, nije financijski savjet. Pravila su opisna i nisu zasebno backtestirana.",
    agreement: { all: false, dir: 0, n: 2, text: "Usklađenost 2/3" },
    pillars: {
      macro: { dir: -1, score: -0.6, why: ["FRED DGS2 (2-g. prinos SAD) 4.10 %, promjena 20 dana +15 bp"], how: ["Kako: viši kratkoročni prinosi znače skuplji novac → pritisak na dionice."], cot: [], news_score: null, calendar: [{ time: "2026-12-05T13:30:00Z", title: "USD Non-Farm Payrolls", ccy: ["USD"], is_demo: false }], status: "ok" },
      options: { available: false, ok: false, dir: null, why: "Opcijski podaci (OI, GEX, skew) za ovaj element nisu javno dostupni. Pokrivenost: BTC i ETH (Deribit)." },
      orderflow: { dir: -1, text: "Cijena je ISPOD područja vrijednosti (VAL): prodavači prihvaćaju niže cijene.", profile_5d: { poc: 6050, vah: 6080, val: 6020, kind: "volumen", bars: 120 }, profile_60d: { poc: 5900, vah: 6100, val: 5800, kind: "volumen", bars: 60 }, text_60d: "", dir_60d: 0, footprint: false },
    },
    stats: {
      source: "twelvedata", demo: false, n: 400, sigma_d_pct: 1.0, sigma_y_pct: 16, atr_d: 60,
      ranges: [{ label: "1 tjedan", days: 5, s1_lo: 5867, s1_hi: 6136, s2_lo: 5737, s2_hi: 6275, move_pct: 2.26 }],
      drift_20: { ret_pct: -1.2, t: -0.8 }, drift_250: { ret_pct: 12, t: 1.4 },
      reaction: { ok: true, window: 20, fwd: 5, base_up: 0.56, low: { n: 40, up: 0.6, mean_pct: 0.4, p: 0.62, significant: false }, high: { n: 50, up: 0.58, mean_pct: 0.2, p: 0.88, significant: false } },
      updown: { up: { name: "VAL 5D", price: 6020, src: "volumen" }, down: { name: "PWL", price: 5900, src: "dnevne svijeće" }, p_up_first: 0.83 },
    },
    levels: [
      { name: "VAL 5D", price: 6020, src: "volumen", dist_pct: 0.33, side: "iznad", touch_5d: 0.8, touch_21d: 0.9 },
      { name: "PWL", price: 5900, src: "dnevne svijeće", dist_pct: -1.67, side: "ispod", touch_5d: 0.3, touch_21d: 0.6 },
    ],
    synthesis: {
      short: { dir: -1, word: "DOLJE", horizon: "dani do tjedan", factors: [{ name: "Order flow (5D profil)", dir: -1, text: "položaj prema VAH/VAL" }, { name: "Dnevni bias (D)", dir: -1, text: "" }], plan: { target: 5900, invalidation: 6080, p_target_first: 0.6, days: 5 } },
      long: { dir: 0, word: "NEUTRALNO", horizon: "mjeseci", factors: [{ name: "Makro (FRED)", dir: -1, text: "ocjena -0.6" }], plan: null },
    },
  },
  "/api/agents/EURUSD": {
    symbol: "EURUSD", name: "EUR/USD", asset_class: "fx", price: 1.1, is_demo: false, round: 28,
    note: "Informativno, nije financijski savjet.",
    bull: { score: 6, args: [{ name: "Order flow (5D profil)", w: 2, text: "položaj prema VAH/VAL", horizon: "short" }, { name: "Makro (FRED)", w: 2, text: "ocjena +0.80", horizon: "long" }, { name: "H4 bias", w: 1, text: "", horizon: "short" }, { name: "Tjedni bias (W)", w: 1, text: "", horizon: "long" }] },
    bear: { score: 1, args: [{ name: "Moment 20D", w: 1, text: "-0.40 %, t=-1.2", horizon: "short" }] },
    risk: { veto: [], notes: ["Omjer nagrada/rizik 1.60.", "Veličina pozicije: ~0.5 lot (rizik 0,5 % = 50 EUR)"] },
    judge: { direction: 1, verdict: "KUPI", net: 5, threshold: 4, why: "Bik 6 : Medvjed 1 → neto +5 ≥ 4: KUPI.", plan: { target: 1.108, invalidation: 1.095, p_target_first: 0.38, days: 5 }, rr: 1.6 },
    agreement: { text: "Usklađenost 2/3" },
  },
  "/api/agents/tools": {
    round: 37, n_origins: 999, note: "Kriteriji su zapisani prije testa.", disclaimer: "Informativno, nije financijski savjet.",
    projects: [
      { name: "Kronos", claim: "AI model treniran na svijećama", status: "ne prolazi", why: "Pogodak smjera 24 h: 50.4 %" },
      { name: "hummingbot / JaneStreetETC22", claim: "market making", status: "ne prolazi analitički", why: "naknada > spread" },
    ],
  },
  "/api/council": {
    round: 39, hermes: "fiksno pravilo (Claude isključen)", validated: false, note: "Vijeće samo preporučuje; nalog se nikad ne šalje. Informativno, nije financijski savjet.",
    measure: { take: { n: 4, mean_r: 0.3 }, skip: { n: 2, mean_r: -0.4 }, p: null, passed: false, state: "premalo: UZMI 4/50, PRESKOČI 2/20 zatvorenih", criteria: "n(UZMI) ≥ 50" },
    items: [{ id: 7, symbol: "EURUSD", direction: "long", strategy: "marko_v4", phase: "order_ready", created_at: "2026-12-05T09:05:00Z", result_r: null, validated: false,
      decision: "PRESKOČI", shared_decision: "UZMI", my_decision: null,
      agents: [
        { agent: "Atlas", role: "makro", stance: "za", text: "makro ocjena +0.40: za" },
        { agent: "Lumen", role: "vijesti", veto: false, text: "nema važne vijesti u ±15 min" },
        { agent: "Hydra", role: "ocjena", grade: "B", veto: false, text: "ocjena B (2/3)" },
        { agent: "Sentinel", role: "rizik", veto: true, text: "2 gubitka zaredom: pauza do sutra" },
        { agent: "Hephaestus", role: "plan", text: "ulaz 1.10000 · SL 1.09000 · TP 1.12000 · RR 2.0" },
        { agent: "Mnemosyne", role: "dnevnik", text: "zapisano" },
        { agent: "Hermes", role: "odluka", decision: "UZMI", by: "pravilo", text: "Ocjena B, makro za." },
      ] }],
  },
  "/api/qt": {
    updated_at: "2026-12-07T05:31:00Z", backtest_note: "U backtestu (krug 20/21) QT nije prošao, pa signal služi samo kao opis.", disclaimer: "Informativno, nije financijski savjet.",
    paper: { n: 0, mean_r: null, win: null },
    signals: [{ key: "qt:EURUSD:2026-12-06", symbol: "EURUSD", dir: 1, entry: 1.103, stop: 1.099, target: 1.11, rr: 1.75, at: "2026-12-07T05:31:00Z", why: "Q2 je uzeo Q1 low.", result_r: null }],
    states: [{ symbol: "EURUSD", status: "ok", price: 1.103, day_quarter_name: "London", cycles: [
      { cycle: "day", quarter: 2, phase: "M · manipulacija", true_open: 1.102, vs_true_open: "iznad", bias: 1, happened: "Q2 je uzeo Q1 low 1.10000 (manipulacija prema dolje).", expect: "QT očekuje distribuciju PREMA GORE." },
      { cycle: "year", quarter: 4, phase: "X · preokret ili nastavak", true_open: 1.08, vs_true_open: "iznad", bias: 0, happened: "Q2 je ostao unutar Q1 raspona.", expect: "Manipulacije još nema." } ] },
      { symbol: "US500", status: "nema podataka", cycles: [] }],
  },
  "/api/carry": {
    state: { since: "2026-12-08T00:19:00+00:00", updated_at: "2026-12-08T00:19:00+00:00", closed: [],
      coins: { BTC: { on: true, apy7: 0.124, apy3: 0.08, opened: "2026-12-08T00:19:00+00:00", funding: 0.0003, pnl: -0.0012 }, ETH: { on: false, apy7: 0.04, apy3: 0.02 } } },
    paper: { n: 0, sum_pct: null },
    backtest: { "B/pooled": { annual_pct: 6.1, mean_month_pct: 0.499, p: 0, worst_month_pct: -0.38, years_positive: "5/6", years_pct: { "2024": 7.34 }, pass: true, time_in_market_pct: 36 } },
    rules: "pravila", source: "Deribit", disclaimer: "Informativno, nije financijski savjet.",
  },
  "/api/donchian": {
    rules: "Donchian 20, SMA 100, SL 2×ATR, trailing 3×ATR.", source: "github.com/Tttiiimmm-code/trading-bot", disclaimer: "Informativno, nije financijski savjet. Prošli rezultati ne jamče buduće.",
    live: { since: "2026-12-07T00:00:00Z", paper: { n: 0, mean_r: null }, markets: [
      { market: "BTC", status: "ok", last: { time: "2026-12-07T00:00:00Z", close: 60000, atr: 900, upper: 61000, lower: 57000, regime: 58000 }, pending: null,
        position: { side: "long", entry: 59000, stop: 58100, trail: 2700, atr: 900, signal: "2026-12-06T16:00:00Z", open: "2026-12-06T20:00:00Z", initial_stop: 57200, size: { risk_pct: 0.5, risk_usd: 50, units: 0.0556, notional: 3280, account: 10000 } },
        backtest: { n: 420, mean_r: 0.2, win: 0.36, pf: 1.3, since: "2017-08-20" }, forward: [] },
      { market: "AVAX", status: "nema podataka" }] },
    reproduction: { published: { n: 4053, mean_r: 0.169, t: 5.68, cagr: 0.345, max_dd: -0.351, sharpe: 1.29 }, reference_r: { n: 4062, mean_r: 0.148, t: 5.0 },
      metrics_1pct: { n: 4062, mean_r: 0.15, p: 0.0001, pf: 1.27, win: 0.35, avg_rr: 2.3, max_dd: -0.7, sharpe: 1.0, months_positive: 0.65, without_top5_mean_r: 0.13, mc_total_r_p05: 400,
        years: { "2024": { n: 511, r: 120 } }, months: { "2024-01": 0.05, "2024-02": -0.02 }, long: { n: 2209, mean_r: 0.19 }, short: { n: 1853, mean_r: 0.1 } },
      portfolio_05pct_max5: { cagr: 0.21, max_dd: -0.32, sharpe: 0.96, years: { "2024": 0.49 }, trades_taken: 2794, note: "kapital na zatvorenim tradeovima" }, after_publication: { n: 112, mean_r: 0.05 } },
    verify: { reference: 4062, mine: 4062, same: 4062, share: 1 },
    mine: { no_data: { US30: "nema besplatnih podataka" }, instruments: {
      EURUSD: { as_is_h4: { n: 148, mean_r: -0.12, pf: 0.8, max_dd: -0.26, years: { "2025": { n: 43, r: -10.5 } } }, walk_forward: { picks: [{ train_end: "2024-01-01", tf: "H4", cfg: { entry_period: 55, stop_mult: 3, trail_mult: 3, regime: 100, allow_short: true } }], oos: { n: 25, mean_r: -0.27, p: 0.94, pf: 0.48 } }, passes: false, suspicious: false } } },
    vwap_video: { video_claim: { n: 396, win: 0.566, pf: 1.92 }, no_volume: "FX nema volumen.", variants: { EMA9: { train: { n: 9000, mean_r: -0.9 }, test: { n: 8000, mean_r: -0.95, gross_mean_r: -0.05, cost_in_r_median: 0.9 }, passes: false } } },
  },
  "/api/orderflow": {
    rules_e: "Model E (samo uživo): order book + sweep.", descr: {}, disclaimer: "Informativno, nije financijski savjet. Prošli rezultati ne jamče buduće.",
    report: { no_data: { US30: "nema besplatnih podataka" }, alpha: 0.0029, k_tests: 17, news_events: 120, passed: [],
      sources: { "BTCUSDT, ETHUSDT": "Binance taker buy volumen." },
      groups: { crypto: { A: { text: "CVD divergencija + sweep", tp_r: 2, in_sample: { n: 300, mean_r: -0.1 }, validation: { n: 80, mean_r: -0.05 },
        oos: { n: 400, mean_r: -0.12, p: 0.99, pf: 0.8, win: 0.3, max_dd: -0.2, months_positive: 0.4 }, oos_gross_mean_r: 0.02, median_stop_pct: 0.6,
        regimes_oos: { sesija: { London: { n: 100, mean_r: -0.1 } } }, oos_by_quarter: { "2025Q1": { n: 50, mean_r: -0.2 } }, passes: false, suspicious: false } } } },
    live_e: { since: "2026-12-07T00:00:00Z", updated_at: "2026-12-07T00:05:00Z", open: [], closed: [], paper: { n: 0, mean_r: null, win: null },
      markets: { BTCUSDT: { status: "ok", imbalance: 0.05, price: 60000 }, ETHUSDT: { status: "nema podataka" } } },
  },
  "/api/news-bot": {
    round: 40, status: "ok", passed: [], updated_at: "2026-12-06T00:29:00Z", missing: [], tone_ok: ["bitcoin"], note: "Signali su papirnati. Informativno, nije financijski savjet.",
    backtest: { alpha: 0.0083, tone_queries: ["bitcoin"], rules: {
      A1: { text: "Iznenađenje u objavi (PROXY), drži 1 d", pooled: { n: 516, mean_pct: -0.22, half1_pct: -0.23, half2_pct: -0.22, p: 0.99 }, passes: false, suspicious: false },
      B5: { text: "Smjer reakcije na dan objave → nastavak, drži 5 d", pooled: { n: 311, mean_pct: 0.08, half1_pct: 0.11, half2_pct: 0.06, p: 0.37 }, passes: false, suspicious: false } } },
    paper: { A1: { n: 0, mean_pct: null, open: 1 } },
    recent: [{ id: "A1:BTCUSDT:2026-12-05", rule: "A1", symbol: "BTCUSDT", day: "2026-12-05", dir: -1, entry: 60000, hold: 1, net_pct: null }],
  },
  "/api/hunt": {
    status: "ok", message: null, rounds: 3, ideas_total: 18, alpha_next: 0.0026, reached: { trening: 15, validacija: 1, test: 2 },
    winners: [], proposer: "nasumični generator", llm_available: false, disclaimer: "Informativno, nije financijski savjet.",
    periods: { train: "2021–2023", valid: "2024", test: "2025-01-01 – 2026-11-30" },
    recent: [{ id: 11, round: 2, proposer: "nasumični generator", text: "LONG: zatvaranje iznad najvišeg high-a zadnjih 41 svijeća", timeframe: "H4",
      verdict: "pao na testu", train: { n: 191, mean_r: 0.21, p: 0.01, win: 0.4, pf: 1.3 }, valid: { n: 40, mean_r: 0.3, p: 0.1, win: 0.4, pf: 1.4 },
      test: { n: 70, mean_r: 0.19, p: 0.09, win: 0.4, pf: 1.3 }, alpha: 0.0045 }],
  },
  "/api/quant/walls/BTCUSDT": {
    ok: true, symbol: "BTCUSDT", mid: 60000, bid_total: 400, ask_total: 380, source: "Binance spot knjiga naloga", note: "Samo prikaz.",
    bids: [{ price: 59030, qty: 120, usd: 7_100_000, dist_pct: -1.62 }], asks: [{ price: 61010, qty: 90, usd: 5_500_000, dist_pct: 1.68 }],
  },
  "/api/quant/options/BTC": {
    ok: true, currency: "BTC", index: 60000, moneyness: [0.9, 0.95, 1, 1.05, 1.1], atm_30d: 45.1, daily_move_pct: 2.36, skew_30d: 7.6,
    source: "Deribit javni API", note: "Ne govori smjer.",
    grid: [{ expiry: "2026-12-11", days: 4.6, forward: 60100, iv: [60.8, 53.3, 49.0, 47.9, 48.8] }, { expiry: "2027-01-29", days: 53.6, forward: 60400, iv: [48.8, 46.2, 44.2, 42.7, null] }],
  },
  "/api/agents": {
    round: 28, state: "premalo", text: "3/100 zatvorenih presuda — prerano za zaključak.", primary: { n: 3, mean_r: 0.2, win_rate: 0.33, control_mean_r: -0.1 }, vetoed: { n: 0 },
    counts: { total: 5, open: 2, directional: 4 }, criteria: "≥ 100 zatvorenih ne-vetiranih presuda radnika", desk: ["EURUSD", "XAUUSD"], validated: false, mine: [],
    recent: [{ id: 1, time: "2026-12-03T21:43:00Z", symbol: "XAUUSD", verdict: "PRODAJ", direction: -1, vetoed: false, bull: 1, bear: 6, price: 2140, target: 2110, invalidation: 2160, status: "closed", outcome: "cilj", r: 1.45, is_demo: false }],
  },
  "/api/bots": BOTS,
  "/api/strategy-hub": HUB,
  "/api/signals/report": REPORT,
  "/api/signals/take": { ok: true, taken: true, trade_id: 5 },
  "/api/signals/feed": FEED,
  "/api/trading/signal-sources": { items: [
    { key: "TRADING", name: "SimpleICT strategy (zajednička, intraday)", desc: "FVG → sweep → CISD", status: "live test", enabled: true },
    { key: "CRYPTO_TREND", name: "Kripto dnevni trend", desc: "dnevni trend", status: "prošao backtest · papirnato u tijeku", enabled: true },
    { key: "TREND", name: "Trend 12 mjeseci (ulaganja)", desc: "mjesečni trend", status: "live test", enabled: false },
  ] },
  "/api/signals/entry/EURUSD": { symbol: "EURUSD", bias: -1, is_demo: false,
    rows: [
      { tf: "H1", missing: false, items: [{ kind: "BOS", dir: -1, time: BOT_T, ago: 6, price: 1.09, text: "H1 medvjeđi BOS prije 6 svijeća" }] },
      { tf: "M30", missing: false, items: [] },
      { tf: "M15", missing: false, items: [
        { kind: "CISD", dir: -1, time: BOT_T, ago: 2, price: 1.091, text: "M15 medvjeđi CISD prije 2 svijeće" },
        { kind: "iFVG", dir: 1, time: BOT_T, ago: 9, price: 1.089, text: "M15 bikovski iFVG prije 9 svijeća" },
      ] },
      { tf: "M5", missing: false, items: [{ kind: "CHoCH", dir: -1, time: BOT_T, ago: 4, price: 1.0905, text: "M5 medvjeđi CHoCH prije 4 svijeće" }] },
      { tf: "M1", missing: true, items: [] },
    ],
    pick: { kind: "BOS", dir: -1, time: BOT_T, ago: 6, price: 1.09, text: "H1 medvjeđi BOS prije 6 svijeća", tf: "H1" },
    verdict: "Entry formiran u smjeru biasa: H1 medvjeđi BOS prije 6 svijeća." },
  "/api/signals/now/EURUSD": { symbol: "EURUSD", overall: -1, up: 1, down: 3, known: 4, headline: "cijena je u H4 medvjeđi FVG 1.0928–1.094", is_demo: false, note: "Opis stanja sada (zatvorene svijeće). Kao filtar nije zasebno testirano.",
    rows: [
      { tf: "W", dir: -1, target: 1.07, notes: [{ dir: -1, kind: "pd", text: "W premium (80 % raspona zadnjih 20 svijeća)", with: null }] },
      { tf: "D", dir: -1, target: 1.08, notes: [] },
      { tf: "H4", dir: -1, target: 1.085, notes: [{ dir: -1, kind: "fvg", text: "cijena je u H4 medvjeđi FVG 1.0928–1.094", with: null }] },
      { tf: "H1", dir: 1, target: 1.095, notes: [] },
    ],
    smt: { peers: ["GBPUSD", "AUDUSD"], found: [{ peer: "GBPUSD", tf: "1h", side: "short", text: "medvjeđi SMT: EURUSD je probio vrh zadnjih 20 svijeća, a GBPUSD nije" }], checked: [], text: "SMT se formira", note: "SMT je dodatna provjera." } },
  "/api/qt/market/US500": { symbol: "US500", status: "ok", tracked: true, price: 7066.17, day_quarter_name: "New York AM", is_demo: false, cycles: [
    { cycle: "day", quarter: 3, phase: "D · distribucija", true_open: 7050, vs_true_open: "iznad", bias: -1, happened: "Q2 je uzeo Q1 high 7080 (manipulacija prema gore).", expect: "QT očekuje distribuciju PREMA DOLJE." } ] },
  "/api/news-desk": { symbol: "US500", label: {}, cards: [], radar: [], note: "Vijesti su javne i cijena ih često već sadrži.",
    modules: [{ key: "macro", label: "MAKRO", value: "-0,9 · ok", state: "ok" }],
    log: [], stats: { n_recs: 0, news_archive_from: null, verdict: "čeka podatke", edge: null, historical_backtest: "", horizons: {} },
    selected: { symbol: "US500", name: "S&P 500", asset_class: "index", price: 7066.17, change_1d: -0.004, is_demo: false,
      components: { macro: -0.9, micro: null, news: -0.5, cot: null }, weights: { macro: 0.25, micro: 0.3, news: 0.25, cot: 0.2 },
      total: -0.9, rec: "PRODAJ", confidence: "srednja", reasons: [], risks: [], n_news: 2, n_scored: 1, macro_status: "ok",
      allocation: { max_fraction: 0.1, max_amount: 1000, etf_core_min: 0.6, rule: "" },
      news: [
        { time: "2026-12-14T07:00:00Z", title: "Fed hawkish: higher for longer", source: "Reuters", url: null, sentiment: -0.5, impact: "high", kind: "NEWS", meaning: "Vijest zvuči strože (više kamate) za Fed → skuplji novac → US500 češće ide DOLJE." },
        { time: "2026-12-16T13:30:00Z", title: "USD: CPI m/m", source: "Forex Factory", url: null, sentiment: 0, impact: "high", kind: "CALENDAR", meaning: "Najava: CPI m/m za SAD (prognoza 0.3%). Jači podaci ili viša inflacija znače dulje visoke kamate → US500 češće dolje." },
      ] } },
  "/api/news-desk/brief": { generated_at: "2026-12-14T08:00:00Z", week: { from: "2026-12-14", to: "2026-12-18" }, horizon: "swing", horizon_hr: "Swing (dani do 2 tjedna)", horizons: { intraday: "Intraday (isti dan)", swing: "Swing (dani do 2 tjedna)", invest: "Ulaganje (mjeseci+)" },
    selected: { symbol: "US500", name: "S&P 500", asset_class: "index", bias: "SELL", bias_hr: "SELL · prodaj", rec: "PRODAJ", score: -0.9, confidence: "srednja", components: "makro -0,9", headline: "Fundamenti i vijesti idu u korist pada US500.", why: ["prinosi rastu"], price: 7066.17, as_of: "2026-12-11", week_chg: -0.004, levels: { support: 6900, resistance: 7100, week_lo: 7000, week_hi: 7090 }, plan: "Prodaju tražiti na korekciji prema otporu.", risk: [], events: [], price_source: "FRED SP500" }, focus: [{ symbol: "GBPAUD", name: "Funta / Australski dolar", asset_class: "fx", bias: "BUY", bias_hr: "BUY · kupi", rec: "KUPI", score: 1.2, confidence: "srednja", components: "makro +0,8 · vijesti +1,1", headline: "Fundamenti i vijesti idu u korist rasta GBPAUD.", why: ["BoE jastrebovski, RBA golubinji"], price: 1.9797, as_of: "2026-12-11", week_chg: 0.012, levels: { support: 1.978, resistance: 1.993, week_lo: 1.95, week_hi: 1.98 }, plan: "Kupnju tražiti na povlačenju prema podršci (tjedni min 1.95, mjesečni min 1.978).", risk: ["Ovaj tjedan odluka središnje banke za BoE: manji lot, obavezan SL."], events: [], price_source: "twelvedata", rank_score: 1.5, rank_why: "trend 20 dana +1,20 % (slaže se sa smjerom)" }],
    last_week: ["Najjači: GBPAUD +1,20 %", "Najslabiji: AUDJPY -1,20 %"], calendar: [{ time: "2026-12-17T12:00:00Z", day: "Čet", date: "2026-12-17", hhmm: "13:00", ccy: "GBP", title: "Official Bank Rate", central_bank: true, is_demo: false }],
    warning: "Tjedan središnjih banaka (BoE): bez ulaza ±15 min oko objava, ulaz tek nakon potvrde strukture.", n_elements: 20, n_with_prices: 14, note: "Informativno, nije financijski savjet." },
  "/api/admin/users": { users: [{ id: 1, name: "Marko", is_admin: true, active: true, created_at: "2026-10-01T00:00:00Z", strategies: 1, trades: 0 }] },
  "/api/admin/audit": { items: [{ id: 1, at: "2026-12-02T09:00:00Z", user: null, action: "prijava_blokirana", detail: { neuspjeha: 20 }, ip: "203.0.113.9" }, { id: 2, at: "2026-12-02T08:00:00Z", user: "Marko", action: "korisnik_dodan", detail: { ime: "Ana" }, ip: "10.0.0.2" }] },
};

/** Partial analysis for the agent desk test only (the Chart screen needs the full shape). */
export const AGENT_ANALYSIS = { symbol: "EURUSD", narrative_tf: "H4", entry_tf: "M15", is_demo: false, summary: { tone: "bad", text: "Trend (W/D): DOLJE." }, fvg_h4: { dir: -1, bottom: 1.0928, top: 1.094, time: 0 },
    bias: { D: { dir: -1, target: 1.08 } }, reasons: [{ tone: "info", text: "H1 trenutačno ide suprotno." }], risk: { setup: null } };

export async function mockApi(page: Page, extra: Record<string, Handler | unknown> = {}): Promise<string[]> {
  const posts: string[] = [];
  let hubCurrent: string | null = null;
  await page.addInitScript(() => { if (!localStorage.getItem("smarttrade_token")) localStorage.setItem("smarttrade_token", "e2e-token"); });
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (method !== "GET") posts.push(`${method} ${url.pathname} ${route.request().postData() ?? ""}`);
    const key = url.pathname;
    if (key in extra) {
      const h = extra[key];
      const body = typeof h === "function" ? await (h as Handler)(route, url) : h;
      if (body !== undefined) return route.fulfill({ json: body });
      return;
    }
    if (key.startsWith("/api/strategies/chart/DXY")) return route.fulfill({ json: { status: "no_data", source: "nema podataka: DXY se računa iz 6 parova (ICE formula). Nedostaju HistData M1 datoteke: USDCAD, USDCHF, USDJPY, USDSEK (2022–2025)", candles: [], symbol: "DXY", tf: "M15", is_demo: false } });
    if (key.startsWith("/api/strategies/chart/")) return route.fulfill({ json: { status: "ok", source: "histdata (test)", candles, symbol: "EURUSD", tf: "M15", is_demo: false } });
    if (key.startsWith("/api/strategy-hub/") && method === "PUT") {
      const k = decodeURIComponent(key.split("/").pop() ?? "");
      const it = HUB.items.find((x) => x.key === k);
      const body = JSON.parse(route.request().postData() ?? "{}");
      if (body.current !== undefined) hubCurrent = body.current ? k : null;
      return route.fulfill({ json: { ...it, ...body } });
    }
    if (key === "/api/strategy-hub" && method === "GET") return route.fulfill({ json: { ...HUB, current: hubCurrent } });
    if (key.startsWith("/api/strategy-hub/") && key.endsWith("/changes")) return route.fulfill({ json: method === "POST" ? { id: 1, text: "x", files: [], status: "zaprimljeno", created_at: null } : { items: [] } });
    if (key === "/api/signals/bias") return route.fulfill({ json: { rows: [
      { tf: "W", dir: 1, target: 1.09, notes: [{ dir: 1, kind: "pd", text: "W discount (30 % raspona zadnjih 20 svijeća)", with: true }] },
      { tf: "D", dir: 1, target: 1.085, notes: [{ dir: 1, kind: "sweep", text: "uzela D low prethodne svijeće (1.0301) i zatvorila iznad", with: true }] },
      { tf: "H4", dir: 1, target: 1.084, notes: [{ dir: 1, kind: "fvg", text: "cijena je ušla u H4 bikovski FVG 1.0305–1.0318", with: true }] },
      { tf: "H1", dir: -1, target: 1.03, notes: [], missing: true },
    ], headline: "uzela D low prethodne svijeće (1.0301) i zatvorila iznad", note: "Opis stanja u trenutku signala.", is_demo: false } });
    if (key === "/api/signals/smt") return route.fulfill({ json: { status: "potvrđen", text: "bikovski SMT: tržište je probilo dno, a drugi nije", peer: "GBPUSD", tf: "15m" } });
    if (key.startsWith("/api/candles/")) return route.fulfill({ json: { symbol: key.split("/").pop(), timeframe: url.searchParams.get("tf"), status: "ok", is_demo: false, source: "test", candles } });
    if (method === "POST" && key === "/api/backtest/manual") return route.fulfill({ json: { id: 99 } });
    if (key in ROUTES) return route.fulfill({ json: ROUTES[key] });
    return route.fulfill({ status: 404, json: { detail: "nema podataka (mock)" } });
  });
  return posts;
}
