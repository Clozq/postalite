"""Train / eval split by a stable hash of the source record id (decision D-11).

The same rule is used by the benchmark (F04) and by training (F05), so an eval record can never
be trained on.
"""

from __future__ import annotations

import hashlib
from typing import Literal

Split = Literal["eval", "train"]

#: One record in EVAL_MODULUS is held out for evaluation.
EVAL_MODULUS = 100


def bucket_number(source_id: str) -> int:
    """The record's bucket in ``range(EVAL_MODULUS)``: md5 of the UTF-8 id, first 8 hex digits."""
    digest = hashlib.md5(source_id.encode("utf-8"), usedforsecurity=False).hexdigest()
    return int(digest[:8], 16) % EVAL_MODULUS


def bucket(source_id: str) -> Split:
    """``"eval"`` for bucket 0, ``"train"`` for every other bucket."""
    if not source_id:
        raise ValueError("source_id must not be empty")
    return "eval" if bucket_number(source_id) == 0 else "train"


#: The same rule in DuckDB SQL, for builders that filter rows before they reach Python.
#: ``{col}`` is the SQL expression that yields the source id.
SQL_EVAL_FILTER = "(('0x' || substr(md5({col}), 1, 8))::UBIGINT % " + str(EVAL_MODULUS) + ") = 0"
