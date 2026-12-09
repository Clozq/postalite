// Builds the WebAssembly package into wasm/pkg and compresses the model beside it:
//   node scripts/build-wasm.mjs
// Needs the wasm32-unknown-unknown Rust target and wasm-bindgen-cli at the version in Cargo.lock.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { gzipSync, constants } from "node:zlib";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const pkg = join(here, "..");
const root = join(pkg, "..", "..");
const run = (cmd, args) => execFileSync(cmd, args, { cwd: root, stdio: "inherit" });

run("cargo", [
  "build", "-p", "postalite-wasm", "--target", "wasm32-unknown-unknown", "--profile", "release-wasm",
]);
mkdirSync(join(pkg, "wasm", "pkg"), { recursive: true });
run("wasm-bindgen", [
  "--target", "web", "--no-typescript", "--out-dir", join(pkg, "wasm", "pkg"),
  join(root, "target", "wasm32-unknown-unknown", "release-wasm", "postalite_wasm.wasm"),
]);
const model = readFileSync(join(root, "crates", "postalite-core", "data", "model", "parser.bin"));
const gz = gzipSync(model, { level: constants.Z_BEST_COMPRESSION });
writeFileSync(join(pkg, "wasm", "parser.bin.gz"), gz);
console.log(`model ${model.length} bytes, compressed ${gz.length} bytes`);
