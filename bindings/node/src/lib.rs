//! Node binding: converts types and calls postalite-core. No address logic lives here.

use napi::bindgen_prelude::Buffer;
use napi_derive::napi;

/// Loads the parser model from the bytes of `parser.bin` (main.js does this on require).
#[napi]
pub fn load_model(bytes: Buffer) -> napi::Result<()> {
    postalite_core::load_model(&bytes).map_err(|e| napi::Error::from_reason(e.to_string()))
}

/// True once a model is loaded.
#[napi]
pub fn model_ready() -> bool {
    postalite_core::model_ready()
}

/// Options for `parseAddress`: `country` (ISO code, any case) is a hint for the ten launch
/// countries; `language` is accepted and unused (libpostal compatibility).
#[napi(object)]
pub struct ParseOptions {
    pub language: Option<String>,
    pub country: Option<String>,
}

/// Options for `expandAddress`: the dictionaries' language codes.
#[napi(object)]
pub struct ExpandOptions {
    pub languages: Option<Vec<String>>,
}

/// Options for `matchAddresses` and `dedupe`.
#[napi(object)]
pub struct MatchOptions {
    pub country: Option<String>,
    pub same_threshold: Option<f64>,
    pub different_threshold: Option<f64>,
}

/// One compared component: what was compared and how it came out.
#[napi(object)]
pub struct Reason {
    pub component: String,
    pub outcome: String,
    pub left: String,
    pub right: String,
}

/// The answer for one pair: `verdict` ("same", "different" or "unsure"), `score` (0 to 1) and
/// the `reasons`.
#[napi(object)]
pub struct MatchResult {
    pub verdict: String,
    pub score: f64,
    pub reasons: Vec<Reason>,
}

fn core_match_options(options: Option<MatchOptions>) -> postalite_core::MatchOptions {
    let defaults = postalite_core::MatchOptions::default();
    let Some(o) = options else {
        return defaults;
    };
    postalite_core::MatchOptions {
        country: o.country,
        same_threshold: o
            .same_threshold
            .map_or(defaults.same_threshold, |t| t as f32),
        different_threshold: o
            .different_threshold
            .map_or(defaults.different_threshold, |t| t as f32),
    }
}

/// Labelled components of an address in input order: `[[value, label], ...]`.
#[napi]
pub fn parse_address(address: String, options: Option<ParseOptions>) -> Vec<Vec<String>> {
    let options = options.map_or_else(postalite_core::ParseOptions::default, |o| {
        postalite_core::ParseOptions {
            language: o.language,
            country: o.country,
        }
    });
    postalite_core::parse_address(&address, &options)
        .into_iter()
        .map(|(value, label)| vec![value, label])
        .collect()
}

/// Normalized forms of an address, the most likely first.
#[napi]
pub fn expand_address(address: String, options: Option<ExpandOptions>) -> Vec<String> {
    let options = postalite_core::ExpandOptions {
        languages: options.and_then(|o| o.languages).unwrap_or_default(),
        ..postalite_core::ExpandOptions::default()
    };
    postalite_core::expand_address(&address, &options)
}

/// Are two addresses the same place?
#[napi]
pub fn match_addresses(a: String, b: String, options: Option<MatchOptions>) -> MatchResult {
    let r = postalite_core::match_addresses(&a, &b, &core_match_options(options));
    MatchResult {
        verdict: r.verdict.as_str().to_string(),
        score: f64::from(r.score),
        reasons: r
            .reasons
            .into_iter()
            .map(|x| Reason {
                component: x.component,
                outcome: x.outcome.as_str().to_string(),
                left: x.left,
                right: x.right,
            })
            .collect(),
    }
}

/// Groups addresses that are the same place: clusters of indices into `addresses`.
#[napi]
pub fn dedupe(addresses: Vec<String>, options: Option<MatchOptions>) -> Vec<Vec<u32>> {
    postalite_core::dedupe(&addresses, &core_match_options(options))
        .into_iter()
        .map(|c| c.into_iter().map(|i| i as u32).collect())
        .collect()
}

/// The library version.
#[napi]
pub fn version() -> String {
    postalite_core::VERSION.to_string()
}
