//! Train postalite's parser model.
//!
//! ```text
//! postalite-train --examples examples.jsonl.gz --out parser.bin --bits 19 --epochs 6 --seed 20261208 \
//!     --meta '{"data_sha256": "..."}'
//! ```
//!
//! Reads training examples (training/README.md), maps each example's character spans onto the
//! parser's tokens, holds out one example in 100 (by id hash) to report accuracy per epoch, trains,
//! and writes the model file. Progress goes to stderr.

use flate2::read::GzDecoder;
use postalite_core::parser::tokenize;
use postalite_core::parser::train::{train, Example, TrainConfig};
use serde::Deserialize;
use std::collections::BTreeMap;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::process::ExitCode;

/// Label order of the model: libpostal's names, the set training/ produces.
pub const LABELS: [&str; 10] = [
    "house",
    "house_number",
    "road",
    "unit",
    "po_box",
    "suburb",
    "city",
    "state",
    "postcode",
    "country",
];

#[derive(Deserialize)]
struct Raw {
    id: String,
    country: String,
    input: String,
    tokens: Vec<(usize, usize, String)>,
}

/// The example's text with one label per parser token, or None when a token falls outside
/// every labelled span.
fn to_example(raw: &Raw) -> Option<Example> {
    let mut byte_at: Vec<usize> = raw.input.char_indices().map(|(b, _)| b).collect();
    byte_at.push(raw.input.len());
    let spans: Vec<(usize, usize, usize)> = raw
        .tokens
        .iter()
        .map(|(s, e, label)| {
            let l = LABELS.iter().position(|x| x == label)?;
            Some((*byte_at.get(*s)?, *byte_at.get(*e)?, l))
        })
        .collect::<Option<_>>()?;
    let labels = tokenize(&raw.input)
        .iter()
        .map(|t| {
            spans
                .iter()
                .find(|(s, e, _)| *s <= t.start && t.start < *e)
                .map(|x| x.2)
        })
        .collect::<Option<Vec<_>>>()?;
    // Half the examples (by id hash) carry their country as a hint, so the model works with and
    // without `country=`.
    let hint = (fnv(&raw.id) / 100 % 2 == 0).then(|| raw.country.clone());
    Some(Example {
        text: raw.input.clone(),
        labels,
        hint,
    })
}

fn fnv(text: &str) -> u64 {
    text.bytes().fold(0xcbf2_9ce4_8422_2325, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x0000_0100_0000_01b3)
    })
}

fn args() -> Result<BTreeMap<String, String>, String> {
    let mut out = BTreeMap::new();
    let mut it = std::env::args().skip(1);
    while let Some(key) = it.next() {
        let name = key.strip_prefix("--").ok_or(format!("unexpected {key}"))?;
        let value = it.next().ok_or(format!("{key} needs a value"))?;
        out.insert(name.to_string(), value);
    }
    Ok(out)
}

fn run() -> Result<(), String> {
    let a = args()?;
    let get = |k: &str| a.get(k).cloned().ok_or(format!("--{k} is required"));
    let num = |k: &str, d: u64| {
        a.get(k)
            .map_or(Ok(d), |v| v.parse().map_err(|e| format!("--{k}: {e}")))
    };
    let path = get("examples")?;
    let out = get("out")?;
    let bits = num("bits", 19)?;
    if !(8..=24).contains(&bits) {
        return Err(format!(
            "--bits {bits}: must be 8 to 24 (the model loader's range)"
        ));
    }
    let config = TrainConfig {
        labels: LABELS.iter().map(|s| (*s).to_string()).collect(),
        bits: u32::try_from(bits).map_err(|e| e.to_string())?,
        epochs: usize::try_from(num("epochs", 6)?).map_err(|e| e.to_string())?,
        seed: num("seed", 20_261_208)?,
    };

    let file = File::open(&path).map_err(|e| format!("{path}: {e}"))?;
    let (mut train_set, mut dev, mut skipped) = (Vec::new(), Vec::new(), 0usize);
    for line in BufReader::new(GzDecoder::new(file)).lines() {
        let line = line.map_err(|e| e.to_string())?;
        let raw: Raw = serde_json::from_str(&line).map_err(|e| e.to_string())?;
        match to_example(&raw) {
            Some(ex) if fnv(&raw.id) % 100 == 0 => dev.push(ex),
            Some(ex) => train_set.push(ex),
            None => skipped += 1,
        }
    }
    eprintln!(
        "train {} dev {} skipped {}",
        train_set.len(),
        dev.len(),
        skipped
    );

    let mut meta: serde_json::Map<String, serde_json::Value> = match a.get("meta") {
        Some(m) => serde_json::from_str(m).map_err(|e| format!("--meta: {e}"))?,
        None => serde_json::Map::new(),
    };
    meta.insert("seed".into(), config.seed.into());
    meta.insert("epochs".into(), config.epochs.into());
    meta.insert("bits".into(), config.bits.into());
    meta.insert("train_examples".into(), train_set.len().into());
    let mut epochs = Vec::new();
    let model = train(&train_set, &dev, &config, "", |r| {
        eprintln!(
            "epoch {} wrong {} dev {:?}",
            r.epoch, r.wrong_sequences, r.dev_token_accuracy
        );
        epochs.push(
            serde_json::json!({"epoch": r.epoch, "wrong": r.wrong_sequences,
            "dev_token_accuracy": r.dev_token_accuracy}),
        );
    });
    meta.insert("epoch_reports".into(), epochs.into());
    let mut model = model;
    model.metadata = serde_json::Value::Object(meta).to_string();
    std::fs::write(&out, model.to_bytes()).map_err(|e| format!("{out}: {e}"))?;
    eprintln!("wrote {out}");
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("postalite-train: {e}");
            ExitCode::FAILURE
        }
    }
}
