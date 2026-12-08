from pathlib import Path

import yaml


def test_license_is_apache_2(root: Path) -> None:
    text = (root / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in text
    assert "Version 2.0, January 2004" in text


def test_notice_has_a_data_sources_section(root: Path) -> None:
    assert "Data sources" in (root / "NOTICE").read_text(encoding="utf-8")


def test_ci_runs_make_check_on_three_systems(root: Path) -> None:
    ci = yaml.safe_load((root / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    job = ci["jobs"]["check"]
    assert set(job["strategy"]["matrix"]["os"]) == {
        "ubuntu-latest",
        "macos-latest",
        "windows-latest",
    }
    assert any("make check" in str(step.get("run", "")) for step in job["steps"])


def test_every_package_ships_license_and_notice(root: Path) -> None:
    for package in [root, root / "crates/postalite-core"]:
        for name in ["LICENSE", "NOTICE"]:
            assert (package / name).is_file(), f"{package.name} is missing {name}"


def test_dictionaries_carry_provenance(root: Path) -> None:
    files = sorted((root / "crates/postalite-core/data/dictionaries/en").glob("*.txt"))
    assert files
    for f in files:
        head = f.read_text(encoding="utf-8").splitlines()[:2]
        assert head[0].startswith("# source: https://github.com/openvenues/libpostal/"), f.name
        assert "MIT" in head[1], f.name
    assert (root / "crates/postalite-core/data/dictionaries/LICENSE.libpostal").is_file()
    assert "libpostal" in (root / "NOTICE").read_text(encoding="utf-8")


APPROVED_SOURCES = [
    "National Address Database",
    "OpenAddresses",
    "National Address Register",
    "Open Database of Addresses",
    "G-NAF",
    "Base Adresse Nationale",
    "CartoCiudad",
    "Catastro",
    "ANNCSU",
    "Datenlizenz Deutschland",
    "CNEFE",
    "OS Open Names",
    "Code-Point Open",
    "Pincode Directory",
    "OpenStreetMap",
    "address-formatting",
]


def test_notice_names_every_approved_source(root: Path) -> None:
    notice = (root / "NOTICE").read_text(encoding="utf-8")
    missing = [s for s in APPROVED_SOURCES if s not in notice]
    assert not missing, f"NOTICE is missing {missing}"
    assert "Open Database License (ODbL)" in notice
    assert "published alongside it under the ODbL" in notice


def test_data_licences_page_has_table_rejections_and_model_licence(root: Path) -> None:
    page = (root / "DATA_LICENSES.md").read_text(encoding="utf-8")
    for country in [
        "| US |",
        "| GB |",
        "| CA |",
        "| AU |",
        "| FR |",
        "| ES |",
        "| IT |",
        "| DE |",
        "| IN |",
        "| BR |",
    ]:
        assert country in page, country
    assert "Rejected:" in page
    assert "## The model's licence" in page and "not legal advice" in page
