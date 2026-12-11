"""Rule-ladder unit tests (tier 1 / tier 2 / tier 3 and the configuration).

These are the semantics the acceptance criteria build on, asserted one rule at
a time so a failure points at the rule rather than at the plumbing.  All names,
phones and codes are fictional (see ``p3067.samples``).
"""

from __future__ import annotations

import json

import pytest

from p3067 import (
    TIER3_SUGGESTED_ACTION,
    DedupConfig,
    duplicate_env_config,
    find_company_duplicates,
    tier1_uscc,
    tier2_match_key,
    tier3_similarity,
)
from p3067.dedup import classify_pair, row_match_key, row_phone, row_seat, row_uscc

SAME_USCC = "91310115MA1K2XAY8L"
OTHER_USCC = "91310115MA1K2XBY4X"
NO_ARGUMENTS = DedupConfig()


# --- tier 1 ---------------------------------------------------------------

def test_tier1_equal_valid_uscc_links() -> None:
    """Equal valid USCC + equal names ⇒ same entity, score 1.0, action update, no warning."""
    left = {"name": "示例晨光科技（上海）有限责任公司", "uscc": SAME_USCC}
    right = {"name": "上海示例晨光科技有限责任公司", "uscc": SAME_USCC}
    assert row_match_key(left) == row_match_key(right)
    result = tier1_uscc(left, right)
    assert result.same is True
    assert result.score == 1.0
    assert result.suggested_action == "update"
    assert result.conflicts == ()


def test_tier1_different_names_raise_conflict() -> None:
    """Equal valid USCC + different match keys ⇒ same entity plus USCC_NAME_CONFLICT."""
    left = {"name": "示例启明医疗器械有限公司", "uscc": SAME_USCC}
    right = {"name": "示例启明医疗控股有限公司", "uscc": SAME_USCC}
    assert row_match_key(left) != row_match_key(right)
    result = tier1_uscc(left, right)
    assert result.same is True
    assert result.conflicts == ("USCC_NAME_CONFLICT",)
    assert result.suggested_action == "update"
    assert result.score == 1.0


@pytest.mark.parametrize(
    "code",
    ["", "91310115MA1K2XAY8", "91310115MA1K2XAY8L9", "91310115MA1K2XAY8X", "aaaaaaaaaaaaaaaaaa"],
)
def test_tier1_ignores_invalid_or_shared_garbage_codes(code: str) -> None:
    """An invalid USCC never merges two rows, even when both sides carry the same string."""
    left = {"name": "示例晨光科技有限公司", "uscc": code}
    right = {"name": "示例晨光科技有限公司", "uscc": code}
    assert row_uscc(left) == ""
    assert tier1_uscc(left, right).same is False


def test_tier1_different_valid_codes_never_merge() -> None:
    """Two different valid codes are two different legal entities."""
    left = {"name": "示例晨光科技有限公司", "uscc": SAME_USCC}
    right = {"name": "示例晨光科技有限公司", "uscc": OTHER_USCC}
    assert tier1_uscc(left, right).same is False


# --- tier 2 ---------------------------------------------------------------

def test_tier2_manual_by_default() -> None:
    """Same match key + one side without USCC ⇒ score 0.9 and review by default."""
    left = {"name": "示例星火信息技术有限公司", "uscc": SAME_USCC}
    right = {"name": "示例星火信息技术有限责任公司", "uscc": ""}
    result = tier2_match_key(left, right, NO_ARGUMENTS)
    assert result.same is True
    assert result.score == 0.9
    assert result.suggested_action == "review"
    assert result.auto_linked is False
    assert result.warnings == ("TIER2_AUTO_DISABLED",)


def test_tier2_autolinks_only_when_enabled() -> None:
    """IMPORT_DEDUP_AUTO_TIER2=true flips tier 2 to update - and only tier 2."""
    left = {"name": "示例星火信息技术有限公司", "uscc": SAME_USCC}
    right = {"name": "示例星火信息技术有限责任公司", "uscc": ""}
    result = tier2_match_key(left, right, DedupConfig(auto_tier2=True))
    assert result.suggested_action == "update"
    assert result.auto_linked is True
    assert result.warnings == ()


