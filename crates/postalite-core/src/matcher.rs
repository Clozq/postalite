//! `match_addresses` and `dedupe`: are two addresses the same place?
//!
//! Both addresses are parsed, each component is normalized (dictionary expansion for streets and
//! house names, designators dropped from units, light cleaning for the rest), and the components
//! are compared one by one. A house number, unit or PO box that differs, or a clearly different
//! street, is decisive: the verdict is `Different`. Otherwise agreeing and differing components add up to a score, and the verdict
//! is `Same`, `Different` or `Unsure`.

use crate::clean::clean;
use crate::expand::{expand_address, ExpandOptions};
use crate::parser::{parse_address, ParseOptions};
use std::collections::HashMap;

/// The verdict on a pair of addresses.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Verdict {
    Same,
    Different,
    Unsure,
}

impl Verdict {
    /// `"same"`, `"different"` or `"unsure"`.
    pub fn as_str(self) -> &'static str {
        match self {
            Verdict::Same => "same",
            Verdict::Different => "different",
            Verdict::Unsure => "unsure",
        }
    }
}

/// How one component compared.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    /// Equal after normalization.
    Agree,
    /// Close (a typo, a missing word, a nearby postcode); weaker agreement.
    Similar,
    /// Present on both sides and different.
    Differ,
    /// Present on one side only.
    OneSided,
}

impl Outcome {
    /// `"agree"`, `"similar"`, `"differ"` or `"one_sided"`.
    pub fn as_str(self) -> &'static str {
        match self {
            Outcome::Agree => "agree",
            Outcome::Similar => "similar",
            Outcome::Differ => "differ",
            Outcome::OneSided => "one_sided",
        }
    }
}

/// One line of the explanation: a component, how it compared, and the two normalized values
/// (empty when that side has none).
#[derive(Clone, Debug, PartialEq)]
pub struct Reason {
    pub component: String,
    pub outcome: Outcome,
    pub left: String,
    pub right: String,
}

/// The answer for one pair.
#[derive(Clone, Debug, PartialEq)]
pub struct MatchResult {
    pub verdict: Verdict,
    /// 0 (certainly different) to 1 (certainly the same).
    pub score: f32,
    pub reasons: Vec<Reason>,
}

/// Options for [`match_addresses`] and [`dedupe`].
#[derive(Clone, Debug)]
pub struct MatchOptions {
    /// Country hint for the parser (ISO code, any case), as in [`ParseOptions`].
    pub country: Option<String>,
    /// A score at or above this, with the street and the place agreeing, is `Same`.
    pub same_threshold: f32,
    /// A score below this is `Different`.
    pub different_threshold: f32,
}

impl Default for MatchOptions {
    fn default() -> Self {
        Self {
            country: None,
            same_threshold: DEFAULT_SAME_THRESHOLD,
            different_threshold: DEFAULT_DIFFERENT_THRESHOLD,
        }
    }
}

/// Default thresholds. bench/match_report.py sweeps 0.50-1.00 on the pair set's dev half and
/// reports the lowest reaching precision 0.99; the structural rules (decisive components, street
/// and place agreeing, nothing decisive on one side only) do the work, so precision is flat
/// across that range and the default keeps a margin above it.
pub const DEFAULT_SAME_THRESHOLD: f32 = 0.70;
pub const DEFAULT_DIFFERENT_THRESHOLD: f32 = 0.5;

/// A parsed address with its components normalized for comparison.
#[derive(Clone, Debug, Default)]
pub struct Normalized {
    /// One normalized value per label; roads and house names may have several expansions.
    parts: HashMap<String, Vec<String>>,
}

/// Components compared, with their weight in the score.
const WEIGHTS: [(&str, f32); 9] = [
    ("house_number", 3.0),
    ("road", 3.0),
    ("unit", 2.0),
    ("po_box", 3.0),
    ("house", 1.0),
    ("postcode", 2.0),
    ("suburb", 0.5),
    ("city", 1.5),
    ("state", 0.5),
];
/// A difference in one of these means two different places, whatever else agrees.
const DECISIVE: [&str; 3] = ["house_number", "unit", "po_box"];
/// Components whose clear difference (not a typo or a missing word) is also decisive: the same
/// number on another street is another place.
const DECISIVE_WHEN_CLEAR: [&str; 1] = ["road"];
/// Expansions kept per road or house name.
const MAX_EXPANSIONS: usize = 4;
/// Blocks larger than this are keys too common to tell anything; their pairs are skipped.
const MAX_BLOCK: usize = 200;

fn compact(text: &str) -> String {
    clean(text, true)
        .chars()
        .filter(|c| c.is_alphanumeric())
        .collect()
}

/// Drops unit designators and spaces: "Apt 4B" and "#4b" both become "4b".
fn unit_value(text: &str) -> String {
    const WORDS: [&str; 18] = [
        "apt",
        "apartment",
        "unit",
        "ste",
        "suite",
        "flat",
        "fl",
        "floor",
        "rm",
        "room",
        "bldg",
        "building",
        "no",
        "number",
        "apto",
        "sala",
        "u",
        "appartement",
    ];
    clean(text, true)
        .split(' ')
        .filter(|w| !WORDS.contains(w))
        .collect::<Vec<_>>()
        .join("")
}

