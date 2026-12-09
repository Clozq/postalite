// The WebAssembly build in a fresh Node process: init() with no arguments reads the module and the
// model from beside index.js (Node's fetch cannot read file: URLs).
import { test } from "node:test";
import assert from "node:assert/strict";

const pkg = await import("../wasm/index.js");

test("in Node, init() with no arguments reads the files beside the module", async () => {
  assert.equal(pkg.isReady(), false);
  await pkg.init();
  assert.equal(pkg.isReady(), true);
  assert.deepEqual(pkg.parseAddress("123 Main St")[0], ["123", "house_number"]);
});
