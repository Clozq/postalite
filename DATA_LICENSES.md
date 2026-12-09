# Data licences

Which data postalite learns from, under what terms, and why the trained model can ship under Apache-2.0.
This page records the project's decision; it is not legal advice.

## Approved sources

| Country | Source | Licence | Share-alike | Attribution |
|---|---|---|---|---|
| US | National Address Database (USDOT), excluding areas USDOT flags as possibly not public domain | Public domain | no | none required ("U.S. Department of Transportation" given as courtesy) |
| US | OpenAddresses sources marked `share-alike: false` | per source | no | per source, as recorded by OpenAddresses |
| CA | National Address Register | Statistics Canada Open Licence | no | "Adapted from Statistics Canada, National Address Register, [date]. This does not constitute an endorsement by Statistics Canada of this product." |
| CA | Open Database of Addresses | OGL-Canada | no | "Statistics Canada" |
| AU | G-NAF (Open G-NAF; its mail restriction, clause 2(a)(2), passed on) | Open G-NAF EULA of 2016-02-26 (CC BY 4.0 plus a mail-use restriction) | no | "Incorporates or developed using G-NAF © Geoscape Australia licensed by the Commonwealth of Australia" |
| FR | Base Adresse Nationale | Licence Ouverte 2.0 | no | "Base Adresse Nationale (adresse.data.gouv.fr)", with the date |
| ES | CartoCiudad; Catastro INSPIRE addresses | CC BY 4.0 | no | "CC BY 4.0 scne.es"; "Dirección General del Catastro" |
| IT | ANNCSU | CC BY 4.0 | no | "Istat e Agenzia delle Entrate" |
| DE | State open data (Datenlizenz Deutschland Zero/BY 2.0, CC BY 4.0); OpenStreetMap for Bavaria | as listed; ODbL | Bavaria only | per state, added here before use (e.g. "©GeoBasis-DE/LVermGeo SH"); "© OpenStreetMap contributors" |
| GB | OpenStreetMap addresses; OS Open Names; Code-Point Open | ODbL; OGL v3 | OSM part | "© OpenStreetMap contributors"; OS, Royal Mail and National Statistics lines as in NOTICE |
| IN | OpenStreetMap addresses; All India Pincode Directory | ODbL; GODL-India | OSM part | "© OpenStreetMap contributors"; "Department of Posts" |
| BR | CNEFE 2022 (IBGE) once IBGE confirms terms, else OpenStreetMap | to confirm; ODbL | OSM part | "IBGE"; "© OpenStreetMap contributors" |
| all | libpostal dictionaries; OpenCage address-formatting templates | MIT | no | keep each MIT notice (© 2015 openvenues; © 2020 Opencage GmbH) |

US, CA, DE, ES, FR and IT rows are read through the Overture Maps Foundation's addresses theme
(decisions D-15, D-16), keeping only rows whose recorded source licence is approved here; credit
"Overture Maps Foundation" alongside each row's own source. In release 2026-11-18.0 that means: CA,
Québec's Référentiel québécois des adresses only (CC BY 4.0, "Le ministère des Ressources naturelles
et des Forêts"; Overture marks the countrywide rows proprietary); DE, the states'
data under DL-DE Zero/BY 2.0 and CC BY 4.0; ES, CartoCiudad; FR, the Base Adresse Nationale; IT, ANNCSU.
AU comes from G-NAF directly (the full G-NAF release; a separate "G-NAF Core" file is not published),
IN and BR from OpenStreetMap through Geofabrik.

German state data used (via OpenAddresses and Overture), with the credit line OpenAddresses records:

