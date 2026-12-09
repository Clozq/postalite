"""``postal.expand`` as postalite: ``expand_address`` with pypostal's arguments and constants."""

from __future__ import annotations

from collections.abc import Sequence

from postalite._core import expand_address as _expand_address

__all__ = [
    "ADDRESS_ALL",
    "ADDRESS_ANY",
    "ADDRESS_CATEGORY",
    "ADDRESS_ENTRANCE",
    "ADDRESS_HOUSE_NUMBER",
    "ADDRESS_LEVEL",
    "ADDRESS_NAME",
    "ADDRESS_NEAR",
    "ADDRESS_NONE",
    "ADDRESS_PO_BOX",
    "ADDRESS_POSTAL_CODE",
    "ADDRESS_STAIRCASE",
    "ADDRESS_STREET",
    "ADDRESS_TOPONYM",
    "ADDRESS_UNIT",
    "IGNORED_OPTIONS",
    "expand_address",
]

# libpostal's address component flags, so code that passes them keeps working.
ADDRESS_NONE = 0
ADDRESS_ANY = 1 << 0
ADDRESS_NAME = 1 << 1
ADDRESS_HOUSE_NUMBER = 1 << 2
ADDRESS_STREET = 1 << 3
ADDRESS_UNIT = 1 << 4
ADDRESS_LEVEL = 1 << 5
ADDRESS_STAIRCASE = 1 << 6
ADDRESS_ENTRANCE = 1 << 7
ADDRESS_CATEGORY = 1 << 8
ADDRESS_NEAR = 1 << 9
ADDRESS_TOPONYM = 1 << 13
ADDRESS_POSTAL_CODE = 1 << 14
ADDRESS_PO_BOX = 1 << 15
ADDRESS_ALL = (1 << 16) - 1

_DEFAULT_COMPONENTS = (
    ADDRESS_NAME
    | ADDRESS_HOUSE_NUMBER
    | ADDRESS_STREET
    | ADDRESS_PO_BOX
    | ADDRESS_UNIT
    | ADDRESS_LEVEL
    | ADDRESS_ENTRANCE
    | ADDRESS_STAIRCASE
    | ADDRESS_POSTAL_CODE
)

#: libpostal options accepted for compatibility and ignored: postalite always cleans text one way
#: (Unicode form, lowercase, accents stripped, punctuation rules) and expands every component.
IGNORED_OPTIONS = (
    "address_components",
    "latin_ascii",
    "transliterate",
    "strip_accents",
    "decompose",
    "lowercase",
    "trim_string",
    "drop_parentheticals",
    "replace_numeric_hyphens",
    "delete_numeric_hyphens",
    "split_alpha_from_numeric",
    "replace_word_hyphens",
    "delete_word_hyphens",
    "delete_final_periods",
    "delete_acronym_periods",
    "drop_english_possessives",
    "delete_apostrophes",
    "expand_numex",
    "roman_numerals",
)


def expand_address(  # pypostal's signature, kept whole
    address: str,
    languages: Sequence[str] | None = None,
    address_components: int = _DEFAULT_COMPONENTS,
    latin_ascii: bool = True,
    transliterate: bool = True,
    strip_accents: bool = True,
    decompose: bool = True,
    lowercase: bool = True,
    trim_string: bool = True,
    drop_parentheticals: bool = True,
    replace_numeric_hyphens: bool = False,
    delete_numeric_hyphens: bool = False,
    split_alpha_from_numeric: bool = True,
    replace_word_hyphens: bool = True,
    delete_word_hyphens: bool = True,
    delete_final_periods: bool = True,
    delete_acronym_periods: bool = True,
    drop_english_possessives: bool = True,
    delete_apostrophes: bool = True,
    expand_numex: bool = True,
    roman_numerals: bool = True,
) -> list[str]:
    """Normalized forms of ``address``, as pypostal: a list of strings, the most likely first.

    ``languages`` (ISO codes) picks the abbreviation dictionaries; every other option is
    accepted and ignored (``IGNORED_OPTIONS``).
    """
    if isinstance(languages, str):  # "en" as well as ["en"]
        languages = [languages]
    return _expand_address(address, list(languages) if languages is not None else None)
