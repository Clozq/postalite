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

/** Resolves at once: the native build loads its model on require. Here so that code written for
 * the WebAssembly build (`await init()`) runs unchanged. */
export function init(options?: unknown): Promise<void>;
/** Always true for the native build. */
export function isReady(): boolean;
/** Labelled components in input order: `[[value, label], ...]`. */
export function parseAddress(address: string, options?: ParseOptions | null): [string, string][];
/** Normalized forms, the most likely first. */
export function expandAddress(address: string, options?: ExpandOptions | null): string[];
/** Are two addresses the same place? */
export function matchAddresses(a: string, b: string, options?: MatchOptions | null): MatchResult;
/** Clusters of indices into `addresses`, each a group of the same place. */
export function dedupe(addresses: Iterable<string>, options?: MatchOptions | null): number[][];
export function version(): string;
