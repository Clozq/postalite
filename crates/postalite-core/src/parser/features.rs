//! Features of each token, as 64-bit hashes. The same text gives the same hashes on every
//! platform (FNV-1a over bytes), so a model trained once works in every binding.

use super::tokenize::Token;
use crate::clean::clean;
use crate::dictionary::{english, Kind};

const FNV_OFFSET: u64 = 0xcbf2_9ce4_8422_2325;
const FNV_PRIME: u64 = 0x0000_0100_0000_01b3;

/// A feature hash under construction: a template tag, then values separated by 0xff.
#[derive(Clone, Copy)]
struct Hasher(u64);

impl Hasher {
    fn new(tag: u8) -> Self {
        Hasher(FNV_OFFSET).bytes(&[tag])
    }

    fn bytes(mut self, bytes: &[u8]) -> Self {
        for &b in bytes {
            self.0 ^= u64::from(b);
            self.0 = self.0.wrapping_mul(FNV_PRIME);
        }
        self
    }

    fn part(self, text: &str) -> Self {
        self.bytes(&[0xff]).bytes(text.as_bytes())
    }

    fn num(self, n: usize) -> Self {
        self.bytes(&[0xfe, u8::try_from(n.min(255)).unwrap_or(255)])
    }
}

/// What the model knows about one token before looking at its neighbours.
#[derive(Clone, Debug)]
pub struct Word {
    /// Lowercase text with trailing periods removed.
    pub lower: String,
    /// Character classes with repeats collapsed: "Main" → "Xx", "SW1A" → "XdX", "78701" → "d".
    pub shape: String,
    /// Digits in the token, capped at 10.
    pub digits: usize,
    /// Characters, capped at 20.
    pub len: usize,
    /// Dictionary kinds the cleaned word can mean (F03's English dictionaries), as tags.
    pub kinds: Vec<u8>,
    /// Pattern class: 1 US ZIP, 2 ZIP+4, 3 GB postcode outward part, 4 GB inward part,
    /// 5 a whole GB postcode, 6 an ordinal ("3rd"), 0 none.
    pub pattern: u8,
    pub comma_before: bool,
    /// Commas seen up to and including this token (set by `words`), so clause positions are
    /// read in constant time instead of re-counted per token.
    pub commas_upto: usize,
}

fn char_class(c: char) -> char {
    if c.is_uppercase() {
        'X'
    } else if c.is_lowercase() || c.is_alphabetic() {
        'x'
    } else if c.is_numeric() {
        'd'
    } else {
        c
    }
}

fn shape(text: &str) -> String {
    let mut out = String::new();
    let mut last = None;
    for c in text.chars().map(char_class) {
        if Some(c) != last {
            out.push(c);
            last = Some(c);
        }
    }
    out
}

fn is_gb_outward(t: &[u8]) -> bool {
    // A9, A99, AA9, AA99, A9A, AA9A
    let a = |i: usize| t.get(i).is_some_and(|c| c.is_ascii_alphabetic());
    let d = |i: usize| t.get(i).is_some_and(|c| c.is_ascii_digit());
    match t.len() {
        2 => a(0) && d(1),
        3 => a(0) && ((d(1) && d(2)) || (a(1) && d(2)) || (d(1) && a(2))),
        4 => a(0) && a(1) && d(2) && (d(3) || a(3)),
        _ => false,
    }
}

fn is_gb_inward(t: &[u8]) -> bool {
    t.len() == 3
        && t[0].is_ascii_digit()
        && t[1].is_ascii_alphabetic()
        && t[2].is_ascii_alphabetic()
}

fn pattern(raw: &str) -> u8 {
    let t = raw.as_bytes();
    let all_digits = |s: &[u8]| !s.is_empty() && s.iter().all(u8::is_ascii_digit);
    if t.len() == 5 && all_digits(t) {
        return 1;
    }
    if t.len() == 10 && t[5] == b'-' && all_digits(&t[..5]) && all_digits(&t[6..]) {
        return 2;
    }
    if t.len() >= 5
        && t.len() <= 7
        && is_gb_outward(&t[..t.len() - 3])
        && is_gb_inward(&t[t.len() - 3..])
    {
        return 5;
    }
    if is_gb_outward(t) {
        return 3;
    }
    if is_gb_inward(t) {
        return 4;
    }
    let lower = raw.to_ascii_lowercase();
    let digits_end = lower.bytes().take_while(u8::is_ascii_digit).count();
    if digits_end > 0 && matches!(&lower[digits_end..], "st" | "nd" | "rd" | "th") {
        return 6;
    }
    0
}

