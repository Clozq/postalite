// Run the JavaScript code blocks of the README and the API reference as written, checking results.
//
// A comment right after a statement (on its line or the lines below) that reads as a JavaScript
// literal is that expression's expected value, and must deep-equal it; any other comment is prose.
// Each block runs as its own ES module in the current directory, so "postalite" resolves to the
// package installed there: run it from a fresh project that installed only the packed tarball.
//
//   node scripts/check_quickstarts.mjs [FILE ...]      # default: README.md docs/api.md
import assert from "node:assert/strict";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const files = process.argv.slice(2).map((f) => resolve(f));
if (!files.length) files.push(join(root, "README.md"), join(root, "docs", "api.md"));

function literal(text) {
  try {
    return { ok: true, value: Function(`"use strict"; return (${text});`)() };
  } catch {
    return { ok: false };
  }
}

// Open brackets minus closed ones, outside double-quoted strings.
function balance(line) {
  let depth = 0;
  for (const c of line.replace(/"(?:[^"\\]|\\.)*"/g, "")) {
    if ("([{".includes(c)) depth += 1;
    else if (")]}".includes(c)) depth -= 1;
  }
  return depth;
}

// Statements with the comment text that follows each.
function statements(code) {
  const out = [];
  let open = null;
  let depth = 0;
  for (const raw of code.split("\n")) {
    const line = raw.trimEnd();
    const trimmed = line.trim();
    if (!open && trimmed.startsWith("//")) {
      if (out.length) out.at(-1).comment.push(trimmed.slice(2).trim());
      continue;
    }
    if (!trimmed) continue;
    const at = line.search(/;\s*\/\/|\)\s{2,}\/\//);
    const codePart = at >= 0 ? line.slice(0, line.indexOf("//", at)) : line;
    const inline = at >= 0 ? line.slice(line.indexOf("//", at) + 2).trim() : null;
    open = open ? `${open}\n${codePart}` : codePart;
    depth += balance(codePart);
    if (depth === 0) {
      out.push({ code: open.trim(), comment: inline ? [inline] : [] });
      open = null;
    }
  }
  return out;
}

const DECLARATION = /^(const|let|var|import|export|function|class)\b/;

function program(code, where) {
  const body = [];
  let checks = 0;
  for (const s of statements(code)) {
    const shown = s.comment.join(" ").trim();
    const want = shown ? literal(shown) : { ok: false };
    if (want.ok && !DECLARATION.test(s.code)) {
      const expr = s.code.replace(/;\s*$/, "");
      body.push(`await __check(async () => (${expr}), ${JSON.stringify(shown)}, ${JSON.stringify(where)});`);
      checks += 1;
    } else {
      body.push(s.code);
    }
  }
  const header = [
    'import { createRequire as __createRequire } from "node:module";',
    'import __assert from "node:assert/strict";',
    "const require = __createRequire(import.meta.url);",
    "async function __check(fn, shown, where) {",
    '  const want = Function(`"use strict"; return (${shown});`)();',
    "  __assert.deepStrictEqual(await fn(), want, `${where}: shown ${shown}`);",
    "}",
  ];
  return { text: [...header, ...body, ""].join("\n"), checks };
}

let total = 0;
for (const file of files) {
  const blocks = [...readFileSync(file, "utf8").matchAll(/^```js\n([\s\S]*?)^```/gm)].map((m) => m[1]);
  for (const [i, code] of blocks.entries()) {
    const where = `${basename(file)} js block ${i + 1}`;
    const { text, checks } = program(code, where);
    const path = join(process.cwd(), `.quickstart-${process.pid}-${i}.mjs`);
    writeFileSync(path, text);
    try {
      await import(pathToFileURL(path).href);
    } catch (err) {
      console.error(`quickstart failed: ${where}: ${err.message}`);
      process.exit(1);
    } finally {
      rmSync(path, { force: true });
    }
    total += checks;
  }
}
assert.ok(total > 0, "no shown results found");
console.log(`quickstarts OK: ${total} shown results checked in ${files.length} files`);
