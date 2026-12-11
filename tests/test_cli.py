"""The command-line entry point the README documents.

``solution/scripts/dedup_cli.py`` is what a buyer runs first, so its contract is
tested like any other public surface: argument handling, the cross-file run, the
``--perf`` mode and the documented exit codes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPTS = PROJECT / "solution" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import dedup_cli  # noqa: E402

ROWS_40 = str(PROJECT / "solution" / "fixtures" / "companies_40.json")
CRM_20 = str(PROJECT / "solution" / "fixtures" / "crm_existing_20.json")
ROWS_10K = str(PROJECT / "solution" / "fixtures" / "companies_10000.json")


def test_cli_intra_file_run(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """``--input`` alone runs the intra-file pass and writes the JSON payload."""
    out = tmp_path / "groups.json"
    code = dedup_cli.main(["--input", ROWS_40, "--out", str(out)])
    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["ok"] is True
    assert payload["input_rows"] == 40
    assert payload["crm_rows"] == 0
    assert len(payload["groups"]) == 7
    assert payload["import_issues"], "import_issue rows must be produced for the adjudication screen"
    assert {issue["code"] for issue in payload["import_issues"]} == {"DUP_SUSPECT"}
    assert all(issue["group_id"] for issue in payload["import_issues"])


def test_cli_cross_file_run(tmp_path: Path) -> None:
    """``--crm`` adds the CRM side: more groups, and every one of them renders."""
    out = tmp_path / "cross.json"
    assert dedup_cli.main(["--input", ROWS_40, "--crm", CRM_20, "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["crm_rows"] == 20
    assert len(payload["groups"]) > 7
    assert any(member.startswith("sys:") for group in payload["groups"] for member in group["members"])
    for group in payload["groups"]:
        assert group["suggested_action"] in {"update", "review"}
        assert group["suggested_master"] in group["members"]


def test_cli_perf_mode(tmp_path: Path) -> None:
    """``--perf`` measures the 10 000-row file and reports a time inside the budget."""
    out = tmp_path / "perf.json"
    assert dedup_cli.main(["--perf", "--input", ROWS_10K, "--runs", "1", "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["rows"] == 10_000
    assert payload["ok"] is True
    assert payload["elapsed_seconds"] < payload["budget_seconds"]


def test_cli_missing_input_exits_2(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """A missing input file is a usage error (exit 2), not a crash."""
    assert dedup_cli.main(["--input", str(tmp_path / "nope.json")]) == 2
    printed = json.loads(capsys.readouterr().out)
    assert printed["ok"] is False


def test_cli_missing_crm_exits_2(tmp_path: Path) -> None:
    """A missing CRM file is a usage error too."""
    assert dedup_cli.main(["--input", ROWS_40, "--crm", str(tmp_path / "nope.json")]) == 2


def test_cli_rejects_a_non_array_input(tmp_path: Path) -> None:
    """An input file that is neither an array nor an object with ``rows`` exits 2."""
    bad = tmp_path / "bad.json"
    bad.write_text('"not a list"', encoding="utf-8")
    assert dedup_cli.main(["--input", str(bad)]) == 2


def test_cli_reads_configuration_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``IMPORT_DEDUP_AUTO_TIER2`` changes the reported config and the actions."""
    monkeypatch.setenv("IMPORT_DEDUP_AUTO_TIER2", "true")
    out = tmp_path / "env.json"
    assert dedup_cli.main(["--input", ROWS_40, "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["config"]["auto_tier2"] is True
    tier2 = [group for group in payload["groups"] if group["tier"] == 2]
    assert tier2 and all(group["suggested_action"] == "update" for group in tier2)
    tier3 = [group for group in payload["groups"] if group["tier"] == 3]
    assert tier3 and all(group["suggested_action"] == "review" for group in tier3)
