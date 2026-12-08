# Licence of the US eval sets

`eval.jsonl` and `messy.jsonl` are built from rows of the Overture Maps Foundation addresses theme
(https://overturemaps.org), release 2026-11-18.0, keeping only rows whose source is approved in
`DATA_LICENSES.md`:

- National Address Database, U.S. Department of Transportation: public domain. Rows in HI, MI, NH
  and OR, which USDOT flags as possibly not public domain, are left out. USDOT also flags parts of
  some other states, and those cannot be told apart by state.
- OpenAddresses sources under public-domain, CC0 1.0, PDDL 1.0 or CC BY 4.0 terms. Each record's
  `source` names its OpenAddresses dataset and `licence` its terms; CC BY 4.0 records are credited to
  that dataset as recorded by OpenAddresses.

Credit: Overture Maps Foundation; U.S. Department of Transportation; OpenAddresses and the
publishers of each dataset named in the records.
