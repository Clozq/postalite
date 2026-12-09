# postalite matching report, 2026-12-09 (m3-ultra)

postalite 0.0.1; 9159 pairs (sha256 59fffc8a85fb), 4554 dev / 4605 test. Threshold 0.7 tuned on dev (lowest in 0.70-1.00 reaching precision 0.99); postalite's default is set to it.

**Test: precision 1.000, recall 0.982** for `same` (tp 1485, fp 0, fn 28). House-number or unit mismatches called `same`: 0.

| Country | Precision | Recall | tp | fp | fn |
|---|---|---|---|---|---|
| AU | 1.000 | 0.988 | 158 | 0 | 2 |
| BR | 1.000 | 1.000 | 142 | 0 | 0 |
| CA | 1.000 | 1.000 | 149 | 0 | 0 |
| DE | 1.000 | 0.967 | 148 | 0 | 5 |
| ES | 1.000 | 1.000 | 149 | 0 | 0 |
| FR | 1.000 | 0.956 | 151 | 0 | 7 |
| GB | 1.000 | 1.000 | 158 | 0 | 0 |
| IN | 1.000 | 0.912 | 134 | 0 | 13 |
| IT | 1.000 | 0.993 | 148 | 0 | 1 |
| US | 1.000 | 1.000 | 148 | 0 | 0 |

Dedupe: 100,000 addresses in 1.86 s on one core; 0.992 of 16,853 typed duplicates kept together; 76,832 clusters.

Pairs come from the held-out eval sets (bench/pairs.py); their inputs share the eval sets' layouts, so these numbers are an upper bound until the independent set (F11).
