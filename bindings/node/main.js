// postalite for Node: the native binding (index.js picks this platform's prebuilt binary) with
// the parser model loaded from the compressed copy shipped beside it, once, on require.
"use strict";

const { readFileSync } = require("node:fs");
const { gunzipSync } = require("node:zlib");
const { join } = require("node:path");
const native = require("./index.js");

if (!native.modelReady()) native.loadModel(gunzipSync(readFileSync(join(__dirname, "wasm", "parser.bin.gz"))));

// The binding treats a missing option as unset but rejects null; JS callers write both.
function clean(options) {
  if (options == null) return undefined;
  const out = {};
  for (const [k, v] of Object.entries(options)) if (v != null) out[k] = v;
  return out;
}

function parseAddress(address, options) {
  return native.parseAddress(String(address), clean(options));
}
function expandAddress(address, options) {
  return native.expandAddress(String(address), clean(options));
}
function matchAddresses(a, b, options) {
  return native.matchAddresses(String(a), String(b), clean(options));
}
function dedupe(addresses, options) {
  return native.dedupe(Array.from(addresses, String), clean(options));
}
const version = native.version;
// The model loads on require, so these exist only to let the same code run on the
// WebAssembly build, where `await init()` is needed.
function init() {
  return Promise.resolve();
}
function isReady() {
  return true;
}

// Plain names, so that Node's ESM loader sees them as named exports.
module.exports = { init, isReady, parseAddress, expandAddress, matchAddresses, dedupe, version };
