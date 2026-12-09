# postalite matching report, 2026-12-09 (m3-ultra)

postalite 0.0.1; 17416 pairs (sha256 5553a0239592), 8651 dev / 8765 test. Lowest threshold in 0.50-1.00 reaching precision 0.99 on dev: 0.5; test runs at 0.7, postalite's default. Dev precision reaches it at every threshold tried: the rules (a house number, unit, street or place that differs or is missing, or a name that only nearly agrees) decide `same`, not the score, and the default keeps a margin.

| Threshold (dev) | 0.5 | 0.6 | 0.7 | 0.8 | 0.9 |
|---|---|---|---|---|---|
| Precision | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Recall | 0.977 | 0.977 | 0.977 | 0.970 | 0.807 |

**Test: precision 1.000, recall 0.976** for `same` (tp 1551, fp 0, fn 39). Number, unit, street or place mismatches called `same`: 0.

| Country | Precision | Recall | tp | fp | fn |
|---|---|---|---|---|---|
| AU | 1.000 | 0.987 | 148 | 0 | 2 |
| BR | 1.000 | 0.986 | 138 | 0 | 2 |
| CA | 1.000 | 1.000 | 126 | 0 | 0 |
| DE | 1.000 | 0.960 | 144 | 0 | 6 |
| ES | 1.000 | 1.000 | 148 | 0 | 0 |
| FR | 1.000 | 0.943 | 148 | 0 | 9 |
| GB | 1.000 | 0.994 | 155 | 0 | 1 |
| IN | 1.000 | 0.879 | 131 | 0 | 18 |
| IT | 1.000 | 0.992 | 127 | 0 | 1 |
| US | 1.000 | 1.000 | 286 | 0 | 0 |

Dedupe: 100,000 addresses in 2.05 s on one core; 0.984 of 16,853 typed duplicates kept together; 76,983 clusters.

Pairs come from the held-out eval sets (bench/pairs.py); their inputs share the eval sets' layouts, so these numbers are an upper bound until the independent set (F11). No country hint is passed. Their typos are all two swapped letters, which postalite accepts; any other spelling difference in a name gives `unsure`, so recall on other typos is lower.
