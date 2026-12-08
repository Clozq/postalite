//! Print the variants of each argument: `cargo run -p postalite-core --example expand -- "12 Main St"`.

fn main() {
    let options = postalite_core::ExpandOptions::default();
    for text in std::env::args().skip(1) {
        println!("{text}");
        for variant in postalite_core::expand_address(&text, &options) {
            println!("  {variant}");
        }
    }
}
