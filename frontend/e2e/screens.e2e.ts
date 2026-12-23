import { expect, test, type Route } from "@playwright/test";
import { AGENT_ANALYSIS, CHALLENGE, FEED, mockApi, PRESJEK } from "./mock";

test("Moje strategije: faza 4 zaključana, kontrole, pojas i izvoz", async ({ page }) => {
  await mockApi(page);
  await page.goto("/moje-strategije?id=7");
  await expect(page.getByRole("heading", { name: "Moje strategije" })).toBeVisible();
  await expect(page.getByText("Faza 4 · izvršavanje naloga: ZAKLJUČANO.")).toBeVisible();
  await expect(page.getByTestId("controls")).toContainText("Nije bolje od slučaja");
  await expect(page.getByTestId("forward-band")).toContainText("pojas");
  await expect(page.getByTestId("exec-quality")).toContainText("42 s");
  await expect(page.getByText("NEPOTVRĐENO")).toHaveCount(0);
  await expect(page.getByText("nije financijski savjet").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Poglavlje „Rezultati“ (.md)" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Zdravlje sustava: statusi poslova i ručni backup", async ({ page }) => {
  const posts = await mockApi(page, { "/api/system/backup": { file: "smarttrade_test.json.gz", bytes: 2048, rows: {} } });
  await page.goto("/sustav");
  const jobs = page.getByTestId("jobs");
  await expect(jobs).toContainText("radi");
  await expect(jobs).toContainText("kasni");
  await expect(jobs).toContainText("PermissionError");
  const mt5 = page.getByTestId("mt5");
  await expect(mt5).toContainText("EURUSDm");
  await expect(mt5).toContainText("0.67×");
  await expect(mt5).toContainText("nema podataka");
  await page.getByRole("button", { name: "Napravi backup sada" }).click();
  await expect(page.getByText("Spremljeno: smarttrade_test.json.gz")).toBeVisible();
  expect(posts.some((p) => p.startsWith("POST /api/system/backup"))).toBe(true);
});

test("Postavke: token novog korisnika prikazuje se jednom, dnevnik radnji", async ({ page }) => {
  await mockApi(page, { "/api/admin/users": (route) => (route.request().method() === "POST"
    ? { user: { id: 2, name: "Ana", is_admin: false, active: true, created_at: "2026-12-03T00:00:00Z" }, token: "st_jednokratni_test_token" }
    : { users: [{ id: 1, name: "Marko", is_admin: true, active: true, created_at: "2026-10-01T00:00:00Z" }] }) });
  await page.goto("/postavke");
  await expect(page.getByTestId("audit")).toContainText("prijava blokirana");
  await page.getByPlaceholder("Ime nove osobe").fill("Ana");
  await page.getByRole("button", { name: "Dodaj korisnika" }).click();
  await expect(page.getByText("st_jednokratni_test_token")).toBeVisible();
  await expect(page.getByText("prikazuje se samo sada")).toBeVisible();
  await page.reload();
  await expect(page.getByText("st_jednokratni_test_token")).toHaveCount(0);
});

test("Replay: ulaz, stop, cilj, trade se sprema", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "klikovi na chart se testiraju na desktopu");
  const posts = await mockApi(page);
  await page.goto("/backtesting");
  await expect(page.getByText("Izvor: histdata (test)")).toBeVisible();
  await page.getByRole("button", { name: "KUPI (long)" }).click();
  const box = (await page.locator(".tv-lightweight-charts").first().boundingBox())!;
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.8); // stop: low on the chart
  await page.waitForTimeout(600);
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.08); // target: high on the chart
  await expect(page.getByText("Trade je otvoren")).toBeVisible();
  await page.getByRole("button", { name: /Zatvori ručno/ }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("POST /api/backtest/manual"))).toBeTruthy();
});

test("Slijepi izazov: datum skriven, oznaka izazova, ljestvica", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "klikovi na chart se testiraju na desktopu");
  const posts = await mockApi(page);
  await page.goto(`/backtesting?izazov=${CHALLENGE.id}`);
  await expect(page.getByTestId("challenge-mode")).toContainText("datum skriven");
  await expect(page.getByLabel("Početni dan")).toHaveCount(0);
  await expect(page.getByTestId("leaderboard")).toContainText("Ana");
  await page.getByRole("button", { name: "KUPI (long)" }).click();
  const box = (await page.locator(".tv-lightweight-charts").first().boundingBox())!;
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.8);
  await page.waitForTimeout(600);
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.08);
  await page.getByRole("button", { name: /Zatvori ručno/ }).click();
  await expect.poll(() => posts.find((p) => p.includes(`izazov:${CHALLENGE.id}`))).toBeTruthy();
});

test("Signali: tražilica elemenata (SP500 → US500)", async ({ page }) => {
  await mockApi(page);
  await page.goto("/signali?v=tech");
  await page.getByLabel("Traži element").fill("sp500");
  await page.getByRole("option", { name: /US500/ }).click();
  await expect(page).toHaveURL(/s=US500/);
  await expect(page.getByTestId("signal-summary")).toBeVisible();
});

test("Stari URL-ovi vode na nove ekrane", async ({ page }) => {
  await mockApi(page);
  await page.goto("/puls");
  await expect(page).toHaveURL(/\/fundamentalna/);
  await page.goto("/signali?v=puls&s=EURUSD");
  await expect(page).toHaveURL(/\/fundamentalna\?s=EURUSD/);
  await page.goto("/krivulje");
  await expect(page).toHaveURL(/\/laboratorij/);
  await page.goto("/makro");
  await expect(page).toHaveURL(/\/obavijesti\?tab=makro/);
});

