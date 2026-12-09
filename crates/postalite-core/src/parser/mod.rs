//! `parse_address`: label each part of an address with libpostal's component names.
//!
//! The text is split into tokens, each token gets hashed features, and a linear-chain model
//! (trained by `training/`, bundled in `data/model/parser.bin`) picks the best label sequence.
//! Neighbouring tokens with the same label form one component, returned lowercase in input order.

mod features;
mod model;
mod tokenize;
#[cfg(feature = "train")]
pub mod train;

pub use model::{Model, ModelError};
pub use tokenize::{tokenize, Token};

#[cfg(feature = "bundled-model")]
use std::sync::OnceLock;

/// Options accepted for libpostal compatibility. The v1 model reads the text alone; a language or
/// country hint is accepted and ignored.
#[derive(Clone, Debug, Default)]
pub struct ParseOptions {
    pub language: Option<String>,
    pub country: Option<String>,
}

#[cfg(feature = "bundled-model")]
static BUNDLED: &[u8] = include_bytes!("../../data/model/parser.bin");

/// The bundled model, loaded once. An error here means a broken build, and is tested.
#[cfg(feature = "bundled-model")]
pub fn bundled_model() -> Result<&'static Model, &'static ModelError> {
    static MODEL: OnceLock<Result<Model, ModelError>> = OnceLock::new();
    MODEL.get_or_init(|| Model::from_bytes(BUNDLED)).as_ref()
}

/// Labels the parts of `text`: `[(value, label)]` in input order, values lowercase.
/// Empty or unparseable input gives an empty list.
#[cfg(feature = "bundled-model")]
pub fn parse_address(text: &str, _options: &ParseOptions) -> Vec<(String, String)> {
    match bundled_model() {
        Ok(model) => parse_with(model, text),
        Err(_) => Vec::new(),
    }
}

/// Token labels (indices into `model.labels`) for `text`, with its tokens.
pub fn label_tokens(model: &Model, text: &str) -> (Vec<Token>, Vec<usize>) {
    let tokens = tokenize(text);
    if tokens.is_empty() {
        return (tokens, Vec::new());
    }
    let words = features::words(text, &tokens);
    let n = model.labels.len();
    let mut scores = vec![0f32; tokens.len() * n];
    let mut feats = Vec::with_capacity(64);
    for i in 0..tokens.len() {
        features::features(&words, i, &mut feats);
        model.emissions(&feats, &mut scores[i * n..(i + 1) * n]);
    }
    let path = model::viterbi(&scores, n, &model.transitions);
    (tokens, path)
}

/// `parse_address` with a given model.
pub fn parse_with(model: &Model, text: &str) -> Vec<(String, String)> {
    let (tokens, path) = label_tokens(model, text);
    let mut out: Vec<(String, String)> = Vec::new();
    let mut last: Option<usize> = None;
    for (token, &label) in tokens.iter().zip(&path) {
        let value = text[token.start..token.end].to_lowercase();
        match out.last_mut() {
            Some((v, _)) if last == Some(label) && !token.comma_before => {
                v.push(' ');
                v.push_str(&value);
            }
            _ => out.push((value, model.labels[label].clone())),
        }
        last = Some(label);
    }
    out
}

#[cfg(all(test, feature = "bundled-model"))]
mod tests {
    use super::*;

    #[test]
    fn bundled_model_loads() {
        let model = bundled_model().expect("bundled model loads");
        assert!(model.labels.iter().any(|l| l == "road"));
        assert!(model.metadata.contains("seed"));
    }

    #[test]
    fn bundled_model_fits_its_budget() {
        // US+GB model at most 15 MB (F06); all launch countries together at most 50 MB.
        assert!(
            BUNDLED.len() <= 15_000_000,
            "model is {} bytes",
            BUNDLED.len()
        );
    }

    #[test]
    fn garbage_input_never_panics() {
        let o = ParseOptions::default();
        let long = "1 Main St ".repeat(1000);
        let inputs = [
            "\u{0}\u{1}\u{7f}",
            "🏠🏠 🏡",
            "!!!",
            "....",
            "ß",
            "\u{202e}12 Main St",
            long.as_str(),
        ];
        for text in inputs {
            let parts = parse_address(text, &o);
            assert!(parts.iter().all(|(v, l)| !v.is_empty() && !l.is_empty()));
        }
        assert!(!parse_address(&long, &o).is_empty());
    }

    #[test]
    fn empty_input_gives_nothing() {
        let o = ParseOptions::default();
        assert!(parse_address("", &o).is_empty());
        assert!(parse_address(" , ;", &o).is_empty());
    }

    #[test]
    fn parses_a_us_address() {
        let got = parse_address(
            "123 Main St, Springfield, IL 62704",
            &ParseOptions::default(),
        );
        let want = [
            ("123", "house_number"),
            ("main st", "road"),
            ("springfield", "city"),
            ("il", "state"),
            ("62704", "postcode"),
        ];
        let want: Vec<(String, String)> = want
            .iter()
            .map(|(v, l)| ((*v).to_string(), (*l).to_string()))
            .collect();
        assert_eq!(got, want);
    }
}
