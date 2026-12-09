//! Thin Python binding: converts types and calls `postalite_core`. No address logic here.

use pyo3::prelude::*;

/// Collapse every run of whitespace to a single space and trim both ends.
#[pyfunction]
fn normalize_whitespace(text: &str) -> String {
    postalite_core::normalize_whitespace(text)
}

/// Normalized variants of an address, best first (libpostal's `expand_address` shape).
#[pyfunction]
#[pyo3(signature = (text, languages=None))]
fn expand_address(text: &str, languages: Option<Vec<String>>) -> Vec<String> {
    let options = postalite_core::ExpandOptions {
        languages: languages.unwrap_or_default(),
        ..postalite_core::ExpandOptions::default()
    };
    postalite_core::expand_address(text, &options)
}

/// Labelled components of an address, best guess, in input order (libpostal's `parse_address`
/// shape): `[(value, label)]`. `country` (ISO code, any case) is a hint for the ten launch
/// countries and ignored otherwise; `language` is accepted and unused.
#[pyfunction]
#[pyo3(signature = (address, language=None, country=None))]
fn parse_address(
    address: &str,
    language: Option<String>,
    country: Option<String>,
) -> Vec<(String, String)> {
    let options = postalite_core::ParseOptions { language, country };
    postalite_core::parse_address(address, &options)
}

/// The answer for one pair: `verdict` ("same", "different" or "unsure"), `score` (0 to 1) and
/// `reasons`, one `(component, outcome, left, right)` tuple per compared component.
#[pyclass(frozen, get_all, module = "postalite")]
struct MatchResult {
    verdict: String,
    score: f32,
    reasons: Vec<(String, String, String, String)>,
}

#[pymethods]
impl MatchResult {
    fn __repr__(&self) -> String {
        format!(
            "MatchResult(verdict={:?}, score={:.3}, reasons={})",
            self.verdict,
            self.score,
            self.reasons.len()
        )
    }
}

fn match_options(
    country: Option<String>,
    same_threshold: Option<f32>,
    different_threshold: Option<f32>,
) -> postalite_core::MatchOptions {
    let defaults = postalite_core::MatchOptions::default();
    postalite_core::MatchOptions {
        country,
        same_threshold: same_threshold.unwrap_or(defaults.same_threshold),
        different_threshold: different_threshold.unwrap_or(defaults.different_threshold),
    }
}

/// Are two addresses the same place? Returns a [`MatchResult`].
#[pyfunction]
#[pyo3(signature = (a, b, country=None, same_threshold=None, different_threshold=None))]
fn match_addresses(
    a: &str,
    b: &str,
    country: Option<String>,
    same_threshold: Option<f32>,
    different_threshold: Option<f32>,
) -> MatchResult {
    let options = match_options(country, same_threshold, different_threshold);
    let r = postalite_core::match_addresses(a, b, &options);
    MatchResult {
        verdict: r.verdict.as_str().to_string(),
        score: r.score,
        reasons: r
            .reasons
            .into_iter()
            .map(|x| (x.component, x.outcome.as_str().to_string(), x.left, x.right))
            .collect(),
    }
}

/// Clusters of positions in `addresses` that are the same place; every position appears once.
#[pyfunction]
#[pyo3(signature = (addresses, country=None, same_threshold=None, different_threshold=None))]
fn dedupe(
    addresses: Vec<String>,
    country: Option<String>,
    same_threshold: Option<f32>,
    different_threshold: Option<f32>,
) -> Vec<Vec<usize>> {
    let options = match_options(country, same_threshold, different_threshold);
    postalite_core::dedupe(&addresses, &options)
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", postalite_core::VERSION)?;
    m.add_function(wrap_pyfunction!(normalize_whitespace, m)?)?;
    m.add_function(wrap_pyfunction!(expand_address, m)?)?;
    m.add_function(wrap_pyfunction!(parse_address, m)?)?;
    m.add_function(wrap_pyfunction!(match_addresses, m)?)?;
    m.add_function(wrap_pyfunction!(dedupe, m)?)?;
    m.add_class::<MatchResult>()?;
    Ok(())
}
