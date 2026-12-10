import re
from pathlib import Path

import postalite


def test_version_matches_the_crate(root: Path) -> None:
    cargo = (root / "Cargo.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', cargo, re.MULTILINE)
    assert match is not None
    assert postalite.__version__ == match.group(1)


def test_every_package_has_the_same_version(root: Path) -> None:
    """F12 T5: the crates, the Python package and the npm package release together."""
    import json

    cargo = (root / "Cargo.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', cargo, re.MULTILINE)
    assert match is not None
    npm = json.loads((root / "bindings/node/package.json").read_text(encoding="utf-8"))
    lock = json.loads((root / "bindings/node/package-lock.json").read_text(encoding="utf-8"))
    assert npm["version"] == lock["version"] == lock["packages"][""]["version"] == match.group(1)
