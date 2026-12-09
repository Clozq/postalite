// The demo page (F10): its first load fits the size budget (T4), and after one visit it works
// with the network off (T5). Needs site/ (scripts/build-demo.mjs) and Playwright's Chromium.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { fileURLToPath } from "node:url";
import { dirname, join, extname, relative } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const site = join(here, "..", "..", "..", "site");
const BUDGET = 10 * 1024 * 1024;

function files(dir) {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : [p];
  });
}

test("the first load fits in 10 MB, raw and compressed", () => {
  assert.ok(existsSync(site), "run scripts/build-demo.mjs first");
  const served = files(site).filter((p) => !p.endsWith(".d.ts"));
  const raw = served.reduce((n, p) => n + statSync(p).size, 0);
  const compressed = served.reduce(
    (n, p) => n + (p.endsWith(".gz") ? statSync(p).size : gzipSync(readFileSync(p)).length),
    0,
  );
  console.log(`first load: ${(raw / 2 ** 20).toFixed(2)} MB raw, ${(compressed / 2 ** 20).toFixed(2)} MB compressed`);
  assert.ok(raw <= BUDGET, `${raw} bytes raw`);
  assert.ok(compressed <= BUDGET);
});

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css",
  ".wasm": "application/wasm", ".gz": "application/octet-stream", ".ts": "text/plain" };

test("the demo parses, and keeps working offline after one visit", async (t) => {
  let chromium;
  try {
    ({ chromium } = await import("playwright"));
  } catch {
    t.skip("playwright is not installed");
    return;
  }
  const server = createServer((req, res) => {
    const path = join(site, decodeURIComponent(new URL(req.url, "http://x").pathname));
    const file = path.endsWith("/") ? join(path, "index.html") : path;
    if (!relative(site, file).startsWith("..") && existsSync(file) && statSync(file).isFile()) {
      res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
      res.end(readFileSync(file));
    } else {
      res.writeHead(404).end();
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const url = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto(url);
    await page.waitForFunction(() => document.getElementById("status").textContent.startsWith("Ready"));
    const parts = () => page.$$eval("#parts tbody tr", (trs) => trs.map((tr) => tr.innerText.split("\t")));
    assert.deepEqual((await parts()).find(([label]) => label === "postcode"), ["postcode", "cb2 1tn"]);
    assert.match(await page.textContent("#verdict"), /^same/);
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready; // installed: every file is in the cache
    });

    await context.setOffline(true);
    server.close();
    await page.reload();
    await page.waitForFunction(() => document.getElementById("status").textContent.startsWith("Ready"));
    await page.fill("#address", "Hauptstraße 5, 10115 Berlin");
    await page.waitForFunction(() => document.querySelector("#parts tbody").innerText.includes("10115"));
    assert.deepEqual((await parts()).find(([label]) => label === "city"), ["city", "berlin"]);
  } finally {
    await browser.close();
    server.close();
  }
});