test("Moj laboratorij: stanice iz baze i sljedeći korak", async ({ page }) => {
  await mockApi(page);
  await page.goto("/laboratorij");
  await expect(page.getByRole("heading", { name: "Moj laboratorij" })).toBeVisible();
  await expect(page.getByTestId("next-step")).toContainText("Odradi još 10 tradeova");
  await expect(page.getByTestId("stations")).toContainText("Donchian BTC");
  await expect(page.getByTestId("stations")).toContainText("zaključano");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Točnost: objašnjava zašto je prazno i prikazuje moje strategije", async ({ page }) => {
  await mockApi(page);
  await page.goto("/tocnost");
  await expect(page.getByTestId("why-empty")).toContainText("TWELVEDATA_API_KEY");
  await expect(page.getByTestId("mine")).toContainText("Donchian BTC");
  await expect(page.getByText("12 DEMO preporuka se ne broji")).toBeVisible();
  // round 36: paper tracking of A Donchian H4 — open position and the missing-key reason, no verdict before 100
  await expect(page.getByTestId("th4-state")).toContainText("0/100");
  await expect(page.getByTestId("th4-table")).toContainText("SHORT");
  await expect(page.getByTestId("th4-table")).toContainText("čeka OANDA_API_KEY");
});

test("Pregled: trenutna strategija i povijest signala", async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
  await expect(page.getByTestId("current-strategy")).toContainText("Donchian BTC");
  await expect(page.getByTestId("current-strategy")).toContainText("5/30");
  const h = page.getByTestId("signal-history");
  await expect(h).toContainText("+1.80 R");
  await page.getByRole("button", { name: "Moje strategije", exact: true }).click();
  await expect(h).not.toContainText("EURUSD");
  await page.getByLabel("Trenutna strategija").selectOption("gap");
  await expect(page.getByTestId("current-strategy")).toContainText("Vikend gap FX");
  await expect(page.getByTestId("current-strategy")).toContainText("u Trading Botu");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Pregled: prvi koraci, odluka uz signal, objave i tjedan", async ({ page }) => {
  const posts = await mockApi(page, { "/api/trading/signals/12/decision": { ok: true } });
  await page.goto("/");
  await expect(page.getByTestId("first-steps")).toContainText("Odradi 10 tradeova");
  await expect(page.getByTestId("upcoming")).toContainText(/USD CPI m\/m.*za 4\d min/);
  await expect(page.getByTestId("weekly")).toContainText("1 zatvoreno");
  await expect(page.getByTestId("discipline")).toContainText("Premalo");
  await expect(page.getByTestId("decide-11")).toHaveText("ušao");
  await page.getByTestId("decide-12").click();
  await page.getByRole("dialog", { name: "Moja odluka" }).getByRole("button", { name: "strah" }).click();
  await page.getByRole("dialog", { name: "Moja odluka" }).getByRole("button", { name: "preskočio" }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("PUT /api/trading/signals/12/decision"))).toContain('"tags":["strah"]');
  await page.getByRole("button", { name: "Sakrij" }).click();
  await expect(page.getByTestId("first-steps")).toHaveCount(0);
});

test("Pregled: tjedni Presjek tržišta na dnu, s prijašnjim tjednima", async ({ page }) => {
  await mockApi(page, {
    "/api/news-desk/presjek": (_r: unknown, url: URL) => url.searchParams.get("week") === "2026-W51"
      ? { ...PRESJEK, key: "2026-W51", title: "PRESJEK TRŽIŠTA | 14.–18. prosinca", focus: [], avoid: [] }
      : PRESJEK,
  });
  await page.goto("/");
  const p = page.getByTestId("presjek");
  await expect(p).toContainText("USD jača");
  await expect(p).toContainText("US 10Y");
  await expect(p).toContainText("Nafta WTI");
  await expect(page.getByTestId("presjek-agenda")).toContainText("Core PCE");
  await expect(page.getByTestId("presjek-agenda")).toContainText("praznik");
  const eur = page.getByTestId("presjek-EURUSD");
  await expect(eur).toContainText("SELL bias");
  await expect(eur).toContainText("1,073 – 1,078");
  await expect(eur).toContainText("D zatvaranje iznad 1,078");
  await expect(page.getByTestId("presjek-avoid")).toContainText("USDJPY");
  await expect(p).toContainText("nije financijski savjet");
  await page.getByLabel("Tjedan").selectOption("2026-W51");
  await expect(page.getByText("14.–18. prosinca")).toBeVisible();
  await expect(p).toContainText("bez ideja");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Signali → Prop pravila: granice, isključivanje i spremanje pravila", async ({ page }) => {
  const posts = await mockApi(page);
  await page.goto("/signali?v=prop");
  await expect(page.getByTestId("prop-state")).toHaveText("signali pauzirani");
  await expect(page.getByTestId("prop-reasons")).toContainText("važna vijest");
  await expect(page.getByTestId("prop")).toContainText("1,5 % / 4 %");
  await page.getByRole("button", { name: "Namjesti pravila" }).click();
  await page.getByLabel("Dnevni gubitak (%)").fill("3");
  await page.getByRole("button", { name: "Spremi pravila" }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("PUT /api/trading/prop"))).toContain('"daily_loss_pct":3');
  await page.getByLabel("Prop pravila uključena").click();
  await expect.poll(() => posts.filter((p) => p.startsWith("PUT /api/trading/prop")).pop()).toContain('"enabled":false');
});

