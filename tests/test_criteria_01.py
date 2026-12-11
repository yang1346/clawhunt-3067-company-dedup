"""Acceptance criterion #1 - same USCC, different names ⇒ one group + USCC_NAME_CONFLICT.

Ticket wording (verbatim)::

    1. 信用代码相同但名称不同的两行被分到同一组且出现 USCC_NAME_CONFLICT（测试断言）

The test is split into three checks so a reviewer can see each half of the
claim proven separately: the rows really land in *one* group, the group really
carries the warning, and the suggested action really is ``update`` (the ticket
says such rows are linked as an update on import).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from p3067 import find_company_duplicates
from p3067.dedup import DedupConfig, row_match_key
from p3067.samples import ROWS, USCC_CONFLICT_ROW_NUMBERS

PROJECT = Path(__file__).resolve().parents[1]


def _rows_by_number(low: int, high: int) -> list[dict]:
    """Return the two sample rows whose ``row_no`` are ``low`` and ``high``."""
    indexed = {row["row_no"]: row for row in ROWS}
    return [dict(indexed[low]), dict(indexed[high])]


def _group_of(groups, member_id: str):
    """Return the group that contains ``member_id`` (``None`` when ungrouped)."""
    for group in groups:
        if member_id in group.members:
            return group
    return None


@pytest.fixture(name="conflict_pair")
def fixture_conflict_pair() -> list[dict]:
    """The sample pair with one valid USCC and two different names."""
    return _rows_by_number(*USCC_CONFLICT_ROW_NUMBERS)


def test_criteria_01_same_uscc_different_name(conflict_pair: list[dict]) -> None:
    """Criterion #1: the two rows share ONE group that carries USCC_NAME_CONFLICT → update."""
    left, right = conflict_pair
    assert left["uscc"] == right["uscc"], "the fixture must give both rows the same USCC"
    assert left["name"] != right["name"], "the fixture must give the rows different names"
    assert row_match_key(left) != row_match_key(right), "the names must fold to different match keys"

    groups = find_company_duplicates(conflict_pair, config=DedupConfig(auto_tier2=False))

    # --- 1a. exactly one group, and it holds exactly these two rows ---------
    assert len(groups) == 1, f"expected a single group, got {[g.as_dict() for g in groups]}"
    group = groups[0]
    left_id, right_id = f"row:{left['row_no']}", f"row:{right['row_no']}"
    assert sorted(group.members) == sorted([left_id, right_id])
    assert group.tier == 1
    assert group.score == 1.0

    # --- 1b. the conflicts list really contains USCC_NAME_CONFLICT ----------
    assert "USCC_NAME_CONFLICT" in group.warnings
    assert group.uscc_conflict is True

    # --- 1c. such rows are linked as an UPDATE on import -------------------
    assert group.suggested_action == "update"

    # --- and the same claim holds for the shipped 40-row sample ------------
    sample_groups = find_company_duplicates(ROWS)
    sample_group = _group_of(sample_groups, left_id)
    assert sample_group is not None, "the conflict pair must be grouped inside the 40-row sample too"
    assert right_id in sample_group.members
    assert "USCC_NAME_CONFLICT" in sample_group.warnings
    assert sample_group.suggested_action == "update"


def test_criteria_01_conflict_warning_requires_different_names() -> None:
    """Control: identical names + identical USCC must NOT raise USCC_NAME_CONFLICT."""
    rows = [dict(row) for row in ROWS if row["row_no"] in (1, 2)]
    assert row_match_key(rows[0]) == row_match_key(rows[1])
    group = find_company_duplicates(rows)[0]
    assert group.tier == 1
    assert group.warnings == [], f"unexpected warnings {group.warnings}"
    assert group.uscc_conflict is False
    assert group.suggested_action == "update"


def test_criteria_01_expected_answer_file_records_the_conflict() -> None:
    """The committed expected-answer file describes the same single-group outcome."""
    path = PROJECT / "solution" / "fixtures" / "companies_40_expected_groups.json"
    expected = json.loads(path.read_text(encoding="utf-8"))
    groups = [g for g in expected["groups"] if "USCC_NAME_CONFLICT" in g["warnings"]]
    assert len(groups) == 1, "the answer file must contain exactly one USCC_NAME_CONFLICT group"
    group = groups[0]
    assert sorted(group["members"]) == sorted(f"row:{n}" for n in USCC_CONFLICT_ROW_NUMBERS)
    assert group["suggested_action"] == "update"
    assert group["tier"] == 1
