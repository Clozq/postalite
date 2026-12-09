"""postalite: small, modern, libpostal-compatible address parsing, normalization and matching."""

from postalite._core import (
    MatchResult,
    __version__,
    dedupe,
    expand_address,
    match_addresses,
    normalize_whitespace,
    parse_address,
)

#: ``match(a, b)``: are two addresses the same place? (the same function as ``match_addresses``)
match = match_addresses

__all__ = [
    "MatchResult",
    "__version__",
    "dedupe",
    "expand_address",
    "match",
    "match_addresses",
    "normalize_whitespace",
    "parse_address",
]
