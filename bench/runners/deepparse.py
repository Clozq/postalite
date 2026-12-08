"""deepparse (BPEmb model, CPU, one thread). Its eight tags map onto libpostal labels."""

from __future__ import annotations

import importlib.metadata as md
import importlib.util
from collections.abc import Sequence
from typing import Any

from bench.runners.base import (
    Pair,
    Runner,
    dir_bytes,
    dist_bytes,
    dist_closure,
    env_path,
    map_tags,
    required_dirs,
)

#: deepparse tag -> libpostal label. EOS is dropped.
DEEPPARSE_LABELS: dict[str, str] = {
    "StreetNumber": "house_number",
    "StreetName": "road",
    "Orientation": "road",
    "Unit": "unit",
    "Municipality": "city",
    "Province": "state",
    "PostalCode": "postcode",
    "GeneralDelivery": "po_box",
}

MODEL = "bpemb"


def map_deepparse(tokens: Sequence[tuple[str | None, str]]) -> list[Pair]:
    return map_tags(tokens, DEEPPARSE_LABELS)


class DeepparseRunner(Runner):
    """``BENCH_DEEPPARSE_CACHE`` names the model folder; it is counted in the install size."""

    name = "deepparse"

    def __init__(self) -> None:
        self._parser: Any = None

    def available(self) -> bool:
        return importlib.util.find_spec("deepparse") is not None

    def version(self) -> str:
        return f"deepparse {md.version('deepparse')} ({MODEL}, torch {md.version('torch')})"

    def install_bytes(self) -> int | None:
        dirs = required_dirs("BENCH_DEEPPARSE_CACHE")
        if dirs is None:
            return None
        return dist_bytes(dist_closure("deepparse")) + dir_bytes(dirs[0])

    def setup(self) -> None:
        import torch  # type: ignore[import-not-found,unused-ignore]
        from deepparse.parser import AddressParser  # type: ignore[import-not-found,unused-ignore]

        torch.set_num_threads(1)
        cache = env_path("BENCH_DEEPPARSE_CACHE")
        kwargs: dict[str, Any] = {"model_type": MODEL, "device": "cpu"}
        if cache is not None:
            kwargs["cache_dir"] = str(cache)
        self._parser = AddressParser(**kwargs)
        self._parser("1 main st")

    def parse(self, text: str) -> list[Pair]:
        if self._parser is None:
            self.setup()
        parsed = self._parser(text)
        # Token-level and in reading order; to_list_of_tuples() groups by tag and loses the order.
        return map_deepparse(list(parsed.address_parsed_components))