test("Fundamentalna analiza: dubinska analiza s 3 stupa, sintezom i vjerojatnostima", async ({ page }) => {
  await mockApi(page);
  await page.goto("/fundamentalna?s=US500&v=dubinska");
  await expect(page.getByTestId("direction-banner")).toContainText("SELL");
  await expect(page.getByTestId("deep-agree")).toContainText("Usklađenost 2/3");
  await expect(page.getByTestId("deep-macro")).toContainText("Non-Farm Payrolls");
  await expect(page.getByTestId("deep-options")).toContainText("nisu javno dostupni");
  await expect(page.getByTestId("deep-orderflow")).toContainText("POC");
  await expect(page.getByTestId("deep-synth")).toContainText("DOLJE");
  await expect(page.getByTestId("deep-updown")).toContainText("83 %");
  await expect(page.getByTestId("deep-reaction")).toContainText("nije značajno");
  await expect(page.getByTestId("deep")).toContainText("opisna analiza");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  // the search dropdown must sit on top of the tab row below it (was see-through and covered)
  await page.getByTestId("symbol-search").locator("input").fill("e");
  const opt = page.getByRole("listbox").getByRole("option").first();
  await expect(opt).toBeVisible();
  const box = (await opt.boundingBox())!;
  const onTop = await page.evaluate(
    ([x, y]) => !!document.elementFromPoint(x, y)?.closest("[role=listbox]"),
    [box.x + box.width / 2, box.y + box.height / 2],
  );
  expect(onTop).toBe(true);
  // and opaque, so the tabs underneath don't show through the text
  const bg = await page.getByRole("listbox").evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(bg).toMatch(/^rgb\(/);
});

test("Fundamentalna analiza: prvo vijesti i fundamenti, BUY/SELL i tjedni presjek s izborom horizonta", async ({ page }) => {
  await mockApi(page);
  await page.goto("/fundamentalna?s=US500");
  await expect(page.getByTestId("direction-banner")).toContainText("SELL · prodaj");
  await expect(page.getByTestId("direction-banner")).toContainText("Prodaju tražiti");
  const news = page.getByTestId("element-news");
  await expect(news).toContainText("Fed hawkish");
  await expect(news).toContainText("skuplji novac → US500 češće ide DOLJE");
  await expect(news).toContainText("najava objave");
  const brief = page.getByTestId("weekly-brief");
  await expect(brief).toContainText("PROŠLI TJEDAN");
  await expect(page.getByTestId("brief-focus").first()).toContainText("BUY · kupi");
  await expect(brief).toContainText("13:00 GBP Official Bank Rate");
  await expect(brief).toContainText("Tjedan središnjih banaka");
  await page.getByRole("tab", { name: "Ulaganje" }).click();
  await expect(page.getByRole("tab", { name: "Ulaganje" })).toHaveAttribute("aria-selected", "true");
  await page.getByTestId("brief-focus").first().getByRole("button", { name: "GBPAUD" }).click();
  await expect(page).toHaveURL(/s=GBPAUD/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Quarterly Theory bot: ciklusi, očekivanje, signal", async ({ page }) => {
  await mockApi(page);
  await page.goto("/qt");
  await expect(page.getByTestId("qt-markets")).toContainText("PREMA GORE");
  await expect(page.getByTestId("qt-markets")).toContainText("nema podataka");
  await expect(page.getByTestId("qt-signals")).toContainText("EURUSD");
  await page.getByLabel("Traži element").fill("sp500");
  await page.getByRole("option", { name: /US500/ }).click();
  await expect(page).toHaveURL(/\/qt\?s=US500/);
  await expect(page.getByTestId("qt-searched")).toContainText("PREMA DOLJE");
  await expect(page.getByTestId("qt-searched")).toContainText("New York AM");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Vijeće 7 agenata: odluka, veto Sentinela, mjerenje", async ({ page }) => {
  await mockApi(page);
  await page.goto("/vijece");
  await expect(page.getByTestId("council-decision")).toHaveText("PRESKOČI");
  await expect(page.getByTestId("council-items")).toContainText("Sentinel");
  await expect(page.getByTestId("council-items")).toContainText("veto");
  await expect(page.getByTestId("council-measure")).toContainText("premalo");
  await expect(page.getByTestId("decide-7")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Agentski stol: bik, medvjed, risk manager, sudac i papirnato mjerenje", async ({ page }) => {
  await mockApi(page, { "/api/desk/analysis/EURUSD": AGENT_ANALYSIS });
  await page.goto("/agenti?s=EURUSD");
  const now = page.getByTestId("element-now");
  await expect(now).toContainText("▼ PRODAJA");
  await expect(now).toContainText("3/4 TF bearish");
  await expect(now).toContainText("cijena je u H4 medvjeđi FVG");
  await expect(page.getByTestId("now-verdict-H4")).toContainText("BEARISH");
  await expect(page.getByTestId("now-verdict-H1")).toContainText("BULLISH");
  const entry = page.getByTestId("entry-ltf");
  await expect(page.getByTestId("entry-verdict")).toContainText("Entry formiran u smjeru biasa: H1 medvjeđi BOS");
  await expect(page.getByTestId("entry-row-M15")).toContainText("CISD");
  await expect(page.getByTestId("entry-row-M15")).toContainText("iFVG");
  await expect(page.getByTestId("entry-row-M5")).toContainText("CHoCH");
  await expect(page.getByTestId("entry-row-M30")).toContainText("ništa formirano");
  await expect(page.getByTestId("entry-row-M1")).toContainText("nema podataka");
  await expect(entry).not.toContainText("SL ");
  await expect(entry).not.toContainText("ulaz ");
  await expect(page.getByTestId("smt-now")).toContainText("EURUSD ↔ GBPUSD · 1h");
  await expect(page.getByTestId("agents-verdict")).toContainText("KUPI");
  await expect(page.getByTestId("agents-verdict")).toContainText("Live test");
  await expect(page.getByTestId("agent-bull")).toContainText("Order flow (5D profil)");
  await expect(page.getByTestId("agent-bear")).toContainText("Moment 20D");
  await expect(page.getByTestId("agent-risk")).toContainText("Veličina pozicije");
  await expect(page.getByTestId("agent-judge")).toContainText("+5");
  await expect(page.getByTestId("agents-state")).toHaveText("3/100");
  await expect(page.getByTestId("agents-rows")).toContainText("XAUUSD");
  for (const id of ["ai-tools", "hunt-ideas", "news-bot"]) await expect(page.getByTestId(id)).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Chart: bez svijeća piše zašto (poruka je iznad grafa, ne ispod)", async ({ page }) => {
  await mockApi(page, {
    "/api/desk/chart/EURUSD": { symbol: "EURUSD", tf: "M15", status: "no_data", message: "dohvaća se (pričekaj par minuta)", is_demo: false,
      source: "twelvedata", candles: [], levels: {}, fvgs: [], sessions: [], marks: [], lines: [], histdata_available: false },
  });
  await page.goto("/chart?s=EURUSD&tf=M15");
  const msg = page.getByText("nema podataka — dohvaća se (pričekaj par minuta)");
  await expect(msg).toBeVisible();
  // the chart's canvases come later in the page: without a z-index they painted over this message
  expect(await msg.evaluate((el) => Number(getComputedStyle(el).zIndex))).toBeGreaterThanOrEqual(5);
});

test("Chart: greška servera i loše svijeće ne ostavljaju crni ekran", async ({ page }) => {
  let fail = true;
  const base = Array.from({ length: 200 }, (_, i) => ({ time: 1736146800 + i * 900, open: 1.03, high: 1.031, low: 1.029, close: 1.0305 }));
  await mockApi(page, {
    "/api/desk/chart/EURUSD": async (route: Route) => {
      if (fail) { await route.fulfill({ status: 500, json: { detail: "izvor nedostupan" } }); return undefined; }
      const bad = [...base, { time: 1736146800 + 200 * 900, open: null, high: 1.03, low: 1.02, close: 1.025 }, { ...base[3] }];
      return { symbol: "EURUSD", tf: "M15", status: "ok", is_demo: false, source: "test", candles: bad, levels: { PDH: 1.04, PDL: null }, fvgs: [], sessions: [], marks: [], lines: [], histdata_available: false };
    },
  });
  await page.goto("/chart?s=EURUSD&tf=M15");
  await expect(page.getByTestId("chart-error")).toContainText("Podaci nisu stigli", { timeout: 15000 });
  fail = false;
  await page.getByTestId("chart-error").getByRole("button", { name: "Pokušaj ponovno" }).click();
  await expect(page.getByTestId("chart-error")).toHaveCount(0);
  const bright = await page.evaluate(() => {
    let best = 0;
    for (const c of document.querySelectorAll("canvas")) {
      if (c.width * c.height < 50000) continue;
      const d = c.getContext("2d")?.getImageData(0, 0, c.width, c.height).data; if (!d) continue; let n = 0;
      for (let i = 0; i < d.length; i += 64) if (d[i + 3] > 0 && d[i] + d[i + 1] + d[i + 2] > 150) n++;
      best = Math.max(best, n);
    }
    return best;
  });
  expect(bright).toBeGreaterThan(50);
});

test("Signali → Odaberi strategije: pretraga, sortiranje, pravila i push", async ({ page }) => {
  const posts = await mockApi(page);
  await page.goto("/signali?v=izvori");
  const box = page.getByTestId("signal-sources");
  await expect(box.getByRole("option").first()).toContainText("Vikend gap FX"); // najveći winrate prvi
  await page.getByLabel("Sortiraj").selectOption("win_asc");
  await expect(box.getByRole("option").first()).toContainText("SimpleICT strategy");
  await page.getByLabel("Traži strategiju").fill("fvg");
  await expect(box.getByRole("option")).toHaveCount(1);
  await expect(page.getByTestId("strategy-detail")).toContainText("ulaz limitom na rubu FVG-a");
  await page.getByLabel("Traži strategiju").fill("");
  await box.getByRole("option", { name: /SimpleICT/ }).click();
  await box.getByLabel("SimpleICT strategy", { exact: true }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("PUT /api/strategy-hub/TRADING"))).toContain('"push":false');
  await page.getByLabel("SMT provjera: SimpleICT strategy").click();
  await expect.poll(() => posts.filter((p) => p.startsWith("PUT /api/strategy-hub/TRADING")).pop()).toContain('"smt":true');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Signali → Izvješće: dnevno i godišnje", async ({ page }) => {
  await mockApi(page);
  await page.goto("/signali?v=izvjesce");
  await expect(page.getByTestId("signal-report")).toContainText("SimpleICT strategy");
  await expect(page.getByTestId("signal-report")).toContainText("u plusu");
  await page.getByRole("button", { name: "Godišnje" }).click();
  await expect(page.getByTestId("signal-report")).toBeVisible();
});

test("Slijepi test (krug 34): novi dan, datum skriven, statistika", async ({ page }) => {
  const sig = "slijepo:GBPUSD:2024-03-12T06:00:00Z:abc123";
  const posts = await mockApi(page, {
    "/api/backtest/blind": (route) => (route.request().method() === "POST"
      ? { status: "ok", id: sig, title: "Slijepi test", symbol: "GBPUSD", tf: "M15", around: "2024-03-12T06:00:00Z" }
      : { n: 7, min_n: 50, mean_r: 0.12, sum_r: 0.8, win: 0.43, pf: 1.2, p: null, state: "premalo", text: "Još 43 slijepa tradea do presude.", criteria: "≥ 50 slijepih tradeova, Ø neto R > 0, p < 0,05", suspicious: false, equity: [] }),
  });
  await page.goto("/backtesting?tab=slijepo");
  await expect(page.getByTestId("blind-state")).toContainText("7/50");
  await expect(page.getByText("Još 43 slijepa tradea")).toBeVisible();
  await page.getByTestId("blind-new").click();
  await expect.poll(() => posts.find((p) => p.startsWith("POST /api/backtest/blind"))).toBeTruthy();
  await expect(page.getByTestId("challenge-mode")).toContainText("datum skriven");
  await expect(page.getByLabel("Početni dan")).toHaveCount(0);
});

test("Backtesting: promjena timeframea naprijed-natrag ne ostavlja prazan chart", async ({ page }) => {
  await mockApi(page);
  await page.goto("/backtesting");
  await expect(page.getByTestId("replay-now")).not.toHaveText(/^…/);
  for (const t of ["H1", "M15", "H1", "M15", "M5", "M15"]) {
    await page.locator(".seg button", { hasText: new RegExp(`^${t}$`) }).first().click();
    await expect(page.getByTestId("replay-now")).not.toHaveText(/^…/);
  }
});

test("Backtesting: limit nalog čeka do dodira, SMT s parom", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "klikovi na chart se testiraju na desktopu");
  await mockApi(page);
  await page.goto("/backtesting");
  await expect(page.getByText("Izvor: histdata (test)")).toBeVisible();
  await page.getByRole("button", { name: "LIMIT KUPI" }).click();
  await expect(page.getByText(/Klikni na chart cijenu limita/)).toBeVisible();
  const box = (await page.locator(".tv-lightweight-charts").first().boundingBox())!;
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.05); // above price: refused
  await expect(page.getByText(/LIMIT KUPI mora biti ISPOD/)).toBeVisible();
  await page.waitForTimeout(600);
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.7);
  await expect(page.getByText(/Sad klikni STOP/)).toBeVisible();
  await page.waitForTimeout(600);
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.85);
  await expect(page.getByText(/Sad klikni CILJ/)).toBeVisible();
  await page.waitForTimeout(600);
  await page.mouse.click(box.x + box.width * 0.4, box.y + box.height * 0.08);
  await expect(page.getByText(/Limit čeka/)).toBeVisible();
  await expect(page.getByText("Limit (čeka)")).toBeVisible();
  await page.getByRole("button", { name: "Otkaži limit" }).click();
  await expect(page.getByText("Limit otkazan.")).toBeVisible();
  await page.getByTestId("smt-toggle").click();
  await expect(page.getByTestId("smt-legend")).toContainText("GBPUSD");
  await page.getByTestId("smt-peer").selectOption("DXY");
  await expect(page.getByTestId("smt-legend")).toContainText("obrnuta korelacija");
  await expect(page.getByTestId("smt-nodata")).toContainText("USDJPY");
});

