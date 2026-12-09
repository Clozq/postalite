// Every function of both packages used with its declared types; `tsc` checks this file (T6).
import * as native from "../main.js";
import * as wasm from "../wasm/index.js";

export async function useEverything(): Promise<void> {
  const parts: [string, string][] = native.parseAddress("1 Main St", { country: "us" });
  const forms: string[] = native.expandAddress("1 Main St", { languages: ["en"] });
  const r = native.matchAddresses("1 Main St", "1 Main Street", { sameThreshold: 0.8 });
  const verdict: string = r.verdict;
  const score: number = r.score;
  const outcome: string = r.reasons[0].outcome;
  const clusters: number[][] = native.dedupe(["1 Main St"], { country: "us" });
  const v: string = native.version();
  await native.init();
  const nready: boolean = native.isReady();

  await wasm.init({ model: new Uint8Array(), wasm: new URL("x.wasm", "file:///") });
  await wasm.init("parser.bin.gz");
  const ready: boolean = wasm.isReady();
  const wparts: [string, string][] = wasm.parseAddress("1 Main St", { country: "us" });
  const wforms: string[] = wasm.expandAddress("1 Main St");
  const w = wasm.matchAddresses("a", "b");
  const wverdict: "same" | "different" | "unsure" = w.verdict;
  const wclusters: number[][] = wasm.dedupe(new Set(["a", "b"]));
  console.log(nready, parts, forms, verdict, score, outcome, clusters, v, ready, wparts, wforms, wverdict, wclusters);
}
