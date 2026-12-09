//! Split an address into tokens: runs of characters between whitespace, commas and semicolons.

/// One token: a byte range of the input, and whether a comma (or semicolon) came before it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Token {
    pub start: usize,
    pub end: usize,
    pub comma_before: bool,
}

fn is_separator(c: char) -> bool {
    c.is_whitespace() || c == ',' || c == ';'
}

/// Tokens in order. Empty or separator-only text gives no tokens.
pub fn tokenize(text: &str) -> Vec<Token> {
    let mut tokens = Vec::new();
    let mut start: Option<usize> = None;
    let mut comma = false;
    for (i, c) in text.char_indices() {
        if is_separator(c) {
            if let Some(s) = start.take() {
                tokens.push(Token {
                    start: s,
                    end: i,
                    comma_before: comma,
                });
                comma = false;
            }
            if c == ',' || c == ';' {
                comma = !tokens.is_empty();
            }
        } else if start.is_none() {
            start = Some(i);
        }
    }
    if let Some(s) = start {
        tokens.push(Token {
            start: s,
            end: text.len(),
            comma_before: comma,
        });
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
}