test("Carry ekran i preusmjeravanje starih ekrana na Trading Bot", async ({ page }) => {
  await mockApi(page);
  await page.goto("/carry");
  await expect(page.getByTestId("carry-live")).toContainText("CARRY OTVOREN");
  await expect(page.getByTestId("carry-live")).toContainText("12.4 %");
  await page.goto("/donchian");
  await expect(page).toHaveURL(/\/bot/);
  await page.goto("/orderflow");
  await expect(page).toHaveURL(/\/bot/);
  await page.goto("/kvant");
  await expect(page).not.toHaveURL(/kvant/);
});

test("Trading Bot: ulazi u trejd / šalje signale, dodavanje strategije, pravila i chart", async ({ page }) => {
  const posts = await mockApi(page);
  await page.goto("/bot");
  await expect(page.getByRole("option", { name: /Vikend gap FX/ })).toBeVisible();
  await expect(page.getByText("Ulaze u trejd (papirno) · 1")).toBeVisible();
  await expect(page.getByTestId("bot-stats")).toContainText("65,5 %");
  await expect(page.getByTestId("bot-status")).toHaveText(/^Backtest: slab dokaz · live test/);
  await expect(page.getByText("NEPOTVRĐENO")).toHaveCount(0);
  await page.getByRole("radio", { name: "Samo šalje signal" }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("PUT /api/strategy-hub/gap"))).toContain('"mode":"signal"');
  await page.getByRole("tab", { name: "Pravila" }).click();
  await expect(page.getByText("gapom većim od 0,5 ATR")).toBeVisible();
  await page.getByRole("tab", { name: "Trejdovi i chart" }).click();
  await expect(page.getByText("Gap dolje 0,7 ATR")).toBeVisible();
  await expect(page.locator("canvas").first()).toBeVisible();
  await page.getByRole("button", { name: "+ Dodaj strategiju" }).click();
  await page.getByTestId("bot-add").getByRole("button", { name: "Ulazi u trejd" }).first().click();
  await expect.poll(() => posts.find((p) => p.includes('"in_bot":true'))).toContain('"mode":"paper"');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Signali: feed, bias/narativ/entry, SMT i jesam li uzeo trejd", async ({ page }) => {
  const posts = await mockApi(page);
  await page.goto("/signali");
  const feed = page.getByTestId("signal-feed");
  await expect(feed).toContainText("H4 FVG bias gore");
  await expect(page.getByTestId("bias-narrative-entry")).toContainText("3 · Entry");
  await expect(page.getByTestId("bias-narrative-entry")).toContainText("cijena je ušla u H4 bikovski FVG");
  await expect(page.getByTestId("bias-headline")).toContainText("uzela D low");
  await expect(page.getByTestId("smt-check")).toContainText("potvrđen");
  await page.getByRole("button", { name: "Da, uzeo sam" }).click();
  await page.getByRole("button", { name: "Zapiši u dnevnik" }).click();
  await expect.poll(() => posts.find((p) => p.startsWith("POST /api/signals/take"))).toContain('"taken":true');
  await expect(feed.getByRole("option", { name: /ICT FVG/ })).toHaveCount(0);
  await page.getByRole("button", { name: /^Sve/ }).click();
  await feed.getByRole("option", { name: /ICT FVG/ }).click();
  await expect(feed).toContainText("Medvjeđi FVG");
  await expect(feed).toContainText("push isključen");
  await page.getByRole("button", { name: "Ne, nisam" }).click();
  await expect.poll(() => posts.filter((p) => p.startsWith("POST /api/signals/take")).pop()).toContain('"taken":false');
});

