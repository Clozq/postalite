// Smoke test of an installed postalite package (run from a project that installed it): the
// native binding and the WebAssembly build both parse, expand, match and dedupe.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const require = createRequire(join(process.cwd(), "index.js"));
const native = require("postalite");
const wasm = await import(require.resolve("postalite/wasm"));
// The native entry is CommonJS; ESM callers must still get named exports.
const esm = await import(pathToFileURL(require.resolve("postalite")).href);
assert.equal(esm.parseAddress, native.parseAddress, "named ESM export");
const root = dirname(require.resolve("postalite/package.json"));
await wasm.init({
  model: readFileSync(join(root, "wasm", "parser.bin.gz")),
  wasm: readFileSync(join(root, "wasm", "pkg", "postalite_wasm_bg.wasm")),
});

for (const [name, pkg] of [["native", native], ["wasm", wasm]]) {
  const parts = Object.fromEntries(pkg.parseAddress("123 Main St, Springfield, IL 62704").map(([v, l]) => [l, v]));
  assert.equal(parts.house_number, "123", name);
  assert.equal(parts.postcode, "62704", name);
  assert.ok(pkg.expandAddress("123 Main St").includes("123 main street"), name);
  const a = "123 Main St, Springfield, IL 62704";
  assert.equal(pkg.matchAddresses(a, "123 main street springfield il 62704").verdict, "same", name);
  assert.deepEqual(pkg.dedupe([a, "9 Elm Rd, Leeds LS1 4AP"]), [[0], [1]], name);
}
console.log(`postalite ${native.version()} OK on ${process.platform}-${process.arch}, Node ${process.version}`);
