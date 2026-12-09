//! `expand_address`: normalized variants of an address, best first (libpostal-compatible shape).

use crate::clean::clean;
use crate::dictionary::{self, Dictionary, Kind, Meaning, Position};
use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashSet};

/// The most variants `expand_address` ever returns, whatever `ExpandOptions::max` asks for.
pub const MAX_VARIANTS: usize = 16;

/// Options for [`expand_address`].
#[derive(Clone, Debug)]
pub struct ExpandOptions {
    /// Language codes whose dictionaries to use. Empty means a guess: English, unless the address
    /// has a French, Spanish, Catalan, Italian, German or Portuguese street word, for which no
    /// dictionary is bundled yet (so "rue de la paix" never becomes "rue delaware lane paix").
    pub languages: Vec<String>,
    /// Strip accents to ASCII (default true, like libpostal).
    pub strip_accents: bool,
    /// Most variants to return (default and ceiling: [`MAX_VARIANTS`]).
    pub max: usize,
}

impl Default for ExpandOptions {
    fn default() -> Self {
        Self {
            languages: Vec::new(),
            strip_accents: true,
            max: 16,
        }
    }
}

/// Normalized variants of `text`, best first, de-duplicated, at most `options.max`.
/// Empty input gives an empty list; input without known abbreviations gives its cleaned form.
pub fn expand_address(text: &str, options: &ExpandOptions) -> Vec<String> {
    let max = options.max.min(MAX_VARIANTS);
    let cleaned = clean(text, options.strip_accents);
    if cleaned.is_empty() || max == 0 {
        return Vec::new();
    }
    let dict = if options.languages.is_empty() {
        (!looks_non_english(&cleaned)).then(dictionary::english)
    } else {
        options
            .languages
            .iter()
            .find_map(|l| dictionary::for_language(&l.to_lowercase()))
    };
    let Some(dict) = dict else {
        return vec![cleaned];
    };
    let tokens: Vec<&str> = cleaned.split(' ').collect();
    let spans = segment(&tokens, dict);
    let choices: Vec<Vec<String>> = (0..spans.len())
        .map(|i| candidates(&spans, i, dict))
        .collect();
    best_first(&choices, max)
}

/// Street words that mark an address as French, Spanish, Catalan, Italian, German or Portuguese,
/// whole or as a German compound's ending ("hauptstrasse"). Words English addresses also use
/// ("boulevard", "plaza", "place", "avenue") are left out.
fn looks_non_english(cleaned: &str) -> bool {
    const WORDS: [&str; 22] = [
        "rue",
        "chemin",
        "impasse",
        "allee",
        "quai",
        "calle",
        "avenida",
        "carrer",
        "paseo",
        "camino",
        "carretera",
        "via",
        "viale",
        "piazza",
        "piazzale",
        "corso",
        "vicolo",
        "rua",
        "travessa",
        "praca",
        "estrada",
        "rodovia",
    ];
    const ENDINGS: [&str; 5] = ["strasse", "str", "platz", "gasse", "weg"];
    cleaned.split(' ').any(|w| {
        WORDS.contains(&w)
            || ENDINGS
                .iter()
                .any(|e| w.ends_with(e) && (w.len() > e.len() || *e != "str"))
    })
}

/// A run of tokens matched as one dictionary phrase, or a single plain token.
struct Span<'a> {
    text: String,
    meanings: Option<&'a [Meaning]>,
}

/// Split tokens into spans, taking the longest dictionary phrase at each position.
fn segment<'a>(tokens: &[&str], dict: &'a Dictionary) -> Vec<Span<'a>> {
    let mut spans = Vec::new();
    let mut i = 0;
    while i < tokens.len() {
        let longest = dict.max_tokens().min(tokens.len() - i).max(1);
        let found = (1..=longest).rev().find_map(|len| {
            let phrase = tokens[i..i + len].join(" ");
            dict.meanings(&phrase).map(|m| (len, phrase, m))
        });
        match found {
            Some((len, text, meanings)) => {
                spans.push(Span {
                    text,
                    meanings: Some(meanings),
                });
                i += len;
            }
            None => {
                spans.push(Span {
                    text: tokens[i].to_string(),
                    meanings: None,
                });
                i += 1;
            }
        }
    }
    spans
}

