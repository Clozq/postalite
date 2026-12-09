# Licence of the DE eval sets

`eval.jsonl` and `messy.jsonl` are built from rows of the Overture Maps Foundation addresses theme
(https://overturemaps.org), release 2026-11-18.0, keeping only rows under Datenlizenz Deutschland –
Zero 2.0, Datenlizenz Deutschland – Namensnennung 2.0 or CC BY 4.0, and, for the eval sets, only rows
with a postcode. These are the German states' official address data as collected by OpenAddresses;
each record's `source` names its state dataset (`de/<state>/statewide`, `de/berlin`) and `licence` its
terms. States that publish no postcode in this release appear only in training data.

Credit: Overture Maps Foundation; the surveying and mapping authorities of the German states, as named
in each record's `source` (e.g. "© GeoBasis-DE / LVermGeo SH", "© GeoBasis-DE / GeoSN"), via
OpenAddresses; Datenlizenz Deutschland 2.0 (https://www.govdata.de/dl-de/by-2-0,
https://www.govdata.de/dl-de/zero-2-0); https://creativecommons.org/licenses/by/4.0/.