| Dataset | Licence | Credit |
|---|---|---|
| de/bb/statewide | DL-DE BY 2.0 | GeoBasis-DE/LGB |
| de/berlin | DL-DE Zero 2.0 | Geoportal Berlin / Hauskoordinaten Berlin (not required) |
| de/bw/statewide | DL-DE BY 2.0 | LGL, www.lgl-bw.de, dl-de/by-2-0 |
| de/hb/statewide | CC BY 4.0 | Landesamt GeoInformation Bremen |
| de/he/statewide | DL-DE Zero 2.0 | none required (Hessische Verwaltung für Bodenmanagement und Geoinformation) |
| de/hh/statewide | DL-DE BY 2.0 | Freie und Hansestadt Hamburg, Landesbetrieb Geoinformation und Vermessung (LGV) |
| de/mv/statewide | CC BY 4.0 | ©GeoBasis-DE/MV/CC BY 4.0 |
| de/ni/statewide | CC BY 4.0 | GeoBasis-DE/LGLN |
| de/nw/statewide | DL-DE Zero 2.0 | none required (Land NRW) |
| de/rp/statewide | DL-DE BY 2.0 | GeoBasis-DE / LVermGeoRP |
| de/sh/statewide | CC BY 4.0 | ©GeoBasis-DE/LVermGeo SH/CC BY 4.0 |
| de/sl/statewide | DL-DE BY 2.0 | GeoBasis DE/LVGL-SL |
| de/sn/statewide | DL-DE BY 2.0 | Staatsbetrieb Geobasisinformation und Vermessung Sachsen |
| de/st/statewide | DL-DE BY 2.0 | LVermGeo (Landesamt für Vermessung und Geoinformation Sachsen-Anhalt) |
| de/th/statewide | DL-DE BY 2.0 | Freistaat Thüringen |

Rejected: Royal Mail PAF (proprietary), BANO (an ODbL copy of what BAN offers openly), any
OpenAddresses source that is share-alike or whose terms are unclear, and Overture rows marked
`LicenseRef-Proprietary`.

## Benchmark eval sets

`bench/data/` holds held-out evaluation records, never shipped in a package:

- `bench/data/us/`: approved US rows (NAD and non-share-alike OpenAddresses, via Overture); each record
  names its source and licence.
- `bench/data/gb/`, `in/`, `br/`: OpenStreetMap addresses; a Derivative Database under the ODbL 1.0,
  © OpenStreetMap contributors.
- `bench/data/ca/`, `de/`, `es/`, `fr/`, `it/`: approved Overture rows as above; each record names its
  source and licence.
- `bench/data/au/`: G-NAF under the Open G-NAF EULA, whose mail restriction applies to the files.

Each folder's `LICENSE.md` gives the credit lines.

## The model's licence

The trained model files ship under Apache-2.0 with the code. Reasoning:

- The OpenStreetMap Foundation's Attribution Guidelines (adopted 2021-06-25) treat training sets extracted
  from OpenStreetMap as Derivative Databases, and models trained on them as needing attribution in their
  documentation; predictions are not covered. The Licensing Working Group's minutes of 2019-04-11 describe
  resulting models as Produced Works.
- libpostal's author has stated (libpostal issue #291) that its trained model files contain only learned
  representations and are at most a Produced Work, while republishing the training data triggers share-alike.
- ODbL section 4.6 asks that a publicly used Produced Work be accompanied by an offer of the Derivative
  Database. So when a model trained partly on OpenStreetMap is published, postalite publishes the
  OpenStreetMap-derived training data alongside it under the ODbL, credits OpenStreetMap in the README and
  NOTICE, and tests that the model cannot reproduce training records verbatim.

A lawyer should review this section before the first public release.

## Sources

openvenues/libpostal issue #291 · osmfoundation.org/wiki/Licence/Attribution_Guidelines ·
osmfoundation.org/wiki/Licensing_Working_Group/Minutes/2019-04-11 · opendatacommons.org/licenses/odbl/1-0/ ·
docs.overturemaps.org/attribution/ · github.com/openaddresses/openaddresses · statcan.gc.ca/en/developers/nar ·
geoscape.com.au (G-NAF Core EULA v2.0) · data.gouv.fr/datasets/base-adresse-nationale · idee.es (CartoCiudad) ·
catastro.hacienda.gob.es/webinspire/ · istat.it (ANNCSU) · ibge.gov.br (CNEFE 2022) ·
ordnancesurvey.co.uk/products/os-open-names · github.com/OpenCageData/address-formatting
