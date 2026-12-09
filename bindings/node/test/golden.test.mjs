// The golden cases in tests/golden, run through the native Node package and the WebAssembly
// package: every result must equal what the Rust tests expect (F10, T1 and T2).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const goldenDir = join(here, "..", "..", "..", "tests", "golden");
const cases = readdirSync(goldenDir)
  .filter((f) => f.endsWith(".jsonl"))
  .sort()
  .flatMap((f) =>
    readFileSync(join(goldenDir, f), "utf8")
      .split("\n")
      .filter((l) => l.trim())
      .map((l, i) => ({ at: `${f}:${i + 1}`, ...JSON.parse(l) })),
  );

const native = createRequire(import.meta.url)("../main.js");
const wasm = await import("../wasm/index.js");
await wasm.init({
  model: readFileSync(join(here, "..", "wasm", "parser.bin.gz")),
  wasm: readFileSync(join(here, "..", "wasm", "pkg", "postalite_wasm_bg.wasm")),
});

function failures(pkg) {
  const bad = [];
  for (const c of cases) {
    if (c.fn === "normalize_whitespace") continue; // a Rust placeholder, not exported to JS
    if (c.fn === "parse_address") {
      const got = pkg.parseAddress(c.input, { country: c.country ?? null });
      if (JSON.stringify(got) !== JSON.stringify(c.expected)) bad.push(`${c.at}: ${JSON.stringify(got)}`);
    } else if (c.fn === "expand_address") {
      const got = pkg.expandAddress(c.input);
      const missing = c.expected.contains.filter((v) => !got.includes(v));
      if ((got[0] ?? "") !== c.expected.first || missing.length || got.length > 16) {
        bad.push(`${c.at}: first ${got[0]}, missing ${missing}`);
      }
    } else if (c.fn === "match") {
      const opts = { country: c.country ?? null };
      const got = pkg.matchAddresses(c.a, c.b, opts).verdict;
      const flipped = pkg.matchAddresses(c.b, c.a, opts).verdict;
      if (got !== c.expected || flipped !== got) bad.push(`${c.at}: ${got} (flipped ${flipped})`);
    } else {
      bad.push(`${c.at}: unknown fn ${c.fn}`);
    }
  }
  return bad;
}

test("there are golden cases of every kind", () => {
  assert.ok(cases.length >= 300, `only ${cases.length}`);
  for (const fn of ["parse_address", "expand_address", "match"]) {
    assert.ok(cases.some((c) => c.fn === fn), fn);
  }
});

test("native Node package matches every golden case", () => {
  assert.deepEqual(failures(native), []);
});

test("WebAssembly package matches every golden case", () => {
  assert.deepEqual(failures(wasm), []);
});

test("both packages give identical results, dedupe included", () => {
  const list = [
    "123 Main St, Springfield, IL 62704",
    "123 main street springfield il 62704",
    "125 Main St, Springfield, IL 62704",
    "10 Downing Street, London SW1A 2AA",
  ];
  assert.deepEqual(native.dedupe(list), [[0, 1], [2], [3]]);
  assert.deepEqual(wasm.dedupe(list), native.dedupe(list));
  const a = native.matchAddresses(list[0], list[1], { sameThreshold: 0.9 });
  const b = wasm.matchAddresses(list[0], list[1], { sameThreshold: 0.9 });
  assert.equal(a.verdict, b.verdict);
  assert.ok(Math.abs(a.score - b.score) < 1e-6);
  assert.deepEqual(a.reasons, b.reasons);
  assert.equal(native.version(), wasm.version());
});

test("the same calls work on both: init, null options and missing ones", async () => {
  for (const pkg of [native, wasm]) {
    await pkg.init();
    assert.equal(pkg.isReady(), true);
    const a = pkg.matchAddresses("1 Main St", "1 Main Street", { country: null, sameThreshold: undefined });
    const b = pkg.matchAddresses("1 Main St", "1 Main Street", null);
    assert.deepEqual(a, b);
    assert.deepEqual(pkg.parseAddress("1 Main St", null), pkg.parseAddress("1 Main St"));
    assert.deepEqual(pkg.dedupe(["1 Main St"], { country: null }), [[0]]);
  }
});
