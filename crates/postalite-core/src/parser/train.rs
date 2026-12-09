//! Training: an averaged structured perceptron over the same features and decoder that parse.
//! Single-threaded with a seeded shuffle, so the same examples and seed give the same model.

use super::features::{features, words, Word};
use super::model::{viterbi, Model};
use super::tokenize::tokenize;

/// One training example: the text and a label index for each of its tokens.
#[derive(Clone, Debug)]
pub struct Example {
    pub text: String,
    pub labels: Vec<usize>,
    /// The country hint this example is trained with, if any.
    pub hint: Option<String>,
}

#[derive(Clone, Debug)]
pub struct TrainConfig {
    pub labels: Vec<String>,
    pub bits: u32,
    pub epochs: usize,
    pub seed: u64,
}

/// Progress after each epoch: training errors and, if dev examples were given, dev token accuracy.
#[derive(Clone, Debug)]
pub struct EpochReport {
    pub epoch: usize,
    pub wrong_sequences: usize,
    pub dev_token_accuracy: Option<f64>,
}

struct SplitMix(u64);

impl SplitMix {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        z ^ (z >> 31)
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
}

/// Weights during training: current values and the running sums for averaging.
struct Averaged {
    w: Vec<f32>,
    u: Vec<f64>,
}

impl Averaged {
    fn new(len: usize) -> Self {
        Averaged {
            w: vec![0.0; len],
            u: vec![0.0; len],
        }
    }

    fn add(&mut self, i: usize, delta: f32, c: f64) {
        self.w[i] += delta;
        self.u[i] += f64::from(delta) * c;
    }

    fn averaged(&self, c: f64) -> Vec<f32> {
        self.w
            .iter()
            .zip(&self.u)
            .map(|(&w, &u)| (f64::from(w) - u / c) as f32)
            .collect()
    }
}

/// Token features of every example, recomputed per pass to keep memory small.
fn token_features(ws: &[Word], hint: Option<&str>, mask: u64) -> Vec<Vec<usize>> {
    let mut buf = Vec::with_capacity(64);
    (0..ws.len())
        .map(|i| {
            features(ws, i, hint, &mut buf);
            buf.iter().map(|&h| (h & mask) as usize).collect()
        })
        .collect()
}

fn decode(weights: &[f32], trans: &[f32], feats: &[Vec<usize>], n: usize) -> Vec<usize> {
    let mut scores = vec![0f32; feats.len() * n];
    for (t, fs) in feats.iter().enumerate() {
        let row = &mut scores[t * n..(t + 1) * n];
        for &f in fs {
            for (s, w) in row.iter_mut().zip(&weights[f * n..f * n + n]) {
                *s += *w;
            }
        }
    }
    viterbi(&scores, n, trans)
}

fn dev_accuracy(weights: &[f32], trans: &[f32], dev: &[Example], mask: u64, n: usize) -> f64 {
    let (mut right, mut total) = (0usize, 0usize);
    for ex in dev {
        let ws = words(&ex.text, &tokenize(&ex.text));
        let pred = decode(
            weights,
            trans,
            &token_features(&ws, ex.hint.as_deref(), mask),
            n,
        );
        right += pred.iter().zip(&ex.labels).filter(|(a, b)| a == b).count();
        total += ex.labels.len();
    }
    if total == 0 {
        0.0
    } else {
        right as f64 / total as f64
    }
}

/// Trains a model. Examples whose token count does not match their labels are skipped.
pub fn train(
    examples: &[Example],
    dev: &[Example],
    config: &TrainConfig,
    metadata: &str,
    mut progress: impl FnMut(&EpochReport),
) -> Model {
    let n = config.labels.len();
    let mask = (1u64 << config.bits) - 1;
    let mut weights = Averaged::new((1usize << config.bits) * n);
    let mut trans = Averaged::new((n + 1) * n);
    let mut order: Vec<usize> = (0..examples.len()).collect();
    let mut rng = SplitMix(config.seed);
    let mut c = 1.0f64;

    for epoch in 1..=config.epochs {
        for i in (1..order.len()).rev() {
            order.swap(i, rng.below(i + 1));
        }
        let mut wrong = 0;
        for &k in &order {
            let ex = &examples[k];
            let ws = words(&ex.text, &tokenize(&ex.text));
            if ws.len() != ex.labels.len() || ws.is_empty() {
                continue;
            }
            let feats = token_features(&ws, ex.hint.as_deref(), mask);
            let pred = decode(&weights.w, &trans.w, &feats, n);
            if pred != ex.labels {
                wrong += 1;
                for (t, fs) in feats.iter().enumerate() {
                    let (g, p) = (ex.labels[t], pred[t]);
                    if g != p {
                        for &f in fs {
                            weights.add(f * n + g, 1.0, c);
                            weights.add(f * n + p, -1.0, c);
                        }
                    }
                    let (gp, pp) = if t == 0 {
                        (0, 0)
                    } else {
                        (ex.labels[t - 1] + 1, pred[t - 1] + 1)
                    };
                    if (gp, g) != (pp, p) {
                        trans.add(gp * n + g, 1.0, c);
                        trans.add(pp * n + p, -1.0, c);
                    }
                }
            }
            c += 1.0;
        }
        let dev_token_accuracy = if dev.is_empty() {
            None
        } else {
            Some(dev_accuracy(
                &weights.averaged(c),
                &trans.averaged(c),
                dev,
                mask,
                n,
            ))
        };
        progress(&EpochReport {
            epoch,
            wrong_sequences: wrong,
            dev_token_accuracy,
        });
    }

    let avg = weights.averaged(c);
    let top = avg.iter().fold(0f32, |m, w| m.max(w.abs()));
    let scale = if top > 0.0 {
        top / f32::from(i16::MAX)
    } else {
        1.0
    };
    let quantized = avg
        .iter()
        .map(|w| {
            (w / scale)
                .round()
                .clamp(f32::from(i16::MIN), f32::from(i16::MAX)) as i16
        })
        .collect();
    Model {
        labels: config.labels.clone(),
        bits: config.bits,
        scale,
        transitions: trans.averaged(c),
        weights: quantized,
        metadata: metadata.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::parse_with;

    fn ex(text: &str, labels: &[usize]) -> Example {
        Example {
            text: text.into(),
            labels: labels.to_vec(),
            hint: None,
        }
    }

    #[test]
    fn learns_a_toy_language_and_is_deterministic() {
        // labels: 0 house_number, 1 road, 2 city
        let data = vec![
            ex("12 Main St, Austin", &[0, 1, 1, 2]),
            ex("7 Oak Ave, Dallas", &[0, 1, 1, 2]),
            ex("99 Elm Rd, Waco", &[0, 1, 1, 2]),
            ex("5 Pine St, Austin", &[0, 1, 1, 2]),
        ];
        let config = TrainConfig {
            labels: vec!["house_number".into(), "road".into(), "city".into()],
            bits: 12,
            epochs: 5,
            seed: 1,
        };
        let a = train(&data, &data, &config, "{\"seed\":1}", |_| {});
        let b = train(&data, &data, &config, "{\"seed\":1}", |_| {});
        assert_eq!(a.to_bytes(), b.to_bytes());
        let got = parse_with(&a, "3 Birch St, Dallas");
        assert_eq!(got[0], ("3".to_string(), "house_number".to_string()));
        assert_eq!(got.last().map(|x| x.1.as_str()), Some("city"));
    }
}
