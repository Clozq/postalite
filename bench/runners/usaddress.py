"""usaddress (US only). Each of its US-standard tags maps to one libpostal label."""

from __future__ import annotations

import importlib.metadata as md
import importlib.util
from collections.abc import Sequence
from typing import Any

from bench.runners.base import Pair, Runner, dist_bytes, dist_closure, map_tags

#: usaddress tag -> libpostal label.
#: Tags not listed (IntersectionSeparator, CornerOf, NotAddress) are dropped.
USADDRESS_LABELS: dict[str, str] = {
    "AddressNumberPrefix": "house_number",
    "AddressNumber": "house_number",
    "AddressNumberSuffix": "house_number",
    "StreetNamePreModifier": "road",
    "StreetNamePreDirectional": "road",
    "StreetNamePreType": "road",
    "StreetName": "road",
    "StreetNamePostType": "road",
    "StreetNamePostDirectional": "road",
    "StreetNamePostModifier": "road",
    "OccupancyType": "unit",
    "OccupancyIdentifier": "unit",
    "SubaddressType": "unit",
    "SubaddressIdentifier": "unit",
    "BuildingName": "house",
    "LandmarkName": "house",
    "Recipient": "house",
    "PlaceName": "city",
    "StateName": "state",
    "ZipCode": "postcode",
    "ZipPlus4": "postcode",
    "CountryName": "country",
    "USPSBoxType": "po_box",
    "USPSBoxID": "po_box",
    "USPSBoxGroupType": "po_box",
    "USPSBoxGroupID": "po_box",
}


def map_usaddress(tokens: Sequence[tuple[str | None, str]]) -> list[Pair]:
    return map_tags(tokens, USADDRESS_LABELS)


class UsaddressRunner(Runner):
    name = "usaddress"
    countries = frozenset({"US"})

    def __init__(self) -> None:
        self._parse: Any = None

    def available(self) -> bool:
        return importlib.util.find_spec("usaddress") is not None

    def version(self) -> str:
        return f"usaddress {md.version('usaddress')}"

    def install_bytes(self) -> int:
        return dist_bytes(dist_closure("usaddress"))

    def setup(self) -> None:
        import usaddress  # type: ignore[import-not-found,unused-ignore]

        self._parse = usaddress.parse
        self._parse("1 Main St")

    def parse(self, text: str) -> list[Pair]:
        if self._parse is None:
            self.setup()
        return map_usaddress(self._parse(text))