/// A house number's parts: digit or letter runs split at "/", "-" or a space, with a letters-only
/// part joined to the one before ("12 A" is "12a"). "3/45" is ["3", "45"], never "345";
/// "12 1/2" is ["12", "1", "2"], never "1212".
fn number_parts(text: &str) -> Vec<String> {
    let mut parts: Vec<String> = Vec::new();
    for part in clean(text, true).split([' ', '-']) {
        let part: String = part.chars().filter(|c| c.is_alphanumeric()).collect();
        if part.is_empty() {
            continue;
        }
        match parts.last_mut() {
            Some(last) if part.chars().all(char::is_alphabetic) => last.push_str(&part),
            _ => parts.push(part),
        }
    }
    parts
}

/// A house number written as unit and number ("3/45", "5-120": unit 3 at 45, unit 5 at 120, as
/// in Australia and Canada), split so it agrees with "Unit 3, 45". Only two digit-led parts
/// joined by "/" or "-" count.
fn unit_and_number(text: &str) -> Option<(String, String)> {
    let parts = number_parts(text);
    let digit_led = |p: &String| p.chars().next().is_some_and(|c| c.is_ascii_digit());
    let joined = text.contains('/') || text.contains('-');
    match parts.as_slice() {
        [unit, number] if joined && digit_led(unit) && digit_led(number) => {
            Some((unit.clone(), number.clone()))
        }
        _ => None,
    }
}

fn digits(text: &str) -> String {
    text.chars().filter(char::is_ascii_digit).collect()
}

/// Region names to the codes people also write, so "Texas" and "TX" agree (US, CA, AU, BR).
fn region_code(state: &str) -> String {
    const REGIONS: [(&str, &str); 96] = [
        ("alabama", "al"),
        ("alaska", "ak"),
        ("arizona", "az"),
        ("arkansas", "ar"),
        ("california", "ca"),
        ("colorado", "co"),
        ("connecticut", "ct"),
        ("delaware", "de"),
        ("district of columbia", "dc"),
        ("florida", "fl"),
        ("georgia", "ga"),
        ("hawaii", "hi"),
        ("idaho", "id"),
        ("illinois", "il"),
        ("indiana", "in"),
        ("iowa", "ia"),
        ("kansas", "ks"),
        ("kentucky", "ky"),
        ("louisiana", "la"),
        ("maine", "me"),
        ("maryland", "md"),
        ("massachusetts", "ma"),
        ("michigan", "mi"),
        ("minnesota", "mn"),
        ("mississippi", "ms"),
        ("missouri", "mo"),
        ("montana", "mt"),
        ("nebraska", "ne"),
        ("nevada", "nv"),
        ("new hampshire", "nh"),
        ("new jersey", "nj"),
        ("new mexico", "nm"),
        ("new york", "ny"),
        ("north carolina", "nc"),
        ("north dakota", "nd"),
        ("ohio", "oh"),
        ("oklahoma", "ok"),
        ("oregon", "or"),
        ("pennsylvania", "pa"),
        ("rhode island", "ri"),
        ("south carolina", "sc"),
        ("south dakota", "sd"),
        ("tennessee", "tn"),
        ("texas", "tx"),
        ("utah", "ut"),
        ("vermont", "vt"),
        ("virginia", "va"),
        ("washington", "wa"),
        ("west virginia", "wv"),
        ("wisconsin", "wi"),
        ("wyoming", "wy"),
        ("puerto rico", "pr"),
        ("alberta", "ab"),
        ("british columbia", "bc"),
        ("manitoba", "mb"),
        ("new brunswick", "nb"),
        ("newfoundland and labrador", "nl"),
        ("nova scotia", "ns"),
        ("ontario", "on"),
        ("prince edward island", "pe"),
        ("quebec", "qc"),
        ("saskatchewan", "sk"),
        ("northwest territories", "nt"),
        ("nunavut", "nu"),
        ("yukon", "yt"),
        ("new south wales", "nsw"),
        ("victoria", "vic"),
        ("queensland", "qld"),
        ("western australia", "wa"),
        ("south australia", "sa"),
        ("tasmania", "tas"),
        ("australian capital territory", "act"),
        ("northern territory", "nt"),
        ("acre", "ac"),
        ("alagoas", "al"),
        ("amapa", "ap"),
        ("amazonas", "am"),
        ("bahia", "ba"),
        ("ceara", "ce"),
        ("distrito federal", "df"),
        ("espirito santo", "es"),
        ("goias", "go"),
        ("maranhao", "ma"),
        ("mato grosso", "mt"),
        ("mato grosso do sul", "ms"),
        ("minas gerais", "mg"),
        ("para", "pa"),
        ("paraiba", "pb"),
        ("parana", "pr"),
        ("pernambuco", "pe"),
        ("piaui", "pi"),
        ("rio de janeiro", "rj"),
        ("rio grande do norte", "rn"),
        ("rio grande do sul", "rs"),
        ("sao paulo", "sp"),
        ("santa catarina", "sc"),
    ];
    REGIONS
        .iter()
        .find(|(name, _)| *name == state)
        .map_or_else(|| state.to_string(), |(_, code)| (*code).to_string())
}

