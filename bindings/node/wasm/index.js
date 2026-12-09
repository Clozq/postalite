// postalite for browsers, Deno, Cloudflare Workers and Node, as WebAssembly.
//
//   import { init, parseAddress } from "postalite/wasm";
//   await init();                        // fetches the model (about 2 MB) once
//   parseAddress("10 Downing St, London SW1A 2AA");
//
// In Node the files beside this module are read from disk. Where WebAssembly cannot be compiled
// from bytes (Cloudflare Workers), pass the imported module: await init({ wasm, model: url }).
import initWasm, * as core from "./pkg/postalite_wasm.js";

let ready = null;
let moduleLoaded = false; // the generated glue crashes on any call before its init

// Node's fetch cannot read file: URLs, so there the default files are read from disk. The module
// name sits in a variable so that browser bundlers leave the import alone.
const NODE_FS = "node:fs/promises";
const isNode = typeof process !== "undefined" && Boolean(process.versions?.node);

async function readLocal(url) {
  const { readFile } = await import(/* webpackIgnore: true */ /* @vite-ignore */ NODE_FS);
  return new Uint8Array(await readFile(url));
}

function isFileUrl(source) {
  return isNode && new URL(String(source), import.meta.url).protocol === "file:";
}

async function bytesOf(source) {
  if (source instanceof Uint8Array) return source;
  if (source instanceof ArrayBuffer) return new Uint8Array(source);
  if (isFileUrl(source)) return readLocal(new URL(String(source), import.meta.url));
  const response = await fetch(source);
  if (!response.ok) throw new Error(`postalite: cannot load ${source}: HTTP ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
}

// The model ships gzipped; a server that sends it with Content-Encoding has already unpacked it.
async function gunzipIfNeeded(bytes) {
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return bytes;
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

/**
 * Loads the WebAssembly module and the parser model, once; later calls return the same promise.
 * `options.model` and `options.wasm` are a URL or bytes; by default both load from beside this
 * file. A URL or bytes passed directly is taken as the model.
 */
export function init(options) {
  if (ready) return ready;
  const opts =
    options instanceof Uint8Array || options instanceof ArrayBuffer ||
    typeof options === "string" || options instanceof URL
      ? { model: options }
      : (options ?? {});
  ready = (async () => {
    const wasm = opts.wasm ?? new URL("./pkg/postalite_wasm_bg.wasm", import.meta.url);
    await initWasm({ module_or_path: wasm instanceof Uint8Array ? wasm : await asSource(wasm) });
    moduleLoaded = true;
    const model = await gunzipIfNeeded(
      await bytesOf(opts.model ?? new URL("./parser.bin.gz", import.meta.url)),
    );
    core.load_model(model);
  })();
  ready.catch(() => {
    ready = null; // a failed load (offline, wrong path) can be retried
  });
  return ready;
}

async function asSource(wasm) {
  if (!(wasm instanceof URL || typeof wasm === "string")) return wasm; // bytes or a Module
  return isFileUrl(wasm) ? bytesOf(wasm) : fetch(wasm);
}

/** True once `init()` has finished. */
export function isReady() {
  return moduleLoaded && core.model_ready();
}

function needModule() {
  if (!moduleLoaded) throw new Error("postalite: the WebAssembly module is not loaded; await init() first");
}

// The core returns JSON text; before init() it throws an Error saying so.
function call(fn) {
  needModule();
  return JSON.parse(fn());
}

/** Labelled components in input order: `[[value, label], ...]`. */
export function parseAddress(address, options) {
  return call(() => core.parse_address(String(address), options?.country ?? undefined));
}

/** Normalized forms, the most likely first. */
export function expandAddress(address, options) {
  needModule();
  return JSON.parse(core.expand_address(String(address), options?.languages ?? undefined));
}

/** `{verdict, score, reasons}`: are two addresses the same place? */
export function matchAddresses(a, b, options) {
  return call(() =>
    core.match_addresses(
      String(a), String(b), options?.country ?? undefined,
      options?.sameThreshold ?? undefined, options?.differentThreshold ?? undefined,
    ),
  );
}

/** Clusters of indices into `addresses`, each a group of the same place. */
export function dedupe(addresses, options) {
  return call(() =>
    core.dedupe(
      Array.from(addresses, String), options?.country ?? undefined,
      options?.sameThreshold ?? undefined, options?.differentThreshold ?? undefined,
    ),
  );
}

/** The library version. */
export function version() {
  needModule();
  return core.version();
}