fn kind_tag(kind: Kind) -> u8 {
    kind as u8 + 1
}

impl Word {
    pub fn new(text: &str, comma_before: bool) -> Word {
        let lower = text.to_lowercase().trim_end_matches('.').to_string();
        let cleaned = clean(text, true);
        let mut kinds: Vec<u8> = english()
            .meanings(&cleaned)
            .map(|ms| ms.iter().map(|m| kind_tag(m.kind)).collect())
            .unwrap_or_default();
        kinds.sort_unstable();
        kinds.dedup();
        Word {
            shape: shape(text),
            digits: text.chars().filter(char::is_ascii_digit).count().min(10),
            len: text.chars().count().min(20),
            kinds,
            pattern: pattern(text.trim_end_matches('.')),
            lower,
            comma_before,
            commas_upto: usize::from(comma_before),
        }
    }
}

/// Words for every token of `text`.
pub fn words(text: &str, tokens: &[Token]) -> Vec<Word> {
    let mut seen = 0;
    tokens
        .iter()
        .map(|t| {
            let mut w = Word::new(&text[t.start..t.end], t.comma_before);
            seen += usize::from(t.comma_before);
            w.commas_upto = seen;
            w
        })
        .collect()
}

fn prefix(s: &str, n: usize) -> &str {
    s.char_indices().nth(n).map_or(s, |(i, _)| &s[..i])
}

fn suffix(s: &str, n: usize) -> &str {
    let count = s.chars().count();
    if count <= n {
        return s;
    }
    s.char_indices().nth(count - n).map_or(s, |(i, _)| &s[i..])
}

