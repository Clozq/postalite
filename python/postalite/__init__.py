"""postalite: small, modern, libpostal-compatible address parsing, normalization and matching."""

from postalite._core import __version__, expand_address, normalize_whitespace, parse_address

__all__ = ["__version__", "expand_address", "normalize_whitespace", "parse_address"]