test("Signali: stariji trejdovi jedne strategije (dugo razdoblje, sve strategije u izborniku)", async ({ page }) => {
  const asked: string[] = [];
  const old = { ...FEED.items[1], id: "sig:9", time: FEED.items[1].time - 40 * 86400, reason: "Trejd od prije 40 dana." };
  await mockApi(page, {
    "/api/signals/feed": (_r: unknown, url: URL) => {
      asked.push(url.search);
      const one = url.searchParams.get("strategy");
      const items = one ? [...FEED.items.filter((x) => x.strategy === one), old] : FEED.items;
      return { ...FEED, items, total: items.length, strategies: [{ key: "TRADING", name: "SimpleICT", group: "SimpleICT" }, { key: "ICT_FVG", name: "ICT FVG", group: "ICT" }, { key: "gap", name: "Gap bot", group: "Botovi" }], first_signal: "2026-01-05T08:00:00+00:00" };
    },
  });
  await page.goto("/signali");
  await expect(page.getByLabel("Strategija").locator("option", { hasText: "Gap bot" })).toHaveCount(1);
  await page.getByLabel("Strategija").selectOption("TRADING");
  await expect.poll(() => asked.at(-1)).toContain("strategy=TRADING");
  expect(asked.at(-1)).toContain("days=0");
  await expect(page.getByLabel("Razdoblje")).toHaveValue("0");
  await expect(page.getByTestId("feed-history")).toContainText("bilježe se od");
  await page.getByTestId("signal-feed").getByRole("option").nth(1).click();
  await expect(page.getByTestId("signal-feed")).toContainText("Trejd od prije 40 dana.");
  await page.getByLabel("Razdoblje").selectOption("90");
  await expect.poll(() => asked.at(-1)).toContain("days=90");
});

