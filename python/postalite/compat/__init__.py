"""libpostal (pypostal) compatibility: the same import paths under ``postalite.compat``.

Replace ``from postal.parser import parse_address`` with
``from postalite.compat.parser import parse_address``, and ``from postal.expand import
expand_address`` with ``from postalite.compat.expand import expand_address``; the calls stay the
same. libpostal options postalite does not implement are accepted and ignored (see
``postalite.compat.expand.IGNORED_OPTIONS``).
"""

from postalite.compat import expand, parser

__all__ = ["expand", "parser"]
