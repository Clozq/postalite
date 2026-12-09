//! Runs every case in `tests/golden/*.jsonl` against the core.

use postalite_core::{
    expand_address, match_addresses, normalize_whitespace, parse_address, ExpandOptions,
    MatchOptions, ParseOptions,
};
use serde::Deserialize;
use std::fs;
use std::path::PathBuf;

#[derive(Deserialize)]
struct Case {
    #[serde(rename = "fn")]
    function: String,
    #[serde(default)]
    input: String,
    #[serde(default)]
    a: String,
    #[serde(default)]
    b: String,
    #[serde(default)]
    country: Option<String>,
    expected: serde_json::Value,
}

fn golden_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../tests/golden")
}

fn all_cases() -> Vec<(String, Case)> {
    let mut files: Vec<PathBuf> = fs::read_dir(golden_dir())
        .expect("tests/golden exists")
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.extension().is_some_and(|x| x == "jsonl"))
        .collect();
    files.sort();
    let mut out = Vec::new();
    for path in files {
        let name = path
            .file_name()
            .map(|n| n.to_string_lossy().into_owned())
            .unwrap_or_default();
        let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("read {name}: {e}"));
        for (i, line) in text.lines().filter(|l| !l.trim().is_empty()).enumerate() {
            let case: Case =
                serde_json::from_str(line).unwrap_or_else(|e| panic!("{name} line {}: {e}", i + 1));
            out.push((format!("{name}:{}", i + 1), case));
        }
    }
    out
}

#[test]
fn golden() {
    let options = ExpandOptions::default();
    let mut failures = Vec::new();
    let mut count = 0;
    for (at, case) in all_cases() {
        count += 1;
        match case.function.as_str() {
            "normalize_whitespace" => {
                let got = normalize_whitespace(&case.input);
                if serde_json::Value::String(got.clone()) != case.expected {
                    failures.push(format!("{at} {:?}: got {got:?}", case.input));
                }
            }
            "expand_address" => {
                let got = expand_address(&case.input, &options);
                let first = case.expected["first"].as_str().unwrap_or_default();
                let got_first = got.first().map(String::as_str).unwrap_or_default();
                let missing: Vec<&str> = case.expected["contains"]
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(|v| v.as_str())
                            .filter(|v| !got.iter().any(|g| g == v))
                            .collect()
                    })
                    .unwrap_or_default();
                if got_first != first
                    || !missing.is_empty()
                    || got.len() > 16
                    || got != expand_address(&case.input, &options)
                {
                    failures.push(format!(
                        "{at} {:?}: first {got_first:?} want {first:?}; missing {missing:?}",
                        case.input
                    ));
                }
            }
            "parse_address" => {
                let options = ParseOptions {
                    language: None,
                    country: case.country.clone(),
                };
                let got = parse_address(&case.input, &options);
                let want: Vec<(String, String)> =
                    serde_json::from_value(case.expected.clone()).unwrap_or_default();
                if got != want {
                    failures.push(format!("{at} {:?}: got {got:?}", case.input));
                }
            }
            "match" => {
                let options = MatchOptions {
                    country: case.country.clone(),
                    ..MatchOptions::default()
                };
                let got = match_addresses(&case.a, &case.b, &options);
                let flipped = match_addresses(&case.b, &case.a, &options);
                let want = case.expected.as_str().unwrap_or_default();
                if got.verdict.as_str() != want || flipped.verdict != got.verdict {
                    failures.push(format!(
                        "{at} {:?} vs {:?}: got {} (flipped {})",
                        case.a,
                        case.b,
                        got.verdict.as_str(),
                        flipped.verdict.as_str()
                    ));
                }
            }
            other => failures.push(format!("{at}: unknown fn {other}")),
        }
    }
    assert!(count >= 300, "only {count} golden cases");
    assert!(
        failures.is_empty(),
        "{} of {count} golden cases failed:\n{}",
        failures.len(),
        failures.join("\n")
    );
}