test("Signali: bias redak s medvjeđim FVG-om a strelicom gore piše „miješano” i objašnjenje", async ({ page }) => {
  await mockApi(page, {
    "/api/signals/bias": { rows: [
      { tf: "W", dir: 1, target: 1.29, notes: [] },
      { tf: "D", dir: 1, target: 1.285, notes: [] },
      { tf: "H4", dir: 1, target: 1.283, notes: [] },
      { tf: "H1", dir: 1, target: 1.281, notes: [
        { dir: -1, kind: "fvg", text: "cijena je u H1 medvjeđi FVG 1.2794–1.2802", with: false },
        { dir: -1, kind: "pd", text: "H1 premium (78 % raspona zadnjih 20 svijeća)", with: false },
      ] },
    ], headline: null, note: "Opis stanja u trenutku signala.", is_demo: false },
  });
  await page.goto("/signali");
  const h1 = page.getByTestId("bias-row-H1");
  await expect(page.getByTestId("bias-verdict-H1")).toContainText("BEARISH ▼ dolje (miješano)");
  await expect(h1).toContainText("cijena ide");
  await expect(h1).toContainText("▼ cijena je u H1 medvjeđi FVG");
  await expect(h1).toContainText("zona otpora");
  await expect(page.getByTestId("bias-verdict-W")).toContainText("BULLISH");
  await expect(page.getByTestId("bias-overall")).toContainText("Očekuje se ▲ GORE · 3/4 timeframea bullish");
  await expect(page.getByTestId("bias-legend")).toHaveCount(0);  // explanation lives in Pomoć
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Pomoć: upute za ekrane i rječnik su u Pomoći, ne na ekranima", async ({ page, isMobile }) => {
  await mockApi(page);
  await page.goto("/signali");
  await expect(page.getByTestId("bias-narrative-entry")).toBeVisible();
  await expect(page.getByText("Kako čitati ovaj ekran")).toHaveCount(0);
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  if (isMobile) await page.goto("/pomoc");
  else await page.getByRole("navigation", { name: "Glavna navigacija" }).getByRole("link", { name: "Pomoć" }).click();
  await expect(page).toHaveURL(/\/pomoc/);
  await expect(page.getByTestId("help-signali")).toContainText("jesi li uzeo trejd");
  await expect(page.getByTestId("help-status")).toContainText("Potvrđeno");
  await page.getByLabel("Traži pojam").fill("fvg");
  await expect(page.getByText("FVG (fair value gap)")).toBeVisible();
  await expect(page.getByText("Sharpe omjer")).toHaveCount(0);
  await page.goto("/rjecnik");
  await expect(page).toHaveURL(/\/pomoc/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Krivi token: stari token u pregledniku se sam zamijeni, a traka se pokaže samo kad ni to ne pomogne", async ({ page }) => {
  await mockApi(page);
  await page.addInitScript(() => localStorage.setItem("smarttrade_token", "stari"));
  await page.route("**/api/**", (r) =>
    r.request().headers()["authorization"] === "Bearer stari"
      ? r.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Neispravan token." }) })
      : r.fallback());
  await page.goto("/");
  await expect(page.getByTestId("current-strategy")).toContainText("Donchian BTC");
  await expect(page.getByTestId("auth-banner")).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("smarttrade_token"))).not.toBe("stari");

  await page.route("**/api/**", (r) => r.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Neispravan token." }) }));
  await page.reload();
  await expect(page.getByTestId("auth-banner")).toContainText("API_TOKEN");
});

