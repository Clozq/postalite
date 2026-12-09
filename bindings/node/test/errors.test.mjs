// The WebAssembly package before and after init() (F10, T3). Its own process, so init has not
// run yet when the first test starts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const wasmBytes = readFileSync(join(here, "..", "wasm", "pkg", "postalite_wasm_bg.wasm"));
const modelBytes = readFileSync(join(here, "..", "wasm", "parser.bin.gz"));
const pkg = await import("../wasm/index.js");

test("calls before init() has even started say so, and isReady() is false", () => {
  assert.equal(pkg.isReady(), false);
  for (const call of [
    () => pkg.parseAddress("123 Main St"),
    () => pkg.expandAddress("123 Main St"),
    () => pkg.matchAddresses("a", "b"),
    () => pkg.dedupe(["a"]),
    () => pkg.version(),
  ]) {
    assert.throws(call, /await init\(\) first/);
  }
});

test("calls before the model loads say so", async () => {
  await assert.rejects(pkg.init({ model: new Uint8Array([1, 2, 3]), wasm: wasmBytes }), /parser model/);
  assert.equal(pkg.isReady(), false);
  assert.throws(() => pkg.parseAddress("123 Main St"), /await init\(\) first/);
  assert.throws(() => pkg.matchAddresses("a", "b"), /await init\(\) first/);
  assert.throws(() => pkg.dedupe(["a"]), /await init\(\) first/);
  assert.ok(pkg.expandAddress("123 Main St").includes("123 main street")); // no model needed
});

test("a failed init can be retried, and then everything works", async () => {
  await pkg.init({ model: modelBytes, wasm: wasmBytes });
  assert.equal(pkg.isReady(), true);
  assert.deepEqual(pkg.parseAddress("123 Main St")[0], ["123", "house_number"]);
  assert.equal(pkg.init(), pkg.init()); // one promise
});

test("the WebAssembly build loads as ESM without syntax detection (Node 18, early 20 and 22)", (t) => {
  if (Number(process.versions.node.split(".")[0]) < 22) return t.skip("flag needs Node 22+");
  const url = new URL("../wasm/index.js", import.meta.url).href;
  const r = spawnSync(
    process.execPath,
    ["--no-experimental-detect-module", "--input-type=module", "-e", `await import(${JSON.stringify(url)})`],
    { encoding: "utf8" },
  );
  assert.equal(r.status, 0, r.stderr);
});
