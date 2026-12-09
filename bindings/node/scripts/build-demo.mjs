// Assembles the static demo into site/ (repo root): the page from demo/ and the WebAssembly
// package from wasm/. Run after build-wasm.mjs. Serve site/ with any static file server.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const pkg = join(dirname(fileURLToPath(import.meta.url)), "..");
const root = join(pkg, "..", "..");
const site = join(root, "site");
rmSync(site, { recursive: true, force: true });
mkdirSync(join(site, "postalite", "pkg"), { recursive: true });
cpSync(join(root, "demo"), site, { recursive: true });
for (const f of ["index.js", "index.d.ts", "parser.bin.gz"]) {
  cpSync(join(pkg, "wasm", f), join(site, "postalite", f));
}
for (const f of ["postalite_wasm.js", "postalite_wasm_bg.wasm"]) {
  cpSync(join(pkg, "wasm", "pkg", f), join(site, "postalite", "pkg", f));
}
console.log(`demo assembled in ${site}`);
