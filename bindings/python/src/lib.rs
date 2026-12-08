//! Thin Python binding: converts types and calls `postalite_core`. No address logic here.

use pyo3::prelude::*;

/// Collapse every run of whitespace to a single space and trim both ends.
#[pyfunction]
fn normalize_whitespace(text: &str) -> String {
    postalite_core::normalize_whitespace(text)
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", postalite_core::VERSION)?;
    m.add_function(wrap_pyfunction!(normalize_whitespace, m)?)?;
    Ok(())
}