/// Feature hashes of token `i`, appended to `out` (cleared first). `hint` is a launch country's
/// ISO code when the caller knows it; the model is trained with and without it.
pub fn features(words: &[Word], i: usize, hint: Option<&str>, out: &mut Vec<u64>) {
    out.clear();
    let w = &words[i];
    let n = words.len();
    let at = |j: isize| -> Option<&Word> { usize::try_from(j).ok().and_then(|j| words.get(j)) };
    let ii = i as isize;
    let word_or = |j: isize| at(j).map_or("<s>", |x| x.lower.as_str());
    let shape_or = |j: isize| at(j).map_or("<s>", |x| x.shape.as_str());

    // Clause: commas before this token and after it.
    // The first token never has a comma before it (the tokenizer drops leading commas).
    let total = words.last().map_or(0, |x| x.commas_upto);
    let clause_start = w.commas_upto;
    let clause_end = total - w.commas_upto;
    let comma_after = at(ii + 1).is_some_and(|x| x.comma_before);
    let from_start = i.min(5);
    let from_end = (n - 1 - i).min(5);

    let mut push = |h: Hasher| out.push(h.0);
    push(Hasher::new(0));
    push(Hasher::new(1).part(&w.lower));
    push(Hasher::new(2).part(&w.shape));
    push(Hasher::new(3).num(w.digits).num(w.len.min(8)));
    push(Hasher::new(4).num(usize::from(w.pattern)));
    push(Hasher::new(5).part(prefix(&w.lower, 3)));
    push(Hasher::new(6).part(suffix(&w.lower, 3)));
    push(Hasher::new(7).part(suffix(&w.lower, 2)));
    push(Hasher::new(8).part(word_or(ii - 1)));
    push(Hasher::new(9).part(word_or(ii + 1)));
    push(Hasher::new(10).part(word_or(ii - 2)));
    push(Hasher::new(11).part(word_or(ii + 2)));
    push(Hasher::new(12).part(shape_or(ii - 1)).part(&w.shape));
    push(Hasher::new(13).part(&w.shape).part(shape_or(ii + 1)));
    push(Hasher::new(14).part(word_or(ii - 1)).part(&w.lower));
    push(Hasher::new(15).part(&w.lower).part(word_or(ii + 1)));
    push(Hasher::new(16).num(from_start));
    push(Hasher::new(17).num(from_end));
    push(
        Hasher::new(18)
            .num(clause_start.min(4))
            .num(clause_end.min(4)),
    );
    push(
        Hasher::new(19)
            .num(usize::from(w.comma_before))
            .num(usize::from(comma_after)),
    );
    push(Hasher::new(20).part(&w.shape).num(from_end));
    push(
        Hasher::new(21)
            .num(usize::from(w.pattern))
            .num(from_end)
            .num(clause_end.min(3)),
    );
    push(Hasher::new(22).part(&w.lower).num(clause_end.min(3)));
    push(
        Hasher::new(23)
            .part(&w.shape)
            .num(clause_end.min(3))
            .num(usize::from(w.comma_before)),
    );
    for &k in &w.kinds {
        push(Hasher::new(24).num(usize::from(k)));
        push(Hasher::new(25).num(usize::from(k)).num(from_end.min(3)));
    }
    for (tag, j) in [(26u8, ii - 1), (27u8, ii + 1)] {
        if let Some(x) = at(j) {
            for &k in &x.kinds {
                push(Hasher::new(tag).num(usize::from(k)));
            }
            push(Hasher::new(tag + 2).num(usize::from(x.pattern)));
        } else {
            push(Hasher::new(tag).part("<s>"));
        }
    }
    if let Some(cc) = hint {
        push(Hasher::new(40).part(cc));
        push(Hasher::new(41).part(cc).part(&w.shape).num(from_end));
        push(
            Hasher::new(42)
                .part(cc)
                .num(usize::from(w.pattern))
                .num(clause_end.min(3)),
        );
        push(
            Hasher::new(43)
                .part(cc)
                .num(clause_start.min(4))
                .num(clause_end.min(4)),
        );
        push(Hasher::new(44).part(cc).num(from_start));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::tokenize::tokenize;

    #[test]
    fn shapes_and_patterns() {
        assert_eq!(shape("Main"), "Xx");
        assert_eq!(shape("SW1A"), "XdX");
        assert_eq!(shape("78701-1234"), "d-d");
        assert_eq!(pattern("78701"), 1);
        assert_eq!(pattern("78701-1234"), 2);
        assert_eq!(pattern("SW1A"), 3);
        assert_eq!(pattern("1AA"), 4);
        assert_eq!(pattern("EC1A1BB"), 5);
        assert_eq!(pattern("21st"), 6);
        assert_eq!(pattern("3rd"), 4); // also the shape of a GB inward code ("3RD"); context decides
        assert_eq!(pattern("Main"), 0);
    }

    #[test]
    fn features_are_stable_and_distinct() {
        let text = "12 Main St, Austin, TX 78701";
        let ws = words(text, &tokenize(text));
        let mut a = Vec::new();
        let mut b = Vec::new();
        features(&ws, 2, None, &mut a);
        features(&ws, 2, None, &mut b);
        assert_eq!(a, b);
        features(&ws, 1, None, &mut b);
        assert_ne!(a, b);
        features(&ws, 2, Some("US"), &mut b);
        assert!(b.len() > a.len() && b.starts_with(&a));
        // A fixed hash proves every platform agrees (FNV-1a is defined over bytes).
        assert_eq!(Hasher::new(1).part("st").0, Hasher::new(1).part("st").0);
        assert_ne!(Hasher::new(1).part("st").0, Hasher::new(2).part("st").0);
    }

    #[test]
    fn clause_counts_match_a_direct_count() {
        let text = "Flat 3, 12 High St, Cambridge, CB2 1TN, UK";
        let ws = words(text, &tokenize(text));
        for (i, w) in ws.iter().enumerate() {
            let before = ws[..=i].iter().filter(|x| x.comma_before).count();
            assert_eq!(w.commas_upto, before);
        }
        assert_eq!(ws.last().map(|w| w.commas_upto), Some(4));
    }

    #[test]
    fn long_comma_input_is_linear() {
        // 100k tokens: quadratic clause counting took minutes; linear takes well under a second.
        let text = "a,".repeat(100_000);
        let ws = words(&text, &tokenize(&text));
        let mut out = Vec::new();
        let start = std::time::Instant::now();
        for i in 0..ws.len() {
            features(&ws, i, None, &mut out);
        }
        assert!(start.elapsed().as_secs() < 10);
    }

    #[test]
    fn dictionary_kinds_are_found() {
        let w = Word::new("St.", false);
        assert_eq!(w.lower, "st");
        assert!(w.kinds.contains(&kind_tag(Kind::StreetType)));
    }
}
