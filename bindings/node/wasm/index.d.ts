/** A URL or the bytes of a file. */
export type Source = string | URL | Uint8Array | ArrayBuffer;

export interface InitOptions {
  /** The parser model (`parser.bin.gz`, or uncompressed); default: beside this module. */
  model?: Source;
  /** The WebAssembly module; default: beside this module. */
  wasm?: Source | WebAssembly.Module;
}

export interface ParseOptions {
  /** Accepted for libpostal compatibility; unused. */
  language?: string | null;
  /** ISO country code hint (any case) for the ten launch countries. */
  country?: string | null;
}

export interface ExpandOptions {
  languages?: string[] | null;
}

export interface MatchOptions {
  country?: string | null;
  sameThreshold?: number | null;
  differentThreshold?: number | null;
}

export interface Reason {
  component: string;
  outcome: "agree" | "similar" | "differ" | "one_sided";
  left: string;
  right: string;
}

export interface MatchResult {
  verdict: "same" | "different" | "unsure";
  score: number;
  reasons: Reason[];
}

/** Loads the module and the model once; later calls return the same promise. */
export function init(options?: InitOptions | Source): Promise<void>;
export function isReady(): boolean;
/** `[[value, label], ...]` in input order. Throws if `init()` has not finished. */
export function parseAddress(address: string, options?: ParseOptions | null): [string, string][];
export function expandAddress(address: string, options?: ExpandOptions | null): string[];
export function matchAddresses(a: string, b: string, options?: MatchOptions | null): MatchResult;
export function dedupe(addresses: Iterable<string>, options?: MatchOptions | null): number[][];
export function version(): string;
