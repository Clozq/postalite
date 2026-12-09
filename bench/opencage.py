"""Write an address the way OpenCage's address-formatting templates do, for the independent sets.

Only the parts of the template language the ten launch countries use: ``{{{name}}}`` values,
``{{#first}} a || b {{/first}}`` (the first non-empty choice), the per-country ``replace`` rules
on component values, the cleanup every OpenCage formatter applies, and ``postformat_replace``.
Lines are joined with ", " as a person writes an address on one line. Steps that would change a
value into something else (state names to codes, adding the country) are left out, so each value
is still in the text and can be scored.

Templates: ``bench/data/opencage/worldwide.yaml`` (MIT, see LICENSE there and bench/README.md).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

TEMPLATES = Path(__file__).resolve().parent / "data" / "opencage" / "worldwide.yaml"

# Our label -> the template's name for it, per country (states are already codes in these).
STATE_AS_CODE = {"US", "CA", "AU", "BR"}

_VALUE = re.compile(r"\{\{\{(\w+)\}\}\}")
_FIRST = re.compile(r"\{\{#first\}\}(.*?)\{\{/first\}\}", re.S)


@lru_cache(maxsize=1)
def _config() -> dict[str, Any]:
    with TEMPLATES.open(encoding="utf-8") as f:
        loaded: dict[str, Any] = yaml.safe_load(f)
    return loaded


def country_rules(country: str) -> dict[str, Any]:
    """The template block for an ISO country code, or the default block."""
    config = _config()
    rules: dict[str, Any] = config.get(country.upper()) or config["default"]
    return rules


def template_names(components: dict[str, str], country: str) -> dict[str, str]:
    """Our components under the names the templates use."""
    out: dict[str, str] = {}
    cc = country.upper()
    for label, value in components.items():
        if label == "state":
            if cc in STATE_AS_CODE:
                out["state_code"] = value
            elif cc == "IT":
                out["county_code"] = value
            else:
                out["state"] = value
        elif label == "unit":
            continue  # no template writes a unit
        else:
            out[label] = value
    return out


def apply_replace(values: dict[str, str], rules: list[list[str]]) -> dict[str, str]:
    """OpenCage ``replace``: ``"name=pattern"`` applies to one component, a bare pattern to all."""
    out = dict(values)
    for pattern, replacement in rules:
        name, sep, rest = pattern.partition("=")
        if sep and re.fullmatch(r"\w+", name):
            if name in out:
                out[name] = re.sub(rest, replacement, out[name])
        else:
            for key in out:
                out[key] = re.sub(pattern, replacement, out[key])
    return {k: v.strip() for k, v in out.items() if v.strip()}


def _has_minimum(values: dict[str, str]) -> bool:
    return "road" in values or "postcode" in values


def _fill(template: str, values: dict[str, str]) -> str:
    def first(match: re.Match[str]) -> str:
        for choice in match.group(1).split("||"):
            text = _VALUE.sub(lambda m: values.get(m.group(1), ""), choice).strip()
            if text:
                return text
        return ""

    text = _FIRST.sub(first, template)
    return _VALUE.sub(lambda m: values.get(m.group(1), ""), text)


def _clean(text: str) -> str:
    """OpenCage's reference cleanup, line by line; then repeated lines are dropped."""
    text = re.sub(r"[},\s]+$", "", text)
    text = re.sub(r"^[,\s]+", "", text)
    text = re.sub(r"^- ", "", text, flags=re.M)
    text = re.sub(r"[ \t]+-[ \t]*$", "", text, flags=re.M)  # the same, for a missing last value
    text = re.sub(r",\s*,", ", ", text)
    text = re.sub(r"[ \t]+,[ \t]+", ", ", text)
    text = re.sub(r"[ \t][ \t]+", " ", text)
    text = re.sub(r"[ \t]\n", "\n", text)
    text = re.sub(r"\n,", "\n", text)
    text = re.sub(r",,+", ",", text)
    text = re.sub(r",\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n\n+", "\n", text)
    lines: list[str] = []
    for line in text.split("\n"):
        line = line.strip().strip(",").strip()
        if line and line not in lines:
            lines.append(line)
    return "\n".join(lines)


def _perl_replacement(replacement: str) -> str:
    return re.sub(r"\$(\d)", r"\\\1", replacement)


def render(components: dict[str, str], country: str) -> tuple[str, dict[str, str]]:
    """The one-line address and the components as they appear in it (after ``replace``)."""
    rules = country_rules(country)
    values = apply_replace(template_names(components, country), rules.get("replace") or [])
    template = rules["address_template"]
    if not _has_minimum(values) and rules.get("fallback_template"):
        template = rules["fallback_template"]
    text = _clean(_fill(template, values))
    for pattern, replacement in rules.get("postformat_replace") or []:
        text = re.sub(pattern, _perl_replacement(replacement), text)
    text = _clean(text)
    state_name = next(iter(template_names({"state": "-"}, country)))
    shown: dict[str, str] = {}
    for name, value in values.items():
        label = "state" if name == state_name else name
        # a postformat rule may have rewritten the value in the text (BR "28360000" -> "28360-000")
        for pattern, replacement in rules.get("postformat_replace") or []:
            if "\\n" not in pattern and "\n" not in pattern:
                value = re.sub(pattern, _perl_replacement(replacement), value)
        shown[label] = value
    return text.replace("\n", ", "), shown