/// True when the two names differ only by two neighbouring letters swapped in one word of five or
/// more letters ("Fayston" / "Faytson"): the commonest slip, and one that rarely spells another
/// real name. A changed letter ("Hill" / "Mill", "Clinton" / "Clifton") can be another place.
fn swapped_letters(a: &[String], b: &[String]) -> bool {
    fn one_swap(x: &str, y: &str) -> bool {
        let (x, y): (Vec<char>, Vec<char>) = (x.chars().collect(), y.chars().collect());
        if x.len() != y.len() || x.len() < 5 {
            return false;
        }
        let diff: Vec<usize> = (0..x.len()).filter(|&i| x[i] != y[i]).collect();
        diff.len() == 2
            && diff[1] == diff[0] + 1
            && x[diff[0]] == y[diff[1]]
            && x[diff[1]] == y[diff[0]]
    }
    a.iter().any(|x| {
        b.iter().any(|y| {
            let (wx, wy): (Vec<&str>, Vec<&str>) = (x.split(' ').collect(), y.split(' ').collect());
            wx.len() == wy.len() && {
                let differing: Vec<usize> = (0..wx.len()).filter(|&i| wx[i] != wy[i]).collect();
                differing.len() == 1 && one_swap(wx[differing[0]], wy[differing[0]])
            }
        })
    })
}

/// The compass word a name word stands for, if any ("n", "north", "nord", "süd" ...).
fn direction(word: &str) -> Option<&'static str> {
    Some(match word {
        "n" | "north" | "nord" | "norte" => "n",
        "s" | "south" | "sud" | "süd" => "s",
        "e" | "east" | "est" | "ost" | "este" => "e",
        "w" | "west" | "ouest" | "oeste" => "w",
        "ne" | "northeast" => "ne",
        "nw" | "northwest" => "nw",
        "se" | "southeast" => "se",
        "sw" | "southwest" => "sw",
        _ => return None,
    })
}

/// True when two names are the same apart from compass words (allowing a typo in the rest), and
/// both have compass words that differ: "North Main Street" and "South Main Street", "South
/// Brunswick" and "North Brunswick" are different places. Every expansion is tried, since "SE"
/// is also "suite".
fn directions_differ(a: &[String], b: &[String]) -> bool {
    fn split(t: &str) -> (Vec<&'static str>, String) {
        let (mut dirs, mut rest) = (Vec::new(), Vec::new());
        for w in t.split(' ') {
            match direction(w) {
                Some(d) => dirs.push(d),
                None => rest.push(w),
            }
        }
        (dirs, rest.join(" "))
    }
    a.iter().any(|x| {
        b.iter().any(|y| {
            let ((da, ra), (db, rb)) = (split(x), split(y));
            !da.is_empty() && !db.is_empty() && da != db && similarity(&ra, &rb) >= 0.85
        })
    })
}

