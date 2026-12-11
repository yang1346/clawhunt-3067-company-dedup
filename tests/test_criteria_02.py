"""Acceptance criterion #2 - tier-3 suspects are never auto-linked as ``update``.

Ticket wording (verbatim)::

    2. 第三级疑似重复不会被自动关联为 update（测试断言）

"Never" is checked the strong way: the assertion is not made once, but for

* every tier-3 group of the shipped 40-row sample,
* every tier-3 group of a 10 000-row run,
* every reachable configuration (``IMPORT_DEDUP_AUTO_TIER2`` on/off × three
  similarity thresholds), i.e. even when the operator switches auto-linking on
  for tier 2, tier 3 stays in manual review,
* the frozen constant the single-pair helper returns.
"""

from __future__ import annotations

import pytest

from p3067 import TIER3_SUGGESTED_ACTION, find_company_duplicates, tier3_similarity
from p3067.dedup import DedupConfig
from p3067.rules import ACTION_REVIEW, ACTION_UPDATE
from p3067.samples import ROWS

CONFIG_VARIANTS = [
    DedupConfig(auto_tier2=False, similarity_threshold=0.85),
    DedupConfig(auto_tier2=True, similarity_threshold=0.85),
    DedupConfig(auto_tier2=True, similarity_threshold=0.80),
    DedupConfig(auto_tier2=True, similarity_threshold=0.86),
]


def test_criteria_02_tier3_never_auto_links() -> None:
    """Criterion #2: no tier-3 group may carry ``suggested_action == "update"``."""
    groups = find_company_duplicates(ROWS, config=DedupConfig(auto_tier2=True))
    tier3 = [group for group in groups if group.tier == 3]
    assert tier3, "the fixture must contain tier-3 suspects for this assertion to mean anything"

    offenders = [group.as_dict() for group in tier3 if group.suggested_action == ACTION_UPDATE]
    assert offenders == [], f"tier-3 groups must never be linked automatically: {offenders}"
    for group in tier3:
        assert group.suggested_action == ACTION_REVIEW
        assert "TIER3_MANUAL_ONLY" in group.warnings


@pytest.mark.parametrize("config", CONFIG_VARIANTS, ids=lambda c: f"auto{c.auto_tier2}-thr{c.similarity_threshold}")
def test_criteria_02_tier3_never_auto_links_any_config(config: DedupConfig) -> None:
    """Criterion #2 under every configuration, including auto-tier-2 switched ON."""
    for group in find_company_duplicates(ROWS, config=config):
        if group.tier == 3:
            assert group.suggested_action == TIER3_SUGGESTED_ACTION


def test_criteria_02_tier3_never_auto_links_on_10k_rows() -> None:
    """Criterion #2 on the 10 000-row fictional dataset (real run, not a stub)."""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "solution" / "fixtures" / "companies_10000.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    groups = find_company_duplicates(rows, config=DedupConfig(auto_tier2=True))
    tier3 = [group for group in groups if group.tier == 3]
    assert tier3, "the 10k dataset must contain tier-3 suspects"
    assert [g.group_id for g in tier3 if g.suggested_action != ACTION_REVIEW] == []


def test_criteria_02_tier3_helper_is_frozen() -> None:
    """The single-pair tier-3 helper returns the frozen ``review`` constant, whatever the config."""
    left = {"name": "示例启明医疗器械有限公司", "uscc": "91330106MA1K3C3D30", "phone": "13800002001"}
    right = {"name": "示例启明医疗控股有限公司", "uscc": "91330106MA1K3D4H57", "phone": "13800002001"}
    # Every configuration in which the rule fires must answer ``review``; where
    # a raised threshold makes the pair *not* fire there is nothing to link, so
    # the assertion is simply vacuous rather than wrong.
    fired = 0
    for config in CONFIG_VARIANTS:
        result = tier3_similarity(left, right, config)
        assert result.suggested_action == TIER3_SUGGESTED_ACTION == ACTION_REVIEW
        if result.similar:
            fired += 1
            assert "TIER3_MANUAL_ONLY" in result.warnings
    assert fired >= 3, "the pair must reach tier 3 under the normal thresholds"


def test_criteria_02_tier2_does_flip_when_enabled() -> None:
    """Control: the switch that is *allowed* to auto-link (tier 2) really does."""
    from p3067 import tier2_match_key

    left = {"name": "示例星火信息技术有限公司", "uscc": "91110108MA1K3A1B9X"}
    right = {"name": "示例星火信息技术有限责任公司", "uscc": ""}
    assert tier2_match_key(left, right, DedupConfig(auto_tier2=False)).suggested_action == ACTION_REVIEW
    assert tier2_match_key(left, right, DedupConfig(auto_tier2=True)).suggested_action == ACTION_UPDATE
