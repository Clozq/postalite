// Assembles the static demo into site/ (repo root): the page from demo/ and the WebAssembly
// package from wasm/. Run after build-wasm.mjs. Serve site/ with any static file server.
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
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
// A cache name per build, so a returning visitor's service worker replaces the old copy.
const hash = createHash("sha256");
for (const f of ["index.html", "style.css", "app.js", "postalite/index.js", "postalite/parser.bin.gz",
                 "postalite/pkg/postalite_wasm.js", "postalite/pkg/postalite_wasm_bg.wasm"]) {
  hash.update(readFileSync(join(site, f)));
}
const sw = join(site, "sw.js");
const source = readFileSync(sw, "utf8");
if (!source.includes("postalite-demo-dev")) throw new Error("build-demo: sw.js has no cache name to stamp");
writeFileSync(sw, source.replace("postalite-demo-dev", `postalite-demo-${hash.digest("hex").slice(0, 12)}`));
console.log(`demo assembled in ${site}`);