/// English ordinal words as numbers, so "Fifth Ave" and "5th Ave" agree.
fn ordinals_as_numbers(text: &str) -> String {
    const ORDINALS: [(&str, &str); 20] = [
        ("first", "1st"),
        ("second", "2nd"),
        ("third", "3rd"),
        ("fourth", "4th"),
        ("fifth", "5th"),
        ("sixth", "6th"),
        ("seventh", "7th"),
        ("eighth", "8th"),
        ("ninth", "9th"),
        ("tenth", "10th"),
        ("eleventh", "11th"),
        ("twelfth", "12th"),
        ("thirteenth", "13th"),
        ("fourteenth", "14th"),
        ("fifteenth", "15th"),
        ("sixteenth", "16th"),
        ("seventeenth", "17th"),
        ("eighteenth", "18th"),
        ("nineteenth", "19th"),
        ("twentieth", "20th"),
    ];
    clean(text, true)
        .split(' ')
        .map(|w| {
            ORDINALS
                .iter()
                .find(|(word, _)| *word == w)
                .map_or(w, |(_, n)| *n)
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn normalize(label: &str, value: &str) -> Vec<String> {
    let one = |s: String| if s.is_empty() { Vec::new() } else { vec![s] };
    match label {
        "road" | "house" => {
            let options = ExpandOptions {
                max: MAX_EXPANSIONS,
                ..ExpandOptions::default()
            };
            expand_address(&ordinals_as_numbers(value), &options)
        }
        "unit" => one(unit_value(value)),
        "po_box" => one(digits(value)),
        "postcode" => {
            let c = compact(value);
            // A ZIP+4 is the same place as its ZIP.
            if c.len() == 9 && c.chars().all(|ch| ch.is_ascii_digit()) {
                one(c[..5].to_string())
            } else {
                one(c)
            }
        }
        "house_number" => one(number_parts(value).join("/")),
        "state" => one(region_code(&clean(value, true))),
        _ => one(clean(value, true)),
    }
}

impl Normalized {
    /// Parses `text` (with an optional country hint) and normalizes each component.
    pub fn new(text: &str, country: Option<&str>) -> Normalized {
        let options = ParseOptions {
            language: None,
            country: country.map(str::to_string),
        };
        // A repeated label ("Aldea, Alameda Frieira": two road parts) is joined in order, so no
        // part is dropped from the comparison.
        let mut raw: Vec<(String, String)> = Vec::new();
        for (value, label) in parse_address(text, &options) {
            match raw.iter_mut().find(|(l, _)| *l == label) {
                Some((_, joined)) => {
                    joined.push(' ');
                    joined.push_str(&value);
                }
                None => raw.push((label, value)),
            }
        }
        // "3/45" with no unit given is unit 3 at number 45.
        let has_unit = raw.iter().any(|(l, _)| l == "unit");
        if !has_unit {
            let split = raw
                .iter()
                .find(|(l, _)| l == "house_number")
                .and_then(|(_, v)| unit_and_number(v));
            if let Some((unit, number)) = split {
                raw.retain(|(l, _)| l != "house_number");
                raw.push(("house_number".to_string(), number));
                raw.push(("unit".to_string(), unit));
            }
        }
        let mut parts: HashMap<String, Vec<String>> = HashMap::new();
        for (label, value) in raw {
            let norm = normalize(&label, &value);
            if !norm.is_empty() {
                parts.insert(label, norm);
            }
        }
        Normalized { parts }
    }

    /// The best normalized value of `label`, if the address has one.
    pub fn get(&self, label: &str) -> Option<&str> {
        self.parts
            .get(label)
            .and_then(|v| v.first())
            .map(String::as_str)
    }

    fn all(&self, label: &str) -> &[String] {
        self.parts.get(label).map_or(&[], Vec::as_slice)
    }

    fn is_empty(&self) -> bool {
        self.parts.is_empty()
    }

    /// Keys a matching address shares with this one, for blocking in `dedupe`.
    fn blocking_keys(&self) -> Vec<String> {
        let number = self
            .get("house_number")
            .or(self.get("po_box"))
            .unwrap_or("");
        let mut keys = Vec::new();
        if let Some(pc) = self.get("postcode") {
            keys.push(format!("p|{pc}|{number}"));
        }
        if let Some(city) = self.get("city") {
            keys.push(format!("c|{city}|{number}"));
        }
        if let Some(word) = self
            .get("road")
            .and_then(|r| r.split(' ').max_by_key(|w| w.len()))
        {
            keys.push(format!("r|{word}|{number}"));
        }
        keys
    }
}

/// Similarity of two strings in [0, 1]: 1 - edit distance / longer length, where swapping two
/// neighbouring characters counts as one edit (the commonest typo).
fn similarity(a: &str, b: &str) -> f32 {
    let a: Vec<char> = a.chars().collect();
    let b: Vec<char> = b.chars().collect();
    let longest = a.len().max(b.len());
    if longest == 0 {
        return 1.0;
    }
    // Optimal string alignment distance, three rolling rows.
    let mut before: Vec<usize> = vec![0; b.len() + 1];
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    let mut cur = vec![0; b.len() + 1];
    for i in 1..=a.len() {
        cur[0] = i;
        for j in 1..=b.len() {
            let cost = usize::from(a[i - 1] != b[j - 1]);
            let mut d = (prev[j] + 1).min(cur[j - 1] + 1).min(prev[j - 1] + cost);
            if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
                d = d.min(before[j - 2] + 1);
            }
            cur[j] = d;
        }
        std::mem::swap(&mut before, &mut prev);
        std::mem::swap(&mut prev, &mut cur);
    }
    1.0 - prev[b.len()] as f32 / longest as f32
}

/// The best similarity between any expansion of `a` and any of `b`, spaces ignored.
fn best_similarity(a: &[String], b: &[String]) -> f32 {
    let mut best = 0f32;
    for x in a {
        for y in b {
            best = best.max(similarity(&x.replace(' ', ""), &y.replace(' ', "")));
        }
    }
    best
}

/// True when every word of the shorter value appears in the longer ("main" in "main street").
fn words_contained(a: &str, b: &str) -> bool {
    let (a, b): (Vec<&str>, Vec<&str>) = (a.split(' ').collect(), b.split(' ').collect());
    let (short, long) = if a.len() <= b.len() { (a, b) } else { (b, a) };
    short.len() < long.len() && short.iter().all(|w| long.contains(w))
}

fn compare(label: &str, a: &[String], b: &[String]) -> Outcome {
    if a.iter().any(|x| b.contains(x)) {
        return Outcome::Agree;
    }
    if DECISIVE.contains(&label) {
        return Outcome::Differ;
    }
    if directions_differ(a, b) {
        return Outcome::Differ;
    }
    let (x, y) = (&a[0], &b[0]);
    match label {
        // A street or house name may lose a word ("Main" for "Main Street").
        "road" | "house" => {
            if digits(x) == digits(y) && (best_similarity(a, b) >= 0.85 || words_contained(x, y)) {
                Outcome::Similar
            } else {
                Outcome::Differ
            }
        }
        // A place name may have a typo, but "York" is not "New York".
        "city" | "suburb" if best_similarity(a, b) >= 0.85 => Outcome::Similar,
        // Postcodes one character apart are different places ("10001", "90001").
        _ => Outcome::Differ,
    }
}

/// True when two differing streets are plainly different streets, not a typo: the numbers in
/// their names differ ("Route 22", "Route 23"), or they share little.
fn clearly_different(a: &[String], b: &[String]) -> bool {
    let (x, y) = (&a[0], &b[0]);
    digits(x) != digits(y)
        || directions_differ(a, b)
        || (best_similarity(a, b) < 0.6 && !words_contained(x, y))
}

/// Compares two normalized addresses.
pub fn match_normalized(a: &Normalized, b: &Normalized, options: &MatchOptions) -> MatchResult {
    let mut reasons = Vec::new();
    let (mut gained, mut possible) = (0f32, 0f32);
    let mut decisive_differ = false;
    let mut one_sided_blocks_same = false;
    let mut place_differs = 0;
    let mut street_agrees = false;
    let mut place_agrees = false;
    let mut name_inexact = false;
    // With no house number, a house name ("Rose Cottage") is what tells two homes apart.
    let numbered = !a.all("house_number").is_empty() || !b.all("house_number").is_empty();
    let mut house_conflict = false;
    for (label, weight) in WEIGHTS {
        let (xa, xb) = (a.all(label), b.all(label));
        let outcome = match (xa.is_empty(), xb.is_empty()) {
            (false, false) => compare(label, xa, xb),
            (true, true) => continue,
            _ => Outcome::OneSided,
        };
        match outcome {
            Outcome::Agree => {
                gained += weight;
                possible += weight;
            }
            Outcome::Similar => {
                gained += weight * 0.7;
                possible += weight;
            }
            Outcome::Differ => possible += weight,
            Outcome::OneSided => possible += weight * 0.3,
        }
        let agrees = matches!(outcome, Outcome::Agree | Outcome::Similar);
        decisive_differ |= outcome == Outcome::Differ
            && (DECISIVE.contains(&label)
                || (DECISIVE_WHEN_CLEAR.contains(&label) && clearly_different(xa, xb)));
        // A unit, house number or PO box on one side only: a building and a flat, a street and a
        // house on it. Never `Same`.
        one_sided_blocks_same |= outcome == Outcome::OneSided && DECISIVE.contains(&label);
        // Two house names, or a house name and none: with no number, two homes on one street (or
        // a home and the street), decisive when the names differ; beside a number, never `same`.
        if label == "house" {
            let unnumbered = !numbered;
            decisive_differ |= outcome == Outcome::Differ && unnumbered;
            one_sided_blocks_same |= outcome == Outcome::OneSided && unnumbered;
            house_conflict |= outcome == Outcome::Differ;
        }
        // A street or place name that is only close ("Hill St" / "Mill St", "Via Costa" / "Via
        // Paolo Costa", "Clinton" / "Clifton", "N Main St" / "Main St") may be a typo or another
        // place: it scores, but never makes `same`. Two swapped letters are taken as a typo.
        name_inexact |= outcome == Outcome::Similar && !swapped_letters(xa, xb);
        street_agrees |= agrees && matches!(label, "road" | "po_box" | "house");
        place_agrees |= agrees && matches!(label, "postcode" | "city");
        if outcome == Outcome::Differ && matches!(label, "postcode" | "city" | "state") {
            place_differs += 1;
        }
        reasons.push(Reason {
            component: label.to_string(),
            outcome,
            left: a.get(label).unwrap_or("").to_string(),
            right: b.get(label).unwrap_or("").to_string(),
        });
    }
    let score = if possible > 0.0 {
        gained / possible
    } else {
        0.0
    };
    // Two place components that differ (postcode and city, city and state...) are two places.
    let decisive_differ = decisive_differ || place_differs >= 2;
    let verdict = if decisive_differ {
        Verdict::Different
    } else if score >= options.same_threshold
        && street_agrees
        && place_agrees
        && place_differs == 0
        && !one_sided_blocks_same
        && !name_inexact
        && !house_conflict
    {
        Verdict::Same
    } else if score < options.different_threshold {
        Verdict::Different
    } else {
        Verdict::Unsure
    };
    let score = if decisive_differ {
        score.min(0.3)
    } else {
        score
    };
    MatchResult {
        verdict,
        score,
        reasons,
    }
}

/// Are `a` and `b` the same place? Empty or unparseable input gives `Unsure` with score 0.
pub fn match_addresses(a: &str, b: &str, options: &MatchOptions) -> MatchResult {
    let country = options.country.as_deref();
    let (na, nb) = (Normalized::new(a, country), Normalized::new(b, country));
    if na.is_empty() || nb.is_empty() {
        return MatchResult {
            verdict: Verdict::Unsure,
            score: 0.0,
            reasons: Vec::new(),
        };
    }
    match_normalized(&na, &nb, options)
}

fn find(parent: &mut [usize], mut i: usize) -> usize {
    while parent[i] != i {
        parent[i] = parent[parent[i]];
        i = parent[i];
    }
    i
}

/// Groups addresses that are the same place. Returns clusters of input positions (each sorted,
/// clusters ordered by their first position); every input appears in exactly one cluster. Only
/// addresses sharing a blocking key (postcode, city or a street word, with the house number) are
/// compared.
pub fn dedupe<S: AsRef<str>>(addresses: &[S], options: &MatchOptions) -> Vec<Vec<usize>> {
    let country = options.country.as_deref();
    let normalized: Vec<Normalized> = addresses
        .iter()
        .map(|a| Normalized::new(a.as_ref(), country))
        .collect();
    let mut blocks: HashMap<String, Vec<usize>> = HashMap::new();
    for (i, n) in normalized.iter().enumerate() {
        for key in n.blocking_keys() {
            blocks.entry(key).or_default().push(i);
        }
    }
    let mut parent: Vec<usize> = (0..addresses.len()).collect();
    let mut keys: Vec<&String> = blocks.keys().collect();
    keys.sort();
    for key in keys {
        let members = &blocks[key];
        if members.len() > MAX_BLOCK {
            continue;
        }
        for (x, &i) in members.iter().enumerate() {
            for &j in &members[x + 1..] {
                let (ri, rj) = (find(&mut parent, i), find(&mut parent, j));
                if ri == rj {
                    continue;
                }
                let r = match_normalized(&normalized[i], &normalized[j], options);
                if r.verdict == Verdict::Same {
                    parent[ri.max(rj)] = ri.min(rj);
                }
            }
        }
    }
    let mut clusters: HashMap<usize, Vec<usize>> = HashMap::new();
    for i in 0..addresses.len() {
        let root = find(&mut parent, i);
        clusters.entry(root).or_default().push(i);
    }
    let mut out: Vec<Vec<usize>> = clusters.into_values().collect();
    out.sort_by_key(|c| c[0]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn m(a: &str, b: &str) -> MatchResult {
        match_addresses(a, b, &MatchOptions::default())
    }

    #[test]
    fn spelling_differences_are_the_same_place() {
        let r = m(
            "123 Main Street, Springfield, IL 62704",
            "123 main st springfield illinois 62704-1234",
        );
        assert_eq!(r.verdict, Verdict::Same, "{r:?}");
        assert!(r.score >= DEFAULT_SAME_THRESHOLD);
    }

    #[test]
    fn a_different_number_or_unit_is_never_the_same() {
        let a = "500 N Michigan Ave Apt 4B, Chicago, IL 60611";
        assert_eq!(
            m(a, "502 N Michigan Ave Apt 4B, Chicago, IL 60611").verdict,
            Verdict::Different
        );
        let r = m(a, "500 N Michigan Ave Apt 5C, Chicago, IL 60611");
        assert_eq!(r.verdict, Verdict::Different);
        assert!(r.score <= 0.3);
        assert!(r
            .reasons
            .iter()
            .any(|x| x.component == "unit" && x.outcome == Outcome::Differ));
        // The building and one flat in it: not the same, not certainly different.
        let r = m(a, "500 N Michigan Ave, Chicago, IL 60611");
        assert_ne!(r.verdict, Verdict::Same);
    }

    #[test]
    fn unit_spellings_agree() {
        let r = m(
            "500 N Michigan Ave Apt 4B, Chicago, IL 60611",
            "500 North Michigan Avenue #4b, Chicago IL 60611",
        );
        assert_eq!(r.verdict, Verdict::Same, "{r:?}");
    }

    #[test]
    fn reasons_name_each_compared_component() {
        let r = m(
            "10 Downing Street, London, SW1A 2AA",
            "10 Downing St, London SW1A 2AA",
        );
        let names: Vec<&str> = r.reasons.iter().map(|x| x.component.as_str()).collect();
        assert!(names.contains(&"house_number") && names.contains(&"road"));
        assert!(names.contains(&"postcode") && names.contains(&"city"));
        let road = r
            .reasons
            .iter()
            .find(|x| x.component == "road")
            .expect("road compared");
        assert_eq!(road.outcome, Outcome::Agree);
        assert_eq!(road.left, "downing street");
    }

    #[test]
    fn empty_or_garbage_input_is_unsure() {
        assert_eq!(m("", "1 Main St").verdict, Verdict::Unsure);
        assert_eq!(m(",,,", "").score, 0.0);
        let _ = m("🏠🏠", "\u{0}\u{1}");
    }

    #[test]
    fn thresholds_are_settings() {
        let strict = MatchOptions {
            same_threshold: 1.01,
            ..MatchOptions::default()
        };
        let r = match_addresses(
            "123 Main Street, Springfield, IL 62704",
            "123 Main Street, Springfield, IL 62704",
            &strict,
        );
        assert_ne!(r.verdict, Verdict::Same);
    }

    #[test]
    fn region_names_and_codes_agree() {
        assert_eq!(region_code("texas"), "tx");
        assert_eq!(region_code("new south wales"), "nsw");
        assert_eq!(region_code("sao paulo"), "sp");
        assert_eq!(region_code("karnataka"), "karnataka");
    }

    #[test]
    fn dedupe_groups_spellings_and_keeps_flats_apart() {
        let list = [
            "10 Downing Street, London, SW1A 2AA",
            "12 High St, Cambridge CB2 1TN",
            "10 downing st london sw1a2aa",
            "Flat 3, 12 High Street, Cambridge, CB2 1TN",
        ];
        assert_eq!(
            dedupe(&list, &MatchOptions::default()),
            vec![vec![0, 2], vec![1], vec![3]]
        );
        assert!(dedupe::<&str>(&[], &MatchOptions::default()).is_empty());
    }

    #[test]
    fn a_street_typo_is_not_another_street() {
        let r = m(
            "32 South Drive, Wirral, CH49 6LA",
            "32 Suoth Dr, Wirral, CH49 6LA",
        );
        assert_ne!(r.verdict, Verdict::Different, "{r:?}");
        let r = m(
            "14 Route 22, New Lebanon, NY 12125",
            "14 Route 23, New Lebanon, NY 12125",
        );
        assert_eq!(r.verdict, Verdict::Different, "{r:?}");
        let r = m(
            "350 5th Ave, New York, NY 10118",
            "350 Madison Ave, New York, NY 10118",
        );
        assert_eq!(r.verdict, Verdict::Different, "{r:?}");
    }

    #[test]
    fn a_different_place_is_never_the_same() {
        let r = m(
            "100 Main St, New York, NY 10001",
            "100 Main St, Los Angeles, CA 90001",
        );
        assert_eq!(r.verdict, Verdict::Different, "{r:?}");
        let r = m(
            "100 Main St, Springfield, IL 62704",
            "100 Main St, Springfield, IL 62705",
        );
        assert_ne!(r.verdict, Verdict::Same, "{r:?}");
        let r = m(
            "100 Main St, York, PA 17401",
            "100 Main St, New York, PA 17401",
        );
        assert_ne!(r.verdict, Verdict::Same, "{r:?}");
        let list = [
            "100 Main St, New York, NY 10001",
            "100 Main St, Los Angeles, CA 90001",
        ];
        assert_eq!(dedupe(&list, &MatchOptions::default()).len(), 2);
    }

    #[test]
    fn a_street_is_not_a_house_on_it() {
        let r = m(
            "Main St, Springfield, IL 62704",
            "123 Main St, Springfield, IL 62704",
        );
        assert_ne!(r.verdict, Verdict::Same, "{r:?}");
    }

    #[test]
    fn compass_words_are_not_typos() {
        for (a, b) in [
            (
                "100 N Main St, Springfield, IL 62704",
                "100 S Main St, Springfield, IL 62704",
            ),
            (
                "100 E 42nd St, New York, NY 10017",
                "100 W 42nd St, New York, NY 10017",
            ),
            ("12 Rue du Nord, 75010 Paris", "12 Rue du Sud, 75010 Paris"),
        ] {
            assert_eq!(m(a, b).verdict, Verdict::Different, "{a} / {b}");
        }
        let r = m(
            "100 Main St, South Brunswick, NJ",
            "100 Main St, North Brunswick, NJ",
        );
        assert_ne!(r.verdict, Verdict::Same, "{r:?}");
        let v = |t: &[&str]| t.iter().map(|s| (*s).to_string()).collect::<Vec<_>>();
        let nw = v(&["northwest harbor way"]);
        assert!(directions_differ(
            &v(&["suite harbor way", "southeast harbor way"]),
            &nw
        ));
        assert!(directions_differ(
            &v(&["rue wellington south"]),
            &v(&["rue wellintgon north"])
        ));
        assert!(!directions_differ(&nw, &nw));
        assert!(!directions_differ(&v(&["harbor way"]), &nw));
        assert!(!directions_differ(
            &v(&["north main street"]),
            &v(&["south oak street"])
        ));
    }

    #[test]
    fn a_name_one_letter_off_is_open() {
        for (a, b) in [
            (
                "100 Hill St, Springfield, IL 62704",
                "100 Mill St, Springfield, IL 62704",
            ),
            (
                "100 Avenue A, New York, NY 10009",
                "100 Avenue B, New York, NY 10009",
            ),
            ("100 Main St, Clinton, NJ", "100 Main St, Clifton, NJ"),
            (
                "100 N Main St, Springfield, IL 62704",
                "100 Main St, Springfield, IL 62704",
            ),
        ] {
            assert_ne!(m(a, b).verdict, Verdict::Same, "{a} / {b}");
        }
        let r = m(
            "12 Wellington Rd, Leeds LS1 4AP",
            "12 Wellingtom Rd, Leeds LS1 4AP",
        );
        assert_eq!(r.verdict, Verdict::Unsure, "{r:?}");
        let r = m(
            "12 Wellington Rd, Leeds LS1 4AP",
            "12 Wellingotn Rd, Leeds LS1 4AP",
        );
        assert_eq!(r.verdict, Verdict::Same, "{r:?}");
        let v = |t: &str| vec![t.to_string()];
        assert!(swapped_letters(
            &v("old fayston road"),
            &v("old faytson road")
        ));
        assert!(!swapped_letters(&v("hill street"), &v("mill street")));
        assert!(!swapped_letters(&v("abcd street"), &v("abdc street")));
    }

    #[test]
    fn every_road_part_is_compared() {
        let r = m(
            "Aldea, Alameda Frieira 6, 32236 Padrenda",
            "Aldea, Tlameda Frieira 6, 32236 Padrenda",
        );
        assert_ne!(r.verdict, Verdict::Same, "{r:?}");
    }

    #[test]
    fn house_names_tell_homes_apart() {
        let rose = "Rose Cottage, Church Lane, Little Snoring, NR21 0AA";
        let ivy = "Ivy Cottage, Church Lane, Little Snoring, NR21 0AA";
        assert_eq!(m(rose, ivy).verdict, Verdict::Different);
        assert_ne!(
            m(rose, "Church Lane, Little Snoring, NR21 0AA").verdict,
            Verdict::Same
        );
        let typed = "rose cottage church lane little snoring nr21 0aa";
        assert_eq!(m(rose, typed).verdict, Verdict::Same);
        let a = "The Old Rectory, 4 High Street, Cambridge CB24 5NN";
        assert_eq!(
            m(a, "4 High Street, Cambridge CB24 5NN").verdict,
            Verdict::Same
        );
        assert_ne!(
            m(a, "Manor Farm, 4 High Street, Cambridge CB24 5NN").verdict,
            Verdict::Same
        );
        let homes = [rose, ivy, "Church Lane, Little Snoring, NR21 0AA"];
        assert_eq!(dedupe(&homes, &MatchOptions::default()).len(), 3);
    }

    #[test]
    fn unit_slash_number_keeps_its_parts() {
        let a = "3/45 George St, Sydney NSW 2000";
        for b in [
            "345 George St, Sydney NSW 2000",
            "34/5 George St, Sydney NSW 2000",
        ] {
            assert_eq!(m(a, b).verdict, Verdict::Different, "{b}");
        }
        assert_eq!(
            m(a, "Unit 3, 45 George St, Sydney NSW 2000").verdict,
            Verdict::Same
        );
        assert_eq!(
            m(a, "3-45 George St, Sydney NSW 2000").verdict,
            Verdict::Same
        );
        let k = "5-120 King St W, Toronto, ON M5H 1J9";
        assert_eq!(
            m(k, "5120 King St W, Toronto, ON M5H 1J9").verdict,
            Verdict::Different
        );
        assert_eq!(
            m(k, "Suite 5, 120 King St W, Toronto, ON M5H 1J9").verdict,
            Verdict::Same
        );
        assert_ne!(
            m("1-2 High St, Ely CB7 4AA", "12 High St, Ely CB7 4AA").verdict,
            Verdict::Same
        );
        assert_eq!(number_parts("12 1/2"), ["12", "1", "2"]);
        assert_eq!(number_parts("12 A"), ["12a"]);
        let homes = [
            a,
            "345 George St, Sydney NSW 2000",
            "34/5 George St, Sydney NSW 2000",
        ];
        assert_eq!(dedupe(&homes, &MatchOptions::default()).len(), 3);
    }

    #[test]
    fn spanish_street_names_in_the_us_still_expand() {
        for (a, b) in [
            (
                "1200 Via Verde Dr, San Dimas, CA 91773",
                "1200 Via Verde Drive, San Dimas, CA 91773",
            ),
            (
                "4000 El Camino Real, Palo Alto, CA 94306",
                "4000 el camino real palo alto ca 94306",
            ),
            (
                "39 Paseo Padre Pkwy, Fremont, CA 94538",
                "39 Paseo Padre Parkway, Fremont, CA 94538",
            ),
        ] {
            assert_eq!(m(a, b).verdict, Verdict::Same, "{a} / {b}");
        }
    }

    #[test]
    fn a_street_missing_a_word_is_open() {
        let r = m(
            "Via Paolo Costa 4, 48121 Ravenna",
            "Via Costa 4, 48121 Ravenna",
        );
        assert_eq!(r.verdict, Verdict::Unsure);
    }

    #[test]
    fn ordinal_words_and_numbers_agree() {
        let r = m(
            "350 Fifth Avenue, New York, NY 10118",
            "350 5th Ave, New York, NY 10118",
        );
        assert_eq!(r.verdict, Verdict::Same, "{r:?}");
        assert_eq!(ordinals_as_numbers("West Twelfth St"), "west 12th st");
    }

    #[test]
    fn similarity_bounds() {
        assert!((similarity("main", "main") - 1.0).abs() < f32::EPSILON);
        assert!((similarity("main", "mian") - 0.75).abs() < 1e-6); // one swap = one edit
        assert!((similarity("abc", "xyz")).abs() < f32::EPSILON);
        assert!(similarity("", "") >= 1.0);
    }
}
