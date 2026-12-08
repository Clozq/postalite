//! Text cleaning shared by every feature: Unicode form, case, accents and punctuation.

use unicode_normalization::char::is_combining_mark;
use unicode_normalization::UnicodeNormalization;

/// Clean `text` for matching: NFKC, lowercase, optional accent stripping, punctuation rules,
/// collapsed whitespace. Never fails; returns an empty string for input with nothing left.
pub fn clean(text: &str, strip_accents: bool) -> String {
    let lowered: String = text.nfkc().collect::<String>().to_lowercase();
    let folded = if strip_accents {
        fold_accents(&lowered)
    } else {
        lowered
    };
    let chars: Vec<char> = folded.chars().collect();
    let mut out = String::with_capacity(folded.len());
    for (i, &c) in chars.iter().enumerate() {
        let prev = i.checked_sub(1).and_then(|j| chars.get(j)).copied();
        let next = chars.get(i + 1).copied();
        match c {
            '\'' | '\u{2019}' | '\u{2018}' | '`' => {}
            '.' => out.push_str(period(&chars, i, prev, next)),
            '#' => out.push(' '),
            '-' => {
                if prev.is_some_and(|p| p.is_ascii_digit())
                    && next.is_some_and(|n| n.is_ascii_digit())
                {
                    out.push('-');
                } else {
                    out.push(' ');
                }
            }
            '&' => out.push_str(" & "),
            c if c.is_alphanumeric() => out.push(c),
            _ => out.push(' '),
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// A period stays inside numbers ("1.5"), joins acronyms ("p.o." → "po": the letter after it is
/// itself followed by a period), separates words otherwise ("s.main" → "s main", "st.mary" →
/// "st mary"), and is dropped at the end of a word ("st." → "st").
fn period(chars: &[char], i: usize, prev: Option<char>, next: Option<char>) -> &'static str {
    if prev.is_some_and(|p| p.is_ascii_digit()) && next.is_some_and(|n| n.is_ascii_digit()) {
        return ".";
    }
    let acronym = chars.get(i + 2) == Some(&'.');
    if next.is_some_and(|n| n.is_alphanumeric()) && !acronym {
        " "
    } else {
        ""
    }
}

/// Strip accents to ASCII where Unicode decomposition can't: ß, æ, œ, ø, ł, đ, ð, þ, ı.
fn fold_accents(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        match c {
            'ß' => out.push_str("ss"),
            'æ' => out.push_str("ae"),
            'œ' => out.push_str("oe"),
            'ø' => out.push('o'),
            'ł' => out.push('l'),
            'đ' | 'ð' => out.push('d'),
            'þ' => out.push_str("th"),
            'ı' => out.push('i'),
            _ => out.extend(c.to_string().nfkd().filter(|d| !is_combining_mark(*d))),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::clean;

    #[test]
    fn cases() {
        let cases = [
            ("", ""),
            ("  ,.;  ", ""),
            ("St. Mary's Rd.", "st marys rd"),
            ("P.O. Box 12", "po box 12"),
            ("St.Mary St", "st mary st"),
            ("S.Main St", "s main st"),
            ("P.O.Box 7", "po box 7"),
            ("Apt#4", "apt 4"),
            ("Apt #4", "apt 4"),
            ("Champs-Élysées", "champs elysees"),
            ("Straße 5", "strasse 5"),
            ("12-14 High St", "12-14 high st"),
            ("Flat 2/3, Øster Allé", "flat 2 3 oster alle"),
            ("Smith & Sons", "smith & sons"),
            ("1.5 Mile Rd", "1.5 mile rd"),
            ("１２３ Ｍａｉｎ", "123 main"),
            ("📦 221B", "221b"),
        ];
        for (input, want) in cases {
            assert_eq!(clean(input, true), want, "input {input:?}");
        }
    }

    #[test]
    fn accents_can_be_kept() {
        assert_eq!(clean("Champs-Élysées", false), "champs élysées");
    }
}
