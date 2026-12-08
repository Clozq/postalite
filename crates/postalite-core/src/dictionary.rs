//! Abbreviation dictionaries, bundled into the library so every binding (including WASM) has them.

use crate::clean::clean;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

/// What a dictionary entry names. Order here is the tie-break priority between meanings.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Kind {
    StreetType,
    LevelNumbered,
    LevelStandalone,
    UnitNumbered,
    UnitStandalone,
    PostOffice,
    Building,
    Directional,
    PersonalTitle,
    Toponym,
    Synonym,
    Qualifier,
}

impl Kind {
    /// Where a meaning usually sits: street types and regions follow a word ("main st",
    /// "springfield il"); titles come first or after a number ("123 st marks"); units, levels,
    /// buildings, post office boxes and directions fit anywhere ("flat 3, 12 high st", "ave nw").
    pub fn position(self) -> Position {
        match self {
            Kind::StreetType | Kind::Toponym | Kind::Synonym | Kind::Qualifier => {
                Position::AfterWord
            }
            Kind::PersonalTitle => Position::Leading,
            _ => Position::Anywhere,
        }
    }

    /// Units, levels and post office boxes: words after which a letter is a unit label ("apt n").
    pub fn unit_like(self) -> bool {
        matches!(
            self,
            Kind::UnitNumbered
                | Kind::UnitStandalone
                | Kind::LevelNumbered
                | Kind::LevelStandalone
                | Kind::PostOffice
        )
    }
}

/// Where a kind of meaning usually sits in an address.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Position {
    AfterWord,
    Leading,
    Anywhere,
}

/// One meaning of a phrase: its full form and what kind of thing it names.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Meaning {
    pub canonical: String,
    pub kind: Kind,
}

/// A language's dictionaries as a phrase table.
#[derive(Debug, Default)]
pub struct Dictionary {
    /// Phrase (cleaned tokens joined by one space) → its meanings, in file order.
    phrases: HashMap<String, Vec<Meaning>>,
    /// Every full form, so text that is already spelled out is left alone.
    canonicals: HashSet<String>,
    /// Phrases libpostal marks as ambiguous: they keep their original spelling as a variant.
    ambiguous: HashSet<String>,
    /// Longest phrase in tokens, to bound phrase matching.
    max_tokens: usize,
}

impl Dictionary {
    fn add_file(&mut self, kind: Kind, text: &str) {
        for line in text
            .lines()
            .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
        {
            let mut fields = line
                .split('|')
                .map(|f| clean(f, true))
                .filter(|f| !f.is_empty());
            let Some(canonical) = fields.next() else {
                continue;
            };
            self.canonicals.insert(canonical.clone());
            let meaning = Meaning {
                canonical: canonical.clone(),
                kind,
            };
            for phrase in std::iter::once(canonical).chain(fields) {
                self.max_tokens = self.max_tokens.max(phrase.split(' ').count());
                let meanings = self.phrases.entry(phrase).or_default();
                if !meanings.contains(&meaning) {
                    meanings.push(meaning.clone());
                }
            }
        }
    }

    fn add_ambiguous(&mut self, text: &str) {
        let lines = text.lines().filter(|l| !l.starts_with('#'));
        self.ambiguous
            .extend(lines.map(|l| clean(l, true)).filter(|l| !l.is_empty()));
    }

    /// Meanings of a phrase, if it is in the dictionary.
    pub fn meanings(&self, phrase: &str) -> Option<&[Meaning]> {
        self.phrases.get(phrase).map(Vec::as_slice)
    }

    /// True if the phrase is already a full form.
    pub fn is_canonical(&self, phrase: &str) -> bool {
        self.canonicals.contains(phrase)
    }

    /// True if libpostal marks the phrase as ambiguous.
    pub fn is_ambiguous(&self, phrase: &str) -> bool {
        self.ambiguous.contains(phrase)
    }

    /// Longest phrase length, in tokens.
    pub fn max_tokens(&self) -> usize {
        self.max_tokens
    }
}

macro_rules! dict_file {
    ($name:literal) => {
        include_str!(concat!("../data/dictionaries/en/", $name, ".txt"))
    };
}

/// The English dictionaries, parsed once on first use.
pub fn english() -> &'static Dictionary {
    static EN: OnceLock<Dictionary> = OnceLock::new();
    EN.get_or_init(|| {
        let mut d = Dictionary::default();
        let files = [
            (Kind::StreetType, dict_file!("street_types")),
            (Kind::UnitNumbered, dict_file!("unit_types_numbered")),
            (Kind::UnitStandalone, dict_file!("unit_types_standalone")),
            (Kind::LevelNumbered, dict_file!("level_types_numbered")),
            (Kind::LevelStandalone, dict_file!("level_types_standalone")),
            (Kind::PostOffice, dict_file!("post_office")),
            (Kind::Building, dict_file!("building_types")),
            (Kind::Directional, dict_file!("directionals")),
            (Kind::PersonalTitle, dict_file!("personal_titles")),
            (Kind::Toponym, dict_file!("toponyms")),
            (Kind::Synonym, dict_file!("synonyms")),
            (Kind::Qualifier, dict_file!("qualifiers")),
        ];
        for (kind, text) in files {
            d.add_file(kind, text);
        }
        d.add_ambiguous(dict_file!("ambiguous_expansions"));
        d
    })
}

/// The dictionary for a language code, if bundled.
pub fn for_language(code: &str) -> Option<&'static Dictionary> {
    match code {
        "en" => Some(english()),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn english_loads_and_knows_common_aliases() {
        let d = english();
        let st = d.meanings("st").expect("st is an alias");
        assert!(st
            .iter()
            .any(|m| m.canonical == "street" && m.kind == Kind::StreetType));
        assert!(st
            .iter()
            .any(|m| m.canonical == "saint" && m.kind == Kind::PersonalTitle));
        assert!(d.is_canonical("street"));
        assert!(d.is_ambiguous("apt"));
        assert!(d.meanings("po box").is_some());
        assert!(d.max_tokens() >= 3);
        assert!(for_language("xx").is_none());
    }
}
