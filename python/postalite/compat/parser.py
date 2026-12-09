"""``postal.parser`` as postalite: ``parse_address(address, language=None, country=None)``."""

from __future__ import annotations

from postalite._core import parse_address as _parse_address

__all__ = ["parse_address"]


def parse_address(
    address: str, language: str | None = None, country: str | None = None
) -> list[tuple[str, str]]:
    """Labelled components of ``address``, in input order: ``[(value, label)]``, as pypostal.

    ``country`` (an ISO code) is a hint for the ten launch countries; ``language`` is accepted
    and unused, as postalite detects the format itself.
    """
    return _parse_address(address, language=language, country=country)