def test_tier2_skips_pairs_that_both_have_valid_codes() -> None:
    """Two valid codes mean tier 1 territory - tier 2 must stay silent."""
    left = {"name": "示例星火信息技术有限公司", "uscc": SAME_USCC}
    right = {"name": "示例星火信息技术有限责任公司", "uscc": OTHER_USCC}
    assert tier2_match_key(left, right, DedupConfig(auto_tier2=True)).same is False


# --- tier 3 ---------------------------------------------------------------

def test_tier3_needs_similarity_and_a_shared_anchor() -> None:
    """Tier 3 fires on ratio ≥ 0.85 AND (same phone OR same seat), and only then."""
    left = {"name": "示例启明医疗器械有限公司", "uscc": SAME_USCC, "phone": "13800002001"}
    right = {"name": "示例启明医疗控股有限公司", "uscc": OTHER_USCC, "phone": "13800002001"}
    fired = tier3_similarity(left, right, NO_ARGUMENTS)
    assert fired.similar is True
    assert fired.ratio >= 0.85
    assert fired.shared_keys == ("phone",)
    assert fired.suggested_action == TIER3_SUGGESTED_ACTION == "review"

    # same similarity, but the phones differ -> no anchor -> no tier 3
    other_phone = {**right, "phone": "13800002002"}
    assert tier3_similarity(left, other_phone, NO_ARGUMENTS).similar is False

    # same phone, but the names are too different -> no tier 3
    very_different = {**right, "name": "样例南屏餐饮管理有限公司"}
    assert tier3_similarity(left, very_different, NO_ARGUMENTS).similar is False


def test_tier3_fires_on_seat_anchor_too() -> None:
    """A shared 工位号 is enough on its own."""
    left = {"name": "样例恒信物流有限公司", "uscc": SAME_USCC, "seat_no": "F-601"}
    right = {"name": "样例恒信物流发展有限公司", "uscc": OTHER_USCC, "seat_no": "f 601"}
    assert row_seat(left) == row_seat(right) == "F601"
    result = tier3_similarity(left, right, NO_ARGUMENTS)
    assert result.similar is True
    assert result.shared_keys == ("seat",)


# --- classifier used by the bulk path ------------------------------------

def test_classifier_agrees_with_the_single_pair_helpers() -> None:
    """``classify_pair`` (bulk path) and the tier helpers must not diverge."""
    cases = [
        # (key_a, key_b, uscc_a, uscc_b, phone_a, phone_b, seat_a, seat_b)
        ("示例晨光科技", "示例晨光科技", SAME_USCC, SAME_USCC, "", "", "", ""),
        ("示例晨光科技发展", "示例晨光科技发展控股", SAME_USCC, SAME_USCC, "", "", "", ""),
        ("示例星火信息技术", "示例星火信息技术", SAME_USCC, "", "", "", "", ""),
        ("示例启明医疗器械", "示例启明医疗控股", SAME_USCC, OTHER_USCC, "13800002001", "13800002001", "", ""),
        ("样例恒信物流", "样例恒信物流发展", SAME_USCC, OTHER_USCC, "", "", "F601", "F601"),
        ("示例长河能源", "样例南屏餐饮管理", SAME_USCC, OTHER_USCC, "13800002008", "13800002008", "", ""),
    ]
    for key_a, key_b, uscc_a, uscc_b, phone_a, phone_b, seat_a, seat_b in cases:
        expected = classify_pair(key_a, key_b, uscc_a, uscc_b, phone_a, phone_b, seat_a, seat_b, NO_ARGUMENTS)
        if uscc_a and uscc_b and uscc_a == uscc_b:
            assert expected is not None and expected[0] == 1
        elif key_a == key_b:
            assert expected is not None and expected[0] == 2
        elif phone_a and phone_a == phone_b or seat_a and seat_a == seat_b:
            similar = tier3_similarity(
                {"name": "x" + key_a, "uscc": uscc_a, "phone": phone_a, "seat_no": seat_a},
                {"name": "x" + key_b, "uscc": uscc_b, "phone": phone_b, "seat_no": seat_b},
                NO_ARGUMENTS,
            )
            assert (expected is None) is (not similar.similar)
        else:
            assert expected is None