test("Računi: gost vidi DEMO bez poziva serveru, novi račun traži potvrdu, prijava vodi na Pregled, odjava vraća u DEMO", async ({ page }) => {
  const posts: string[] = [];
  const gets: string[] = [];
  await mockApi(page, { "/api/me": { id: 2, name: "Ana", email: "ana@example.com", plan: "free", is_admin: false } });
  await page.addInitScript(() => {
    if (sessionStorage.getItem("st_first")) return; // only the first load starts logged out
    sessionStorage.setItem("st_first", "1");
    localStorage.removeItem("smarttrade_token");
    localStorage.setItem("smarttrade_logged_out", "1");
  });
  await page.route("**/api/**", async (r) => {
    const u = new URL(r.request().url());
    if (r.request().method() !== "GET") posts.push(`${r.request().method()} ${u.pathname} ${r.request().postData() ?? ""}`);
    if (u.pathname === "/api/auth/config") return r.fulfill({ json: { signup: true, min_password: 8 } });
    if (u.pathname === "/api/auth/register") return r.fulfill({ json: { token: "ss_novi", user: { id: 2, name: "Ana", email: "ana@example.com", plan: "free", is_admin: false } } });
    if (u.pathname === "/api/auth/login") return r.fulfill({ status: 401, json: { detail: "Pogrešan e-mail ili lozinka." } });
    if (r.request().method() === "GET" && !u.pathname.startsWith("/api/auth/")) gets.push(u.pathname);
    return r.fallback();
  });
  await page.route("**/demo/snapshot.json", (r) => r.fulfill({ json: {
    "/api/me": { id: 0, name: "Gost", email: null, plan: "free", is_admin: false },
    "/api/signals/feed": { disclaimer: "Informativno, nije financijski savjet.", enabled: {}, items: [] },
  } }));
  await page.goto("/signali");
  await expect(page).toHaveURL(/\/signali$/);
  const demo = page.getByTestId("demo-banner");
  await expect(demo).toContainText("demo podatke");
  await expect(page.locator(".live-pill")).toContainText("DEMO");
  // in-app navigation (a reload would let the e2e token from mockApi back in)
  await page.evaluate(() => { history.pushState({}, "", "/racun"); dispatchEvent(new PopStateEvent("popstate")); });
  await expect(page.getByTestId("profile")).toContainText("Nisi prijavljen");
  expect(gets).toEqual([]); // the guest never reaches the API
  await page.getByTestId("demo-banner").getByRole("link", { name: "Prijava" }).click();
  await expect(page).toHaveURL(/\/prijava$/);
  const box = page.getByTestId("login");
  await expect(box).toContainText("SmartTrade");
  await expect(box.getByTestId("logo-mark")).toBeVisible();

  // wrong password: the server's message is shown
  await box.getByLabel("E-mail").fill("ana@example.com");
  await box.getByLabel("Lozinka").fill("kriva-lozinka");
  await box.getByRole("button", { name: "Prijavi se" }).click();
  await expect(box.getByRole("alert")).toHaveText("Pogrešan e-mail ili lozinka.");

  await box.getByRole("tab", { name: "Novi račun" }).click();
  await box.getByLabel("Ime").fill("Ana");
  await box.getByLabel("Lozinka").fill("tajna-lozinka-1");
  await box.getByRole("button", { name: "Otvori besplatan račun" }).click();
  await expect(box.getByRole("alert")).toContainText("informativan");
  await box.getByRole("checkbox").check();
  await box.getByRole("button", { name: "Otvori besplatan račun" }).click();
  await expect(page).toHaveURL(/127\.0\.0\.1:4173\/$/);
  expect(await page.evaluate(() => localStorage.getItem("smarttrade_token"))).toBe("ss_novi");
  expect(posts.some((p) => p.startsWith("POST /api/auth/register") && p.includes("ana@example.com"))).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);

  await page.goto("/racun");
  const prof = page.getByTestId("profile");
  await expect(prof).toContainText("ana@example.com");
  await expect(prof).toContainText("Besplatni");
  await prof.getByRole("button", { name: "Odjava" }).click();
  await expect(page).toHaveURL(/127\.0\.0\.1:4173\/$/);
  expect(posts.some((p) => p.startsWith("POST /api/auth/logout"))).toBe(true);
});

