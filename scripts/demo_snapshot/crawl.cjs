// Visits every screen of the app against the DEMO backend and stores each GET /api answer (DEMO snapshot).
// Usage: node crawl.cjs <base url> <out.json>
const { chromium } = require("playwright");
const fs = require("fs");

const SYMS = ["EURUSD", "XAUUSD", "US500", "BTCUSDT", "GBPUSD", "US100"];
const PAGES = [
  "/", "/trzista", "/chart", "/signali", "/ulaganja", "/obavijesti", "/laboratorij", "/krivulje", "/backtesting",
  "/moje-strategije", "/fundamentalna", "/agenti", "/vijece", "/qt", "/bot", "/donchian", "/carry", "/orderflow",
  "/kvant", "/tocnost", "/makro", "/pouzdanost", "/sustav", "/strategije", "/trading", "/portfelj", "/pomoc",
  "/rjecnik", "/postavke",
  ...SYMS.flatMap((s) => [`/trzista/${s}`, `/fundamentalna?s=${s}`, `/agenti?s=${s}`, `/qt?s=${s}`, `/chart?s=${s}`]),
];
const SKIP = /^\/api\/(admin|auth|knowledge|export|mt5)/;

(async () => {
  const [, , base, out] = process.argv;
  const snap = {};
  const b = await chromium.launch();
  const page = await b.newPage({ viewport: { width: 1360, height: 900 } });
  page.on("response", async (r) => {
    const u = new URL(r.url());
    if (!u.pathname.startsWith("/api/") || r.request().method() !== "GET" || r.status() !== 200 || SKIP.test(u.pathname)) return;
    try {
      snap[u.pathname + u.search] = await r.json();
    } catch { /* not JSON */ }
  });
  for (const p of PAGES) {
    await page.goto(base + p);
    await page.waitForTimeout(2500);
    const n = await page.locator('main [role="tab"], main .seg button').count();
    for (let i = 0; i < Math.min(n, 30); i++) {
      const el = page.locator('main [role="tab"], main .seg button').nth(i);
      try {
        if (await el.isVisible() && await el.isEnabled()) { await el.click({ timeout: 2000 }); await page.waitForTimeout(1200); }
      } catch { /* moved or detached */ }
    }
    process.stderr.write(`${p}: ${Object.keys(snap).length}\n`);
  }
  await page.waitForTimeout(1500);
  await b.close();
  fs.writeFileSync(out, JSON.stringify(snap));
})();
