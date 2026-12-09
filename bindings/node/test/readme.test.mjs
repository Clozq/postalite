// F11 T4: the README's JavaScript quickstarts and the API reference's examples run as written
// against this package (self-reference resolves "postalite" to it), with the shown results.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const pkg = join(dirname(fileURLToPath(import.meta.url)), "..");
const script = join(pkg, "..", "..", "scripts", "check_quickstarts.mjs");

test("every JavaScript quickstart runs and shows the right results", () => {
  const r = spawnSync(process.execPath, [script], { cwd: pkg, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const checked = Number(/(\d+) shown results/.exec(r.stdout)?.[1]);
  assert.ok(checked >= 4, r.stdout);
});
