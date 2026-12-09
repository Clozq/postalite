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

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", postalite_core::VERSION)?;
    m.add_function(wrap_pyfunction!(normalize_whitespace, m)?)?;
    m.add_function(wrap_pyfunction!(expand_address, m)?)?;
    m.add_function(wrap_pyfunction!(parse_address, m)?)?;
    Ok(())
}
