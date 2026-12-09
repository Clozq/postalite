// The demo: everything runs in the page with postalite's WebAssembly build.
import { init, parseAddress, expandAddress, matchAddresses } from "./postalite/index.js";

const $ = (id) => document.getElementById(id);
const status = $("status");

function rows(tbody, cells) {
  tbody.replaceChildren(
    ...cells.map((values) => {
      const tr = document.createElement("tr");
      for (const v of values) {
        const td = document.createElement("td");
        td.textContent = v;
        tr.append(td);
      }
      return tr;
    }),
  );
}

function update() {
  const address = $("address").value;
  rows($("parts").tBodies[0], parseAddress(address).map(([value, label]) => [label, value]));
  $("expansions").replaceChildren(
    ...expandAddress(address).slice(0, 6).map((form) => {
      const li = document.createElement("li");
      li.textContent = form;
      return li;
    }),
  );
  const r = matchAddresses(address, $("other").value);
  $("verdict").textContent = `${r.verdict} (score ${r.score.toFixed(2)})`;
  $("verdict").className = r.verdict;
  rows($("reasons").tBodies[0], r.reasons.map((x) => [x.component, x.outcome, x.left, x.right]));
}

try {
  await init();
  status.textContent = navigator.onLine
    ? "Ready. Everything runs in this page."
    : "Ready, offline. Everything runs in this page.";
  for (const id of ["address", "other"]) $(id).addEventListener("input", update);
  for (const b of document.querySelectorAll("[data-example]")) {
    b.addEventListener("click", () => {
      $("address").value = b.dataset.example;
      update();
    });
  }
  update();
} catch (e) {
  status.textContent = `Could not load postalite: ${e.message}`;
}

// Keep a copy of the page, the module and the model, so the next visit works offline.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
