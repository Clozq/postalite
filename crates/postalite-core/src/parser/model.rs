//! The parser model: hashed feature weights per label, label-to-label transitions, and Viterbi
//! decoding. A linear-chain model, so the best label sequence is exact and fast to find.
//!
//! File format (little-endian): magic `PLTP`, u32 version (1), u32 label count, each label as a
//! u8 length and UTF-8 bytes, u32 bucket bits, f32 weight scale, f32 transitions
//! `(labels + 1) × labels` (row 0 is the start), i16 weights `2^bits × labels`, then a u32 length
//! and that many bytes of UTF-8 metadata (JSON: provenance, seed, data checksum).

use std::fmt;

const MAGIC: &[u8; 4] = b"PLTP";
const VERSION: u32 = 1;

/// Why a model file could not be loaded.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ModelError(pub String);

impl fmt::Display for ModelError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "bad parser model: {}", self.0)
    }
}

impl std::error::Error for ModelError {}

#[derive(Debug, Clone)]
pub struct Model {
    pub labels: Vec<String>,
    pub bits: u32,
    pub scale: f32,
    /// `(labels + 1) × labels`; row 0 scores the first label.
    pub transitions: Vec<f32>,
    /// `2^bits × labels`.
    pub weights: Vec<i16>,
    pub metadata: String,
}

struct Reader<'a> {
    bytes: &'a [u8],
    at: usize,
}

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8], ModelError> {
        let end = self.at.checked_add(n).filter(|&e| e <= self.bytes.len());
        let end = end.ok_or_else(|| ModelError(format!("truncated at byte {}", self.at)))?;
        let out = &self.bytes[self.at..end];
        self.at = end;
        Ok(out)
    }

    fn u32(&mut self) -> Result<u32, ModelError> {
        let b = self.take(4)?;
        Ok(u32::from_le_bytes([b[0], b[1], b[2], b[3]]))
    }

    fn f32(&mut self) -> Result<f32, ModelError> {
        Ok(f32::from_bits(self.u32()?))
    }
}

impl Model {
    pub fn mask(&self) -> u64 {
        (1u64 << self.bits) - 1
    }

    /// Reads a model file, checking every size; never panics on bad bytes.
    pub fn from_bytes(bytes: &[u8]) -> Result<Model, ModelError> {
        let mut r = Reader { bytes, at: 0 };
        if r.take(4)? != MAGIC {
            return Err(ModelError("not a postalite parser model".into()));
        }
        let version = r.u32()?;
        if version != VERSION {
            return Err(ModelError(format!("version {version}, expected {VERSION}")));
        }
        let n = r.u32()? as usize;
        if n == 0 || n > 64 {
            return Err(ModelError(format!("{n} labels")));
        }
        let mut labels = Vec::with_capacity(n);
        for _ in 0..n {
            let len = r.take(1)?[0] as usize;
            let raw = r.take(len)?;
            let label =
                std::str::from_utf8(raw).map_err(|_| ModelError("label not UTF-8".into()))?;
            labels.push(label.to_string());
        }
        let bits = r.u32()?;
        if !(8..=24).contains(&bits) {
            return Err(ModelError(format!("{bits} bucket bits")));
        }
        let scale = r.f32()?;
        if !scale.is_finite() || scale <= 0.0 {
            return Err(ModelError("bad weight scale".into()));
        }
        let transitions = (0..(n + 1) * n)
            .map(|_| r.f32())
            .collect::<Result<Vec<_>, _>>()?;
        if transitions.iter().any(|t| !t.is_finite()) {
            return Err(ModelError("transition scores are not finite".into()));
        }
        let count = (1usize << bits) * n;
        let raw = r.take(count * 2)?;
        let weights = raw
            .chunks_exact(2)
            .map(|c| i16::from_le_bytes([c[0], c[1]]))
            .collect();
        let meta_len = r.u32()? as usize;
        let metadata = std::str::from_utf8(r.take(meta_len)?)
            .map_err(|_| ModelError("metadata not UTF-8".into()))?
            .to_string();
        if r.at != bytes.len() {
            return Err(ModelError("trailing bytes".into()));
        }
        Ok(Model {
            labels,
            bits,
            scale,
            transitions,
            weights,
            metadata,
        })
    }

