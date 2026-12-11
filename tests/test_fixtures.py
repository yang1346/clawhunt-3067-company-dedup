"""Fixture tests: the shipped data set, its expected answers, and the sample contract.

The ticket asks for a fictional test dataset that contains a sample of **each
tier**.  This module proves that claim mechanically instead of asserting it in
prose:

* ``test_fixture_40_rows_profile`` - exactly 40 rows, tier 1 / 2 / 3 samples all
  present, near-miss negatives present;
* ``test_fixture_expected_answers_reproduce`` - a fresh run over
  ``companies_40.json`` reproduces ``companies_40_expected_groups.json`` field by
  field (group id, tier, score, members, master, action, warnings);
* ``test_fixture_expected_answers_cover_every_row`` - every row is either in a
  group or listed as an expected singleton, so no row is silently dropped;
* ``test_fixture_is_fictional`` - names come from the fictional vocabulary and
  every phone is in the placeholder block.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from p3067 import find_company_duplicates
from p3067.samples import NEGATIVE_PAIRINGS, ROWS, USCC_CONFLICT_ROW_NUMBERS

PROJECT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT / "solution" / "fixtures"

#: A name is fictional when it *contains* one of these invented morphemes; the
#: region name may come first ("南京虚构海川供应链有限公司"), which is realistic.
FICTIONAL_STEMS = ("示例", "样例", "虚构", "示范", "测试", "沙盘", "样张", "蓝本")

#: The only telephone shape the shipped fixtures may use: the fictional
#: ``1380000xxxx`` block (middle four digits zero), which cannot be dialled and
#: is recognisably synthetic.
PHONE_PLACEHOLDER = re.compile(r"1380000\d{4}\Z")


@pytest.fixture(scope="module", name="dataset")
def fixture_dataset() -> list[dict]:
    """The committed 40-row dataset."""
    return json.loads((FIXTURES / "companies_40.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module", name="expected")
def fixture_expected() -> dict:
    """The committed expected answers."""
    return json.loads((FIXTURES / "companies_40_expected_groups.json").read_text(encoding="utf-8"))


def test_fixture_40_rows_profile(dataset: list[dict]) -> None:
    """The file holds 40 rows and contains a sample of every tier plus negatives."""
    assert len(dataset) == 40
    assert len({row["row_no"] for row in dataset}) == 40
    groups = find_company_duplicates(dataset)
    tiers = {group.tier for group in groups}
    assert tiers == {1, 2, 3}, f"expected tier 1, 2 and 3 samples, got {tiers}"

    # tier 1 with an identical name AND tier 1 with a name conflict
    tier1 = [group for group in groups if group.tier == 1]
    assert any(group.warnings == [] for group in tier1)
    assert any("USCC_NAME_CONFLICT" in group.warnings for group in tier1)

    # tier 2 both with and without a usable USCC on either side
    assert len([group for group in groups if group.tier == 2]) >= 2

    # tier 3 by phone AND by 工位号
    tier3 = [group for group in groups if group.tier == 3]
    assert len(tier3) == 2
    reasons = " ".join(group.reason for group in tier3)
    assert "联系电话" in reasons and "工位号" in reasons

    # near-miss negatives really stay out of every group
    grouped = {member for group in groups for member in group.members}
    for left, right in NEGATIVE_PAIRINGS:
        assert f"row:{left}" not in grouped, f"row {left} was expected to stay ungrouped"
        assert f"row:{right}" not in grouped, f"row {right} was expected to stay ungrouped"


def test_fixture_expected_answers_reproduce(dataset: list[dict], expected: dict) -> None:
    """A fresh run reproduces the committed expected answers, row of the answer file by row."""
    actual = [group.as_dict() for group in find_company_duplicates(dataset)]
    assert len(actual) == len(expected["groups"]), (
        f"expected {len(expected['groups'])} groups, got {len(actual)}"
    )
    for got, want in zip(actual, expected["groups"], strict=True):
        for field in ("group_id", "tier", "members", "member_indexes", "suggested_master", "suggested_action", "warnings"):
            assert got[field] == want[field], f"{want['group_id']}.{field}: {got[field]!r} != {want[field]!r}"
        assert got["score"] == pytest.approx(want["score"])


def test_fixture_expected_answers_cover_every_row(dataset: list[dict], expected: dict) -> None:
    """Every row is accounted for: inside a group, or a documented singleton."""
    grouped = {member for group in expected["groups"] for member in group["members"]}
    all_ids = {f"row:{row['row_no']}" for row in dataset}
    assert grouped <= all_ids
    assert expected["total_rows_accounted_for"] == len(dataset)
    singletons = sorted(all_ids - grouped)
    assert len(singletons) + len(grouped) == len(dataset)
    # the near-miss pairs must be inside the singleton set
    for left, right in NEGATIVE_PAIRINGS:
        assert f"row:{left}" in singletons and f"row:{right}" in singletons


def test_fixture_conflict_rows_are_the_documented_pair(dataset: list[dict], expected: dict) -> None:
    """The USCC_NAME_CONFLICT group is exactly the pair the module documents."""
    by_number = {row["row_no"]: row for row in dataset}
    left, right = (by_number[n] for n in USCC_CONFLICT_ROW_NUMBERS)
    assert left["uscc"] == right["uscc"]
    assert left["name"] != right["name"]
    conflict_groups = [g for g in expected["groups"] if "USCC_NAME_CONFLICT" in g["warnings"]]
    assert len(conflict_groups) == 1
    assert sorted(conflict_groups[0]["members"]) == sorted(f"row:{n}" for n in USCC_CONFLICT_ROW_NUMBERS)


def test_fixture_is_fictional(dataset: list[dict]) -> None:
    """Every name carries a fictional stem; every phone is from the placeholder block."""
    for row in dataset:
        assert any(stem in row["name"] for stem in FICTIONAL_STEMS), row["name"]
        phone = row.get("phone") or ""
        if phone:
            # 1380000xxxx: the middle four digits are always zero, which is what
            # makes the value recognisably synthetic (and is the shape the
            # delivery quality gate whitelists).
            assert PHONE_PLACEHOLDER.fullmatch(phone), f"phone {phone!r} is outside the placeholder block"
    assert ROWS == dataset


def test_crm_fixture_is_fictional_and_overlaps_each_tier() -> None:
    """The CRM fixture is fictional and produces cross-file hits (tier 1 and tier 2)."""
    crm = json.loads((FIXTURES / "crm_existing_20.json").read_text(encoding="utf-8"))
    assert len(crm) == 20
    for record in crm:
        assert record["id"] and record["org_id"]
        assert any(stem in record["name"] for stem in FICTIONAL_STEMS), record["name"]
        if record.get("phone"):
            assert PHONE_PLACEHOLDER.fullmatch(record["phone"]), record["phone"]
    groups = find_company_duplicates(ROWS, crm_query=crm)
    cross = [group for group in groups if any(member.startswith("sys:") for member in group.members)]
    # every tier is reachable across files: on its own, or as a tier that bound a
    # member into a stronger group (reported in ``tiers_supporting``)
    reached = {level for group in cross for level in group.tiers_supporting}
    assert reached == {1, 2, 3}, f"each tier must be reachable across files, got {reached}"
    assert any(group.tier == 1 and "USCC_NAME_CONFLICT" in group.warnings for group in cross)
    # a group is decided by its strongest tier: no cross-file group with tier 3
    # can be auto-linked
    assert all(group.suggested_action == "review" for group in cross if group.tier == 3)
    # tenant isolation also holds across files: crm-20 duplicates import row 1'
    # name and USCC but belongs to another tenant, so it may only group with
    # members of its own tenant (row 40) - never with row 1.
    for group in groups:
        if "sys:crm-20" not in group.members:
            continue
        assert "row:1" not in group.members and "row:2" not in group.members
        assert "row:40" in group.members


def test_expected_answer_file_is_not_stale(dataset: list[dict], expected: dict) -> None:
    """The answer file's config block matches the config the tests run with."""
    assert expected["config"] == {"auto_tier2": False, "similarity_threshold": 0.85}
    assert expected["input_rows"] == len(dataset)
    assert expected["tier_counts"] == {"1": 2, "2": 3, "3": 2}
