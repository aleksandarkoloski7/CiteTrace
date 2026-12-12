"""Starter test: the repo layout exists and the sample report matches the contract."""

import json
from pathlib import Path

from jsonschema import validate

ROOT = Path(__file__).resolve().parent.parent


def test_folders_exist():
    for name in ("backend", "frontend", "pipeline", "docs"):
        assert (ROOT / name).is_dir(), f"missing folder: {name}/"


def test_sample_report_matches_schema():
    schema = json.loads((ROOT / "docs" / "report.schema.json").read_text())
    report = json.loads((ROOT / "docs" / "sample_report.json").read_text())
    validate(instance=report, schema=schema)


def test_sample_report_summary_counts_are_consistent():
    report = json.loads((ROOT / "docs" / "sample_report.json").read_text())
    refs = report["references"]
    summary = report["summary"]
    assert summary["total"] == len(refs)
    for verdict in ("green", "yellow", "red"):
        assert summary[verdict] == sum(r["verdict"] == verdict for r in refs)


def test_pipeline_contract_has_four_functions():
    from pipeline import contract

    for fn in ("extract", "link", "validate", "check"):
        assert callable(getattr(contract, fn))
