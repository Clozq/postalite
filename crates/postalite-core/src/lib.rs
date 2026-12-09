//! postalite core: address normalization, parsing and matching.
//!
//! All address logic lives in this crate; the Python, Node and WebAssembly bindings only convert
//! types and call into it.

// Core logic never needs unsafe; bindings may (generated FFI glue), so the ban is per crate.
#![forbid(unsafe_code)]

pub mod clean;
pub mod dictionary;
mod expand;
#[cfg(feature = "bundled-model")]
pub mod matcher;
pub mod parser;

pub use expand::{expand_address, ExpandOptions};
#[cfg(feature = "bundled-model")]
pub use matcher::{dedupe, match_addresses, MatchOptions, MatchResult, Outcome, Reason, Verdict};
#[cfg(feature = "bundled-model")]
pub use parser::parse_address;
pub use parser::ParseOptions;

/// The library version, shared by every binding.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Collapse every run of whitespace to a single space and trim both ends.
///
/// A placeholder that proves the binding round-trip; F03's normalizer replaces it.
pub fn normalize_whitespace(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_is_set() {
        assert!(!VERSION.is_empty());
    }

    #[test]
    fn empty_input_gives_empty_output() {
        assert_eq!(normalize_whitespace(""), "");
        assert_eq!(normalize_whitespace(" \t\n "), "");
    }
}