# --- configuration --------------------------------------------------------

def test_env_config_defaults() -> None:
    """Defaults are exact: auto tier 2 off, threshold 0.85."""
    config = duplicate_env_config({})
    assert config.auto_tier2 is False
    assert config.similarity_threshold == 0.85
    assert config.issues == ()


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", " yes ", "y", "on", "t"])
def test_env_config_truthy_values(raw: str) -> None:
    """Every documented truthy spelling switches auto-linking on."""
    assert duplicate_env_config({"IMPORT_DEDUP_AUTO_TIER2": raw}).auto_tier2 is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "", "off", "maybe"])
def test_env_config_falsy_values(raw: str) -> None:
    """Anything else keeps it off - a typo must never enable auto-merging."""
    assert duplicate_env_config({"IMPORT_DEDUP_AUTO_TIER2": raw}).auto_tier2 is False


def test_env_config_invalid_threshold_falls_back_with_issue() -> None:
    """A malformed threshold falls back to 0.85 and is reported, never raised."""
    for raw in ("abc", "0", "1.5", "-0.2"):
        config = duplicate_env_config({"DEDUP_SIMILARITY_THRESHOLD": raw})
        assert config.similarity_threshold == 0.85
        assert config.issues, raw


def test_find_duplicates_reads_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without an injected config, the real environment variables drive the ladder."""
    rows = [
        {"row_no": 1, "name": "示例星火信息技术有限公司", "uscc": SAME_USCC},
        {"row_no": 2, "name": "示例星火信息技术有限责任公司", "uscc": ""},
    ]
    monkeypatch.setenv("IMPORT_DEDUP_AUTO_TIER2", "true")
    assert find_company_duplicates(rows)[0].suggested_action == "update"
    monkeypatch.setenv("IMPORT_DEDUP_AUTO_TIER2", "false")
    assert find_company_duplicates(rows)[0].suggested_action == "review"
    # an explicit config always wins over the environment
    assert find_company_duplicates(rows, config=DedupConfig(auto_tier2=True))[0].suggested_action == "update"


# --- input handling -------------------------------------------------------

def test_missing_row_numbers_are_assigned_from_position() -> None:
    """Rows without ``row_no`` are reported by their 1-based source position."""
    rows = [{"name": "示例示例科技有限公司"}, {"name": "示例示例科技有限公司"}]
    group = find_company_duplicates(rows)[0]
    assert group.members == ["row:1", "row:2"]


def test_empty_and_single_row_inputs() -> None:
    """Degenerate inputs return no groups instead of raising."""
    assert find_company_duplicates([]) == []
    assert find_company_duplicates([{"name": "示例唯一科技有限公司"}]) == []


def test_tenant_isolation() -> None:
    """Identical rows in two tenants never share a group."""
    rows = [
        {"row_no": 1, "name": "示例晨光科技有限公司", "uscc": SAME_USCC, "org_id": "org-a"},
        {"row_no": 2, "name": "示例晨光科技有限公司", "uscc": SAME_USCC, "org_id": "org-b"},
    ]
    assert find_company_duplicates(rows) == []


def test_groups_are_serialisable_and_ordered() -> None:
    """Every group serialises to plain JSON in (tier, -score, first member) order."""
    rows = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "solution" / "fixtures" / "companies_40.json").read_text(encoding="utf-8"))
    groups = find_company_duplicates(rows)
    payload = [group.as_dict() for group in groups]
    assert json.loads(json.dumps(payload, ensure_ascii=False)) == payload
    keys = [(group.tier, -group.score, group.members[0]) for group in groups]
    assert keys == sorted(keys)
    assert [group.group_id for group in groups] == [f"G-{i:04d}" for i in range(1, len(groups) + 1)]
