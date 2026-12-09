//! Split an address into tokens: runs of characters between whitespace, commas and semicolons.
//! A run made only of dashes ("Mallet - PR") is a separator too, like a space.

/// One token: a byte range of the input, and what separated it from the token before.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Token {
    pub start: usize,
    pub end: usize,
    /// A comma (or semicolon) came before it.
    pub comma_before: bool,
    /// A lone dash came before it, so a value joining it to the token before keeps that dash.
    pub dash_before: bool,
}

fn is_separator(c: char) -> bool {
    c.is_whitespace() || c == ',' || c == ';'
}

/// Hyphen-minus, the Unicode hyphens and dashes, minus sign and full-width hyphen.
fn is_dash(c: char) -> bool {
    matches!(
        c,
        '-' | '\u{2010}'
            ..='\u{2015}'
                | '\u{2212}'
                | '\u{2e3a}'
                | '\u{2e3b}'
                | '\u{fe58}'
                | '\u{fe63}'
                | '\u{ff0d}'
    )
}

/// Tokens in order. Empty or separator-only text gives no tokens.
pub fn tokenize(text: &str) -> Vec<Token> {
    let mut tokens = Vec::new();
    let mut start: Option<usize> = None;
    let (mut comma, mut dash) = (false, false);
    let close = |tokens: &mut Vec<Token>, s: usize, e: usize, comma: &mut bool, dash: &mut bool| {
        if text[s..e].chars().all(is_dash) {
            *dash = !tokens.is_empty();
            return;
        }
        tokens.push(Token {
            start: s,
            end: e,
            comma_before: *comma,
            dash_before: *dash && !*comma,
        });
        *comma = false;
        *dash = false;
    };
    for (i, c) in text.char_indices() {
        if is_separator(c) {
            if let Some(s) = start.take() {
                close(&mut tokens, s, i, &mut comma, &mut dash);
            }
            if c == ',' || c == ';' {
                comma = !tokens.is_empty();
            }
        } else if start.is_none() {
            start = Some(i);
        }
    }
    if let Some(s) = start {
        close(&mut tokens, s, text.len(), &mut comma, &mut dash);
    }
    tokens
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(text: &str) -> Vec<(&str, bool)> {
        tokenize(text)
            .iter()
            .map(|t| (&text[t.start..t.end], t.comma_before))
            .collect()
    }

    #[test]
    fn splits_on_spaces_and_commas() {
        assert_eq!(
            words("12 Main St,Austin, TX"),
            vec![
                ("12", false),
                ("Main", false),
                ("St", false),
                ("Austin", true),
                ("TX", true)
            ]
        );
    }

    #[test]
    fn empty_and_separator_only_inputs() {
        assert!(tokenize("").is_empty());
        assert!(tokenize(" ,, ; \t").is_empty());
        assert_eq!(words(", 5"), vec![("5", false)]);
    }

    #[test]
    fn multibyte_text_keeps_char_boundaries() {
        assert_eq!(
            words("Straße 5, Köln"),
            vec![("Straße", false), ("5", false), ("Köln", true)]
        );
    }

    fn dashes(text: &str) -> Vec<(&str, bool, bool)> {
        tokenize(text)
            .iter()
            .map(|t| (&text[t.start..t.end], t.comma_before, t.dash_before))
            .collect()
    }

    #[test]
    fn a_lone_dash_separates_like_a_space() {
        assert_eq!(
            dashes("Mallet - PR, 84570-000"),
            vec![
                ("Mallet", false, false),
                ("PR", false, true),
                ("84570-000", true, false)
            ]
        );
        assert_eq!(
            dashes("25 \u{2013} 27 High St"),
            vec![
                ("25", false, false),
                ("27", false, true),
                ("High", false, false),
                ("St", false, false)
            ]
        );
        assert_eq!(dashes("Rua \u{2014}\u{2014} X")[1], ("X", false, true));
        for dash in [
            "\u{2010}", "\u{2012}", "\u{2015}", "\u{2212}", "\u{2e3a}", "\u{fe58}", "\u{fe63}",
            "\u{ff0d}",
        ] {
            assert_eq!(
                dashes(&format!("A {dash} B"))[1],
                ("B", false, true),
                "{dash}"
            );
        }
    }

    #[test]
    fn dashes_inside_words_and_at_the_edges() {
        assert_eq!(
            words("500-se - Centro"),
            vec![("500-se", false), ("Centro", false)]
        );
        assert_eq!(words("- Mallet -"), vec![("Mallet", false)]);
        assert!(!tokenize("- Mallet")[0].dash_before);
        assert!(tokenize("-").is_empty());
        assert_eq!(dashes("Mallet -, PR")[1], ("PR", true, false));
    }
}
