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

use std::sync::OnceLock;

/// Options accepted for libpostal compatibility. `country` (ISO 3166 alpha-2, any case) is used as
/// a hint when it names a launch country; `language` is accepted and unused.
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

/// A model supplied at run time (the WebAssembly build ships the model as a separate file).
static LOADED: OnceLock<Model> = OnceLock::new();

/// Supplies the parser model at run time, from the bytes of a model file. The first model loaded
/// stays for the life of the process; loading again is a no-op that still checks the bytes.
pub fn load_model(bytes: &[u8]) -> Result<(), ModelError> {
    let model = Model::from_bytes(bytes)?;
    let _ = LOADED.set(model);
    Ok(())
}

/// The model `parse_address` uses: one loaded at run time, else the bundled one, if any.
pub fn active_model() -> Option<&'static Model> {
    if let Some(model) = LOADED.get() {
        return Some(model);
    }
    #[cfg(feature = "bundled-model")]
    {
        bundled_model().ok()
    }
    #[cfg(not(feature = "bundled-model"))]
    {
        None
    }
}

/// True when a model is available, bundled or loaded.
pub fn model_ready() -> bool {
    active_model().is_some()
}

/// Labels the parts of `text`: `[(value, label)]` in input order, values lowercase.
/// Empty or unparseable input, or no model (see [`load_model`]), gives an empty list.
pub fn parse_address(text: &str, options: &ParseOptions) -> Vec<(String, String)> {
    match active_model() {
        Some(model) => parse_with_hint(model, text, country_hint(options)),
        None => Vec::new(),
    }
}

/// The countries the bundled model is trained on (D-03).
pub const LAUNCH_COUNTRIES: [&str; 10] =
    ["US", "GB", "CA", "AU", "IN", "DE", "FR", "ES", "IT", "BR"];

/// The hint for `options.country`: its upper-case code if it is a launch country, else none.
pub fn country_hint(options: &ParseOptions) -> Option<&'static str> {
    let code = options.country.as_deref()?.trim().to_ascii_uppercase();
    let code = if code == "UK" { "GB".to_string() } else { code };
    LAUNCH_COUNTRIES.iter().copied().find(|c| *c == code)
}

/// Token labels (indices into `model.labels`) for `text`, with its tokens.
pub fn label_tokens(model: &Model, text: &str, hint: Option<&str>) -> (Vec<Token>, Vec<usize>) {
    let tokens = tokenize(text);
    if tokens.is_empty() {
        return (tokens, Vec::new());
    }
    let words = features::words(text, &tokens);
    let n = model.labels.len();
    let mut scores = vec![0f32; tokens.len() * n];
    let mut feats = Vec::with_capacity(64);
    for i in 0..tokens.len() {
        features::features(&words, i, hint, &mut feats);
        model.emissions(&feats, &mut scores[i * n..(i + 1) * n]);
    }
    let path = model::viterbi(&scores, n, &model.transitions);
    (tokens, path)
}

/// `parse_address` with a given model and no country hint.
pub fn parse_with(model: &Model, text: &str) -> Vec<(String, String)> {
    parse_with_hint(model, text, None)
}

/// `parse_address` with a given model and an optional country hint.
pub fn parse_with_hint(model: &Model, text: &str, hint: Option<&str>) -> Vec<(String, String)> {
    let (tokens, path) = label_tokens(model, text, hint);
    let mut out: Vec<(String, String)> = Vec::new();
    let mut last: Option<usize> = None;
    let mut prev_end = 0;
    for (token, &label) in tokens.iter().zip(&path) {
        let value = text[token.start..token.end].to_lowercase();
        let between = &text[prev_end..token.start];
        prev_end = token.end;
        match out.last_mut() {
            Some((v, _)) if last == Some(label) && !token.comma_before => {
                v.push(' ');
                if token.dash_before {
                    // the dash run as typed, between the spaces around it
                    v.push_str(between.trim());
                    v.push(' ');
                }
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
    fn a_loaded_model_is_checked_and_used() {
        assert!(load_model(b"not a model").is_err());
        load_model(BUNDLED).expect("the bundled bytes load at run time");
        assert!(model_ready());
        let parts = parse_address("123 Main St", &ParseOptions::default());
        assert!(parts.contains(&("123".to_string(), "house_number".to_string())));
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
    fn country_hints_are_normalized() {
        let hint = |c: &str| {
            country_hint(&ParseOptions {
                language: None,
                country: Some(c.into()),
            })
        };
        assert_eq!(hint("de"), Some("DE"));
        assert_eq!(hint(" uk "), Some("GB"));
        assert_eq!(hint("JP"), None);
        assert_eq!(country_hint(&ParseOptions::default()), None);
        // A wrong hint still parses.
        let o = ParseOptions {
            language: None,
            country: Some("FR".into()),
        };
        assert!(!parse_address("123 Main St, Springfield, IL 62704", &o).is_empty());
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