/// A house or unit number such as "12", "221b" or "4-6"; ordinals ("5th") count as words.
fn is_number(text: &str) -> bool {
    let starts_with_digit = text.chars().next().is_some_and(|c| c.is_ascii_digit());
    let ordinal = ["st", "nd", "rd", "th"].iter().any(|s| {
        text.strip_suffix(s)
            .is_some_and(|d| !d.is_empty() && d.chars().all(|c| c.is_ascii_digit()))
    });
    starts_with_digit && !ordinal
}

fn is_postcode(text: &str) -> bool {
    text.len() >= 4 && text.chars().all(|c| c.is_ascii_digit())
}

/// The variants for span `i`, best first, using its neighbours to choose among meanings.
fn candidates(spans: &[Span<'_>], i: usize, dict: &Dictionary) -> Vec<String> {
    let span = &spans[i];
    let Some(meanings) = span.meanings else {
        return vec![span.text.clone()];
    };
    if dict.is_canonical(&span.text) {
        return vec![span.text.clone()];
    }
    let prev = i.checked_sub(1).map(|j| &spans[j]);
    let after_word = prev.is_some_and(|p| !is_number(&p.text));
    let after_unit = prev
        .and_then(|p| p.meanings)
        .is_some_and(|ms| ms.iter().any(|m| m.kind.unit_like()));
    if span.text.chars().count() == 1
        && (!matches!(span.text.as_str(), "n" | "s" | "e" | "w") || after_unit)
    {
        return vec![span.text.clone()];
    }
    let next = spans.get(i + 1).map(|n| n.text.as_str());
    let before_postcode = next.is_some_and(is_postcode);
    let before_unit_number = next.is_some_and(|n| is_number(n) && n.len() <= 4);
    let preference = |kind: Kind| -> u8 {
        let fits = match kind.position() {
            Position::AfterWord => after_word,
            Position::Leading => !after_word,
            Position::Anywhere => true,
        };
        if (before_postcode && kind == Kind::Toponym) || (before_unit_number && kind.unit_like()) {
            0
        } else if fits {
            1
        } else {
            2
        }
    };
    let mut ranked: Vec<&Meaning> = meanings.iter().collect();
    ranked.sort_by_key(|m| (preference(m.kind), m.kind));
    let mut out: Vec<String> = Vec::new();
    for m in &ranked {
        if !out.contains(&m.canonical) {
            out.push(m.canonical.clone());
        }
    }
    if dict.is_ambiguous(&span.text) {
        let fits = ranked.first().is_some_and(|m| preference(m.kind) < 2);
        out.insert(usize::from(fits).min(out.len()), span.text.clone());
    }
    out
}

/// A combination of choices: total rank plus the non-zero (span, rank) picks, sorted by span.
#[derive(PartialEq, Eq)]
struct State {
    total: usize,
    picks: Vec<(usize, usize)>,
}

impl State {
    /// Dense left-to-right comparison of the picks (a missing span means rank 0).
    fn dense_cmp(&self, other: &Self) -> Ordering {
        let (mut a, mut b) = (self.picks.iter().peekable(), other.picks.iter().peekable());
        loop {
            match (a.peek(), b.peek()) {
                (None, None) => return Ordering::Equal,
                (Some(_), None) => return Ordering::Greater,
                (None, Some(_)) => return Ordering::Less,
                (Some(&&(ia, ra)), Some(&&(ib, rb))) => match ia.cmp(&ib) {
                    Ordering::Less => return Ordering::Greater,
                    Ordering::Greater => return Ordering::Less,
                    Ordering::Equal if ra != rb => return ra.cmp(&rb),
                    Ordering::Equal => {
                        a.next();
                        b.next();
                    }
                },
            }
        }
    }
}

impl Ord for State {
    // Reversed so BinaryHeap (a max-heap) pops the best state first.
    fn cmp(&self, other: &Self) -> Ordering {
        other
            .total
            .cmp(&self.total)
            .then_with(|| other.dense_cmp(self))
    }
}

impl PartialOrd for State {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

/// Enumerate combinations by lowest total rank, then left to right; join, de-duplicate, cap.
fn best_first(choices: &[Vec<String>], max: usize) -> Vec<String> {
    let varying: Vec<usize> = (0..choices.len())
        .filter(|&i| choices[i].len() > 1)
        .collect();
    let mut heap = BinaryHeap::from([State {
        total: 0,
        picks: Vec::new(),
    }]);
    let mut seen: HashSet<Vec<(usize, usize)>> = HashSet::new();
    let mut out: Vec<String> = Vec::new();
    let mut pops = 0;
    while let Some(state) = heap.pop() {
        pops += 1;
        let text = render(choices, &state.picks);
        if !out.contains(&text) {
            out.push(text);
        }
        if out.len() >= max || pops >= max.saturating_mul(64) {
            break;
        }
        for &i in &varying {
            let rank = state.picks.iter().find(|p| p.0 == i).map_or(0, |p| p.1);
            if rank + 1 >= choices[i].len() {
                continue;
            }
            let mut picks: Vec<(usize, usize)> =
                state.picks.iter().filter(|p| p.0 != i).copied().collect();
            picks.push((i, rank + 1));
            picks.sort_unstable();
            if seen.insert(picks.clone()) {
                heap.push(State {
                    total: state.total + 1,
                    picks,
                });
            }
        }
    }
    out
}

fn render(choices: &[Vec<String>], picks: &[(usize, usize)]) -> String {
    let words: Vec<&str> = choices
        .iter()
        .enumerate()
        .map(|(i, c)| {
            let rank = picks.iter().find(|p| p.0 == i).map_or(0, |p| p.1);
            c[rank].as_str()
        })
        .collect();
    words.join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn first(text: &str) -> String {
        expand_address(text, &ExpandOptions::default())
            .into_iter()
            .next()
            .unwrap_or_default()
    }

    #[test]
    fn street_or_saint_by_position() {
        assert_eq!(first("123 Main St"), "123 main street");
        assert_eq!(first("12 St Johns Rd"), "12 saint johns road");
        assert_eq!(first("100 5th St"), "100 5th street");
    }

    #[test]
    fn units_directions_and_regions() {
        assert_eq!(first("Apt N"), "apartment n");
        assert_eq!(
            first("1600 Pennsylvania Ave NW"),
            "1600 pennsylvania avenue northwest"
        );
        assert_eq!(first("350 5th Ave Fl 34"), "350 5th avenue floor 34");
        assert_eq!(first("Miami FL 33101"), "miami florida 33101");
    }

    #[test]
    fn other_languages_keep_their_words_without_a_hint() {
        assert_eq!(
            first("12 Rue de la Paix, 75002 Paris"),
            "12 rue de la paix 75002 paris"
        );
        assert_eq!(
            first("Calle de Alcalá 45, 28014 Madrid"),
            "calle de alcala 45 28014 madrid"
        );
        assert_eq!(
            first("Hauptstr. 5, 10115 Berlin"),
            "hauptstr 5 10115 berlin"
        );
        assert_eq!(first("Via Roma 1, Milano"), "via roma 1 milano");
        assert_eq!(first("12 Main St"), "12 main street");
        assert!(!looks_non_english("10 downing street london"));
    }

    #[test]
    fn empty_and_unknown() {
        assert!(expand_address("  ;; ", &ExpandOptions::default()).is_empty());
        assert_eq!(first("hello world"), "hello world");
        let fr = ExpandOptions {
            languages: vec!["xx".into()],
            ..ExpandOptions::default()
        };
        assert_eq!(
            expand_address("12 Main St", &fr),
            vec!["12 main st".to_string()]
        );
    }

    #[test]
    fn max_is_clamped() {
        let huge = ExpandOptions {
            max: usize::MAX,
            ..ExpandOptions::default()
        };
        let text = "1 N St St Dr Ct Apt E ".repeat(200);
        assert!(expand_address(&text, &huge).len() <= MAX_VARIANTS);
    }

    #[test]
    fn capped_and_deduplicated() {
        let all = expand_address("1 N St St Dr Ct Apt E", &ExpandOptions::default());
        assert!(!all.is_empty() && all.len() <= 16);
        let unique: HashSet<&String> = all.iter().collect();
        assert_eq!(unique.len(), all.len());
    }
}
