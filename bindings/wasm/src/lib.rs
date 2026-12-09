//! WebAssembly binding: converts types and calls postalite-core. Results cross as JSON text,
//! which the JS wrapper (bindings/node/wasm/index.js) parses. No address logic lives here.

use serde_json::{json, Value};
use wasm_bindgen::prelude::*;

const NO_MODEL: &str = "postalite: the parser model is not loaded; await init() first";

fn need_model() -> Result<(), JsError> {
    if postalite_core::model_ready() {
        Ok(())
    } else {
        Err(JsError::new(NO_MODEL))
    }
}

fn match_options(
    country: Option<String>,
    same_threshold: Option<f64>,
    different_threshold: Option<f64>,
) -> postalite_core::MatchOptions {
    let defaults = postalite_core::MatchOptions::default();
    postalite_core::MatchOptions {
        country,
        same_threshold: same_threshold.map_or(defaults.same_threshold, |t| t as f32),
        different_threshold: different_threshold.map_or(defaults.different_threshold, |t| t as f32),
    }
}

/// Loads the parser model from the bytes of `parser.bin` (not compressed).
#[wasm_bindgen]
pub fn load_model(bytes: &[u8]) -> Result<(), JsError> {
    postalite_core::load_model(bytes).map_err(|e| JsError::new(&e.to_string()))
}

/// True once a model is loaded.
#[wasm_bindgen]
pub fn model_ready() -> bool {
    postalite_core::model_ready()
}

/// `[[value, label], ...]` as JSON.
#[wasm_bindgen]
pub fn parse_address(address: &str, country: Option<String>) -> Result<String, JsError> {
    need_model()?;
    let options = postalite_core::ParseOptions {
        language: None,
        country,
    };
    let parts: Vec<[String; 2]> = postalite_core::parse_address(address, &options)
        .into_iter()
        .map(|(value, label)| [value, label])
        .collect();
    Ok(json!(parts).to_string())
}

/// Normalized forms as JSON (no model needed).
#[wasm_bindgen]
pub fn expand_address(address: &str, languages: Option<Vec<String>>) -> String {
    let options = postalite_core::ExpandOptions {
        languages: languages.unwrap_or_default(),
        ..postalite_core::ExpandOptions::default()
    };
    json!(postalite_core::expand_address(address, &options)).to_string()
}

/// `{verdict, score, reasons: [{component, outcome, left, right}]}` as JSON.
#[wasm_bindgen]
pub fn match_addresses(
    a: &str,
    b: &str,
    country: Option<String>,
    same_threshold: Option<f64>,
    different_threshold: Option<f64>,
) -> Result<String, JsError> {
    need_model()?;
    let options = match_options(country, same_threshold, different_threshold);
    let r = postalite_core::match_addresses(a, b, &options);
    let reasons: Vec<Value> = r
        .reasons
        .iter()
        .map(|x| {
            json!({"component": x.component, "outcome": x.outcome.as_str(),
                   "left": x.left, "right": x.right})
        })
        .collect();
    Ok(json!({"verdict": r.verdict.as_str(), "score": r.score, "reasons": reasons}).to_string())
}

/// Clusters of indices as JSON.
#[wasm_bindgen]
pub fn dedupe(
    addresses: Vec<String>,
    country: Option<String>,
    same_threshold: Option<f64>,
    different_threshold: Option<f64>,
) -> Result<String, JsError> {
    need_model()?;
    let options = match_options(country, same_threshold, different_threshold);
    Ok(json!(postalite_core::dedupe(&addresses, &options)).to_string())
}

/// The library version.
#[wasm_bindgen]
pub fn version() -> String {
    postalite_core::VERSION.to_string()
}