test("Račun: profil, obavijesti push / e-mail po vrsti, elementi koje pratiš (npr. NVDA), portfelj i dnevnik", async ({ page }) => {
  const groups = [
    { key: "signals", name: "Signali", desc: "ulazi strategija" },
    { key: "invest", name: "Ulaganja", desc: "kupi / drži / prodaj" },
    { key: "news", name: "Važne vijesti", desc: "vijesti za tvoje elemente" },
    { key: "system", name: "Sustav i izvještaji", desc: "tjedni izvještaj" },
  ];
  let prefs: Record<string, { push: boolean; email: boolean }> = Object.fromEntries(groups.map((g) => [g.key, { push: true, email: g.key !== "invest" }]));
  let favs = ["AAPL"];
  let emailOn = true;
  const out = () => ({ groups, prefs, email_on: emailOn, channels: { push: { ready: true, devices: 1, note: "" }, email: { ready: true, address: "ana@example.com", note: null } } });
  const posts = await mockApi(page, {
    "/api/settings/notify-prefs": (route: Route) => {
      if (route.request().method() === "PUT") {
        const b = JSON.parse(route.request().postData() ?? "{}");
        prefs = b.prefs ?? prefs;
        emailOn = b.email_on ?? emailOn;
      }
      return out();
    },
    "/api/favorites": () => ({ symbols: favs }),
    "/api/favorites/AAPL": () => { favs = favs.filter((s) => s !== "AAPL"); return { ok: true }; },
    "/api/push/test": { status: "sent" },
    "/api/me": { id: 2, name: "Ana", email: "ana@example.com", plan: "free", is_admin: false, account_size: 1000, account_currency: "EUR" },
    "/api/desk/trades": { items: [{ id: 1, symbol: "XAUUSD", direction: "long", opened_at: "2026-12-15T09:00:00Z", entry: 2650.5, stop: 2640, target: 2670, size: null, risk_pct: 1,
      closed_at: "2026-12-15T12:00:00Z", exit_price: 2671, r: 1.95, pnl_pct: 1.95, note: null, status: "zatvoren" }],
      stats: { n: 1, closed: 1, open: 0, win: 1, sum_r: 1.95, avg_r: 1.95, pnl_pct: 1.95 }, guard: {} },
  });
  await page.goto("/racun");
  await expect(page.getByTestId("profile")).toContainText("ana@example.com");
  await page.getByRole("tab", { name: "Obavijesti" }).click();
  await expect(page).toHaveURL(/\/racun\?t=obavijesti$/);
  const box = page.locator(".notify-channels");
  await expect(box.getByTestId("notify-channels")).toHaveText("Kamo stižu obavijesti");
  await expect(box).toContainText("stiže na ana@example.com");
  const mail = box.getByRole("checkbox", { name: "Ulaganja: E-mail" });
  await expect(mail).not.toBeChecked();
  await mail.click();
  await expect(mail).toBeChecked();
  expect(prefs.invest.email).toBe(true);
  expect(posts.some((p) => p.startsWith("PUT /api/settings/notify-prefs"))).toBe(true);

  // main e-mail switch (registration address): off greys out every e-mail box, on brings them back
  const sw = box.getByRole("switch", { name: "Obavijesti na e-mail" });
  await expect(box.getByTestId("email-switch")).toContainText("ana@example.com");
  await expect(sw).toHaveAttribute("aria-checked", "true");
  await sw.click();
  await expect(sw).toHaveText("Isključeno");
  expect(emailOn).toBe(false);
  await expect(box.getByRole("checkbox", { name: "Signali: E-mail" })).toBeDisabled();
  await expect(box.getByRole("checkbox", { name: "Signali: E-mail" })).not.toBeChecked();
  await sw.click();
  await expect(sw).toHaveText("Uključeno");
  await expect(box.getByRole("checkbox", { name: "Signali: E-mail" })).toBeChecked();

  await box.getByRole("button", { name: "Pošalji probnu obavijest" }).click();
  await expect(box.getByRole("status")).toHaveText("Probna obavijest je poslana.");

  await page.getByRole("tab", { name: "Elementi koje pratiš" }).click();
  const fol = page.getByTestId("followed");
  await expect(fol).toContainText("AAPL");
  await fol.getByRole("button", { name: "Makni AAPL" }).click();
  await expect(fol).toContainText("dodaj npr. NVDA");

  await page.getByRole("tab", { name: "Portfelj i dnevnik" }).click();
  await expect(page).toHaveURL(/\/racun\?t=portfelj$/);
  await expect(page.locator("body")).toContainText("XAUUSD");
  await expect(page.locator("body")).toContainText("Tradeova");

  await page.goto("/portfelj"); // the old address leads into Račun
  await expect(page).toHaveURL(/\/racun\?t=portfelj$/);
  await expect(page.getByRole("tab", { name: "Portfelj i dnevnik" })).toHaveAttribute("aria-selected", "true");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Ulaganja: DEMO redovi su skriveni, stvarne cijene ostaju; DEMO se može prikazati", async ({ page }) => {
  const opp = (symbol: string, demo: boolean) => ({ symbol, name: symbol, asset_class: "stock", kind: "trend", price: 100, score: 80, tech: 80, fund: null,
    news_total: 0, why: ["trend iznad SMA200"], risks: [], is_demo: demo, followed: false, allocation: { max_fraction: 0.1, max_amount: 1000, rule: "x" } });
  const cand = (symbol: string, demo: boolean) => ({ symbol, name: symbol, asset_class: "stock", verdict: "HOLD", fundamental: { score: null, why: [] },
    technical: { score: 70, why: [] }, agreement: "neutralno", summary: "", summary_source: "", sources: [], is_demo: demo, scanned_at: "2026-12-20T10:00:00Z" });
  await mockApi(page, {
    "/api/opportunities": { at: "2026-12-20T10:00:00Z", items: [opp("NVDA", false), opp("FAKE1", true)], n_real: 1, n_demo: 1, rules: "", notify: true, note: "" },
    "/api/investments": { items: [cand("AAPL", false), cand("FAKE2", true)], any_demo: true, big_news: null },
  });
  await page.goto("/ulaganja");
  await expect(page.getByText("NVDA").first()).toBeVisible();
  await expect(page.getByText("FAKE1")).toHaveCount(0);
  await expect(page.getByTestId("demo-hidden")).toContainText("1 bez stvarnih cijena");
  await expect(page.getByText("AAPL").first()).toBeVisible();
  await expect(page.getByText("FAKE2")).toHaveCount(0);
  await page.getByTestId("toggle-demo").click();
  await expect(page.getByText("FAKE2").first()).toBeVisible();
});
