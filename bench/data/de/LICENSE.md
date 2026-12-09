# Licence of the DE eval sets

`eval.jsonl`, `messy.jsonl` and `independent.jsonl` are built from rows of the Overture Maps Foundation addresses theme
(https://overturemaps.org), release 2026-11-18.0, keeping only rows under Datenlizenz Deutschland –
Zero 2.0, Datenlizenz Deutschland – Namensnennung 2.0 or CC BY 4.0, and, for the eval sets, only rows
with a postcode. They are the German states' official address data as collected by OpenAddresses; each
record's `source` names its dataset and `licence` its terms. Credit lines are those OpenAddresses
records for each dataset:

| Dataset | Licence | Credit |
|---|---|---|
| de/bb/statewide | DL-DE BY 2.0 | GeoBasis-DE/LGB |
| de/berlin | DL-DE Zero 2.0 | Geoportal Berlin / Hauskoordinaten Berlin (credit not required) |
| de/hb/statewide | CC BY 4.0 | Landesamt GeoInformation Bremen |
| de/hh/statewide | DL-DE BY 2.0 | Freie und Hansestadt Hamburg, Landesbetrieb Geoinformation und Vermessung (LGV) |
| de/sh/statewide | CC BY 4.0 | ©GeoBasis-DE/LVermGeo SH/CC BY 4.0 |
| de/sl/statewide | DL-DE BY 2.0 | GeoBasis DE/LVGL-SL |
| de/sn/statewide | DL-DE BY 2.0 | Staatsbetrieb Geobasisinformation und Vermessung Sachsen |

The other German states publish no postcode in this release, so they appear in training data only
(credits in `DATA_LICENSES.md`).

Also: Overture Maps Foundation. Licences: https://www.govdata.de/dl-de/by-2-0,
https://www.govdata.de/dl-de/zero-2-0, https://creativecommons.org/licenses/by/4.0/.
