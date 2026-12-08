//! Runs every case in `tests/golden/` that targets a core function.

use serde::Deserialize;
use std::fs;
use std::path::PathBuf;

#[derive(Deserialize)]
struct Case {
    #[serde(rename = "fn")]
    function: String,
    input: String,
    expected: serde_json::Value,
}

fn golden_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../tests/golden")
}

fn cases(file: &str) -> Vec<Case> {
    let path = golden_dir().join(file);
    let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
    text.lines()
        .filter(|l| !l.trim().is_empty())
        .enumerate()
        .map(|(i, l)| {
            serde_json::from_str(l).unwrap_or_else(|e| panic!("{file} line {}: {e}", i + 1))
        })
        .collect()
}

#[test]
fn normalize_whitespace_golden() {
    let all = cases("normalize_whitespace.jsonl");
    assert!(!all.is_empty(), "no golden cases");
    for case in all {
        assert_eq!(case.function, "normalize_whitespace");
        let got = postalite_core::normalize_whitespace(&case.input);
        assert_eq!(
            serde_json::Value::String(got),
            case.expected,
            "input {:?}",
            case.input
        );
    }
}