    /// The file bytes for this model.
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(self.weights.len() * 2 + 1024);
        out.extend_from_slice(MAGIC);
        out.extend_from_slice(&VERSION.to_le_bytes());
        out.extend_from_slice(&(self.labels.len() as u32).to_le_bytes());
        for label in &self.labels {
            out.push(label.len() as u8);
            out.extend_from_slice(label.as_bytes());
        }
        out.extend_from_slice(&self.bits.to_le_bytes());
        out.extend_from_slice(&self.scale.to_bits().to_le_bytes());
        for t in &self.transitions {
            out.extend_from_slice(&t.to_bits().to_le_bytes());
        }
        for w in &self.weights {
            out.extend_from_slice(&w.to_le_bytes());
        }
        out.extend_from_slice(&(self.metadata.len() as u32).to_le_bytes());
        out.extend_from_slice(self.metadata.as_bytes());
        out
    }

    /// Emission scores for one token's features, one per label.
    pub fn emissions(&self, feats: &[u64], out: &mut [f32]) {
        let n = self.labels.len();
        let mut sums = vec![0i32; n];
        let mask = self.mask();
        for &h in feats {
            let row = (h & mask) as usize * n;
            for (s, w) in sums.iter_mut().zip(&self.weights[row..row + n]) {
                *s += i32::from(*w);
            }
        }
        for (o, s) in out.iter_mut().zip(sums) {
            *o = s as f32 * self.scale;
        }
    }
}

/// The best label sequence for `scores` (`tokens × labels`) under `transitions`.
pub fn viterbi(scores: &[f32], n: usize, transitions: &[f32]) -> Vec<usize> {
    let t_len = scores.len() / n;
    if t_len == 0 {
        return Vec::new();
    }
    let mut best = vec![0f32; t_len * n];
    let mut back = vec![0usize; t_len * n];
    for l in 0..n {
        best[l] = transitions[l] + scores[l];
    }
    for t in 1..t_len {
        for l in 0..n {
            let mut arg = 0;
            let mut top = f32::NEG_INFINITY;
            for p in 0..n {
                let s = best[(t - 1) * n + p] + transitions[(p + 1) * n + l];
                if s > top {
                    top = s;
                    arg = p;
                }
            }
            best[t * n + l] = top + scores[t * n + l];
            back[t * n + l] = arg;
        }
    }
    let last = &best[(t_len - 1) * n..];
    let mut l = (0..n)
        .max_by(|&a, &b| last[a].total_cmp(&last[b]).then(b.cmp(&a)))
        .unwrap_or(0);
    let mut path = vec![0; t_len];
    for t in (0..t_len).rev() {
        path[t] = l;
        l = back[t * n + l];
    }
    path
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tiny() -> Model {
        Model {
            labels: vec!["a".into(), "b".into()],
            bits: 8,
            scale: 0.5,
            transitions: vec![0.0; 6],
            weights: vec![1; 512],
            metadata: "{}".into(),
        }
    }

    #[test]
    fn round_trips_through_bytes() {
        let m = tiny();
        let back = Model::from_bytes(&m.to_bytes()).expect("loads");
        assert_eq!(back.labels, m.labels);
        assert_eq!(back.weights, m.weights);
        assert_eq!(back.metadata, "{}");
    }

    #[test]
    fn bad_bytes_fail_with_a_message() {
        assert!(Model::from_bytes(b"").is_err());
        assert!(Model::from_bytes(b"nope....").is_err());
        let mut bytes = tiny().to_bytes();
        bytes.truncate(bytes.len() - 10);
        let err = Model::from_bytes(&bytes).expect_err("truncated");
        assert!(err.to_string().contains("truncated"));
        let mut other = tiny().to_bytes();
        other[4] = 9; // version 9
        let err = Model::from_bytes(&other).expect_err("wrong version");
        assert!(err.to_string().contains("version 9"));
    }

    #[test]
    fn viterbi_follows_transitions() {
        // Emissions favour a, a; a strong a→b transition flips the second token.
        let scores = [1.0, 0.0, 1.0, 0.5];
        let mut trans = vec![0.0; 6];
        assert_eq!(viterbi(&scores, 2, &trans), vec![0, 0]);
        trans[2 + 1] = 1.0; // row for previous label a (index 1), column b
        assert_eq!(viterbi(&scores, 2, &trans), vec![0, 1]);
        assert!(viterbi(&[], 2, &trans).is_empty());
    }
}
