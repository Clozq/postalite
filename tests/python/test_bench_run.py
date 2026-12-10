"""T4: a result file records versions, machine, date, set hashes and seed; skipped tools say why."""

from __future__ import annotations

import json
from pathlib import Path

from bench.evalset import Record, file_sha256, write
from bench.run import collect, markdown
from bench.run import write as write_result
from bench.runners.base import Pair, Runner

RECORDS = [
    Record(
        "id18",
        "US",
        "12 Main St, Austin, TX 78701",
        {
            "house_number": "12",
            "road": "Main St",
            "city": "Austin",
            "state": "TX",
            "postcode": "78701",
        },
        "test",
        "CC0",
    ),
    Record(
        "id77",
        "US",
        "9 Oak Ave, Waco, TX 76701",
        {
            "house_number": "9",
            "road": "Oak Ave",
            "city": "Waco",
            "state": "TX",
            "postcode": "76701",
        },
        "test",
        "CC0",
    ),
]


class Oracle(Runner):
    """Answers the first record right and the second with a wrong road."""

    name = "oracle"

    def available(self) -> bool:
        return True

    def version(self) -> str:
        return "oracle 1.0"

    def install_bytes(self) -> int:
        return 1234

    def parse(self, text: str) -> list[Pair]:
        r = next(r for r in RECORDS if r.input == text)
        pairs = [(v, k) for k, v in r.components.items()]
        return pairs if r.id == "id18" else [(v if k != "road" else "Oak", k) for v, k in pairs]


class Missing(Oracle):
    name = "missing"

    def available(self) -> bool:
        return False


def test_result_file_records_its_context(tmp_path: Path) -> None:
    eval_path = tmp_path / "us" / "eval.jsonl"
    write(eval_path, RECORDS)
    result = collect([Oracle(), Missing()], [eval_path], None, 7, "test", in_process=True)

    assert result["seed"] == 7
    assert result["date"].endswith("Z")
    assert {"os", "cpu", "cpu_count", "ram_bytes", "python"} <= set(result["machine"])
    assert result["sets"] == [{"name": "us/eval", "sha256": file_sha256(eval_path), "records": 2}]
    assert result["tools"]["missing"] == {"status": "skipped", "reason": "not installed"}

    oracle = result["tools"]["oracle"]
    assert oracle["version"] == "oracle 1.0" and oracle["install_bytes"] == 1234
    scored = oracle["sets"]["us/eval"]
    assert scored["records"] == 2 and scored["exact_match"] == 0.5
    assert scored["labels"]["road"]["tp"] == 1 and scored["labels"]["road"]["fp"] == 1
    assert scored["labels"]["house_number"]["f1"] == 1.0

    json_path, md_path = write_result(result, tmp_path / "results")
    assert json_path.name.endswith("-test.json")
    assert json.loads(json_path.read_text(encoding="utf-8"))["seed"] == 7
    table = md_path.read_text(encoding="utf-8")
    assert "| oracle | oracle 1.0 |" in table and "missing | skipped" in table
    assert markdown(result) == table


def test_label_absent_from_set_shows_false_positives() -> None:
    from bench.run import _label_cell

    assert _label_cell({"tp": 0, "fn": 0, "fp": 1, "f1": 0.0}) == "1 fp"
    assert _label_cell({"tp": 3, "fn": 1, "fp": 0, "f1": 0.857}) == "0.857"
    assert _label_cell(None) == ""


def test_budgets_fail_the_run_when_broken() -> None:
    """Budgets are tests: postalite past 50 MB or 1 ms p50 is reported; others are not judged."""
    from bench.run import budget_failures

    def result(size: int, p50: float) -> dict[str, object]:
        sets = {"us/eval": {"latency_ms": {"p50": p50, "p95": p50}}}
        tool = {"status": "ok", "install_bytes": size, "sets": sets}
        return {"tools": {"postalite": tool, "libpostal": {**tool, "install_bytes": 2 * 10**9}}}

    assert budget_failures(result(12_000_000, 0.01)) == []
    assert budget_failures(result(60_000_000, 0.01)) == ["install size 60.0 MB > 50 MB"]
    assert budget_failures(result(12_000_000, 1.5)) == ["us/eval: p50 1.500 ms > 1.0 ms"]
    skipped = {"tools": {"postalite": {"status": "skipped", "reason": "not installed"}}}
    assert budget_failures(skipped) == ["postalite was not measured (skipped: not installed)"]
    assert budget_failures({"tools": {"libpostal": {"status": "ok"}}}) == []


def test_optional_labels_are_scored_only_where_present() -> None:
    from bench.evalset import LABELS, Record, scored_labels

    plain = Record("a", "US", "x", {"road": "Main St"}, "s", "l")
    district = Record("b", "BR", "x", {"road": "Rua A", "suburb": "Centro"}, "s", "l")
    assert scored_labels([plain]) == LABELS
    assert scored_labels([plain, district]) == (*LABELS, "suburb")
