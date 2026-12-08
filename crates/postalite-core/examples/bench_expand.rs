//! Micro-benchmark for `expand_address` over the golden inputs. Run in release:
//! `cargo run --release -p postalite-core --example bench_expand`. Prints p50 and p95 per address.

use std::time::Instant;

fn main() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests/golden");
    let mut inputs: Vec<String> = Vec::new();
    for name in [
        "expand_address_generated.jsonl",
        "expand_address_cases.jsonl",
    ] {
        let text = std::fs::read_to_string(dir.join(name)).unwrap_or_default();
        for line in text.lines() {
            if let Some(start) = line.find("\"input\": \"") {
                let rest = &line[start + 10..];
                if let Some(end) = rest.find("\", \"expected\"") {
                    inputs.push(rest[..end].to_string());
                }
            }
        }
    }
    let options = postalite_core::ExpandOptions::default();
    let _warm = postalite_core::expand_address("1 Main St", &options);
    let mut times: Vec<f64> = Vec::with_capacity(inputs.len());
    for text in &inputs {
        let rounds = 50;
        let start = Instant::now();
        for _ in 0..rounds {
            std::hint::black_box(postalite_core::expand_address(
                std::hint::black_box(text),
                &options,
            ));
        }
        times.push(start.elapsed().as_secs_f64() * 1000.0 / f64::from(rounds));
    }
    times.sort_by(f64::total_cmp);
    let pick = |q: f64| {
        times
            .get(((times.len() as f64 - 1.0) * q) as usize)
            .copied()
            .unwrap_or(0.0)
    };
    println!(
        "addresses: {}  p50: {:.4} ms  p95: {:.4} ms",
        times.len(),
        pick(0.5),
        pick(0.95)
    );
}
