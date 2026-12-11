"""Acceptance criterion #3 - ``suggested_master`` follows the three documented rules.

Ticket wording (verbatim)::

    3. suggested_master 选择顺序符合三条规则（测试断言）

The documented order (``p3067.dedup.MASTER_PRIORITY_DOC``) is:

1. a row whose USCC is valid beats any row without one;
2. among equal USCC status, the row with **more non-empty business fields** wins;
3. among equal fill count, the row with the **earlier join date** wins;
4. still tied → the lexicographically smallest identity (deterministic).

``test_criteria_03_master_priority_order`` builds one group whose members are
constructed so that applying the rules in that order yields exactly
``row:1, row:2, row:3, row:4`` - a wrong order breaks the chain.
"""

from __future__ import annotations

from p3067 import choose_master, find_company_duplicates
from p3067.samples import ROWS
from p3067.dedup import MASTER_PRIORITY_DOC, filled_field_count, row_join_date, row_uscc

# --- the three single-rule cases -------------------------------------------

RULE_1_ROWS = [
    # no valid USCC, but MANY more filled fields and the EARLIER join date
    {"row_no": 1, "id": "a", "name": "示例甲科技有限公司", "uscc": "",
     "phone": "13800001001", "seat_no": "A-101", "join_date": "2018-01-01",
     "address": "上海示例路1号", "industry": "M"},
    # valid USCC only - nothing else: must still win (rule 1 comes first)
    {"row_no": 2, "id": "b", "name": "示例甲科技有限公司", "uscc": "91310115MA1K2XAY8L"},
]

RULE_2_ROWS = [
    {"row_no": 3, "id": "c", "name": "示例乙科技有限公司", "uscc": "", "phone": "13800001003"},
    {"row_no": 4, "id": "d", "name": "示例乙科技有限公司", "uscc": "",
     "phone": "13800001004", "seat_no": "B-202", "address": "北京示例路2号"},
]

RULE_3_ROWS = [
    {"row_no": 5, "id": "e", "name": "示例丙科技有限公司", "uscc": "", "join_date": "2022-05-05"},
    {"row_no": 6, "id": "f", "name": "示例丙科技有限公司", "uscc": "", "join_date": "2019-03-11"},
]


def test_criteria_03_master_rule1_valid_uscc_wins() -> None:
    """Rule 1: a valid USCC beats a richer record without one."""
    master = choose_master(RULE_1_ROWS)
    assert master["row_no"] == 2
    # ...even though the loser is "fuller" and joined earlier:
    assert filled_field_count(RULE_1_ROWS[0]) > filled_field_count(RULE_1_ROWS[1])
    assert row_uscc(RULE_1_ROWS[0]) == ""


def test_criteria_03_master_rule2_more_filled_fields_wins() -> None:
    """Rule 2: at equal USCC status the row with more non-empty fields wins."""
    master = choose_master(RULE_2_ROWS)
    assert master["row_no"] == 4
    assert filled_field_count(RULE_2_ROWS[1]) > filled_field_count(RULE_2_ROWS[0])


def test_criteria_03_master_rule3_earlier_join_date_wins() -> None:
    """Rule 3: at equal USCC status and fill count the earlier join date wins."""
    master = choose_master(RULE_3_ROWS)
    assert master["row_no"] == 6
    assert row_join_date(RULE_3_ROWS[1]) < row_join_date(RULE_3_ROWS[0])
    assert filled_field_count(RULE_3_ROWS[0]) == filled_field_count(RULE_3_ROWS[1])


# --- the combined case -----------------------------------------------------

COMBINED_ROWS = [
    # row 4: no USCC, one filled field -> loses to every other member
    {"row_no": 4, "id": "p", "name": "示例丁科技有限公司", "uscc": ""},
    # row 2: valid USCC, three fields, joins 2020-01-01
    {"row_no": 2, "id": "q", "name": "示例丁科技有限公司", "uscc": "91310115MA1K2XBY4X",
     "phone": "13800001002", "seat_no": "D-404", "join_date": "2020-01-01"},
    # row 3: valid USCC, three fields, joins 2021-06-06 -> loses to row 2 on date
    {"row_no": 3, "id": "r", "name": "示例丁科技有限公司", "uscc": "91310115MA1K2XBY4X",
     "phone": "13800001003", "seat_no": "D-405", "join_date": "2021-06-06"},
    # row 1: valid USCC + seven fields -> wins on rule 2
    {"row_no": 1, "id": "s", "name": "示例丁科技有限公司", "uscc": "91310115MA1K2XBY4X",
     "phone": "13800001001", "seat_no": "D-401", "join_date": "2025-12-31",
     "address": "上海示例路4号", "industry": "M", "member_status": "active"},
]


def _ranked(rows: list[dict]) -> list[int]:
    """Order ``rows`` best-first using the documented rule (as a chain of sorts)."""
    remaining = list(rows)
    order: list[int] = []
    while remaining:
        best = choose_master(remaining)
        order.append(best["row_no"])
        remaining = [row for row in remaining if row is not best]
    return order


def test_criteria_03_master_priority_order() -> None:
    """Criterion #3: the four-member group ranks exactly 1, 2, 3, 4 - rule by rule."""
    assert _ranked(COMBINED_ROWS) == [1, 2, 3, 4]

    # The chain is meaningful only if each step is decided by the rule named in
    # the docstring of MASTER_PRIORITY_DOC, so assert the raw facts per step:
    by_number = {row["row_no"]: row for row in COMBINED_ROWS}
    # 1 beats 2 on rule 2 (equal USCC status, row 1 has more filled fields),
    # even though row 2 joined earlier - so rule 2 is applied BEFORE rule 3.
    assert row_uscc(by_number[1]) != "" and row_uscc(by_number[2]) != ""
    assert filled_field_count(by_number[1]) > filled_field_count(by_number[2])
    assert row_join_date(by_number[2]) < row_join_date(by_number[1])
    # 2 beats 3 on rule 3 (same USCC status, same fill count, earlier join date).
    assert filled_field_count(by_number[2]) == filled_field_count(by_number[3])
    assert row_join_date(by_number[2]) < row_join_date(by_number[3])
    # 3 beats 4 on rule 1 (valid USCC vs none).
    assert row_uscc(by_number[3]) != "" and row_uscc(by_number[4]) == ""


def test_criteria_03_master_tie_break_is_deterministic() -> None:
    """Rule 4's documented guarantee: a full tie resolves the same way regardless of input order.

    The docstring promises a deterministic pick (same answer for the same group),
    not a particular one, so that is exactly what is asserted - including across
    every permutation of the input list.
    """
    from itertools import permutations

    rows = [
        {"row_no": 12, "name": "示例戊科技有限公司", "uscc": "", "phone": "13800001012"},
        {"row_no": 7, "name": "示例戊科技有限公司", "uscc": "", "phone": "13800001007"},
        {"row_no": 9, "name": "示例戊科技有限公司", "uscc": "", "phone": "13800001009"},
    ]
    picks = {choose_master(list(order))["row_no"] for order in permutations(rows)}
    assert len(picks) == 1, f"the tie-break must be order-independent, got {picks}"


def test_criteria_03_group_master_uses_the_same_order() -> None:
    """The order also decides ``suggested_master`` inside real de-duplication groups."""
    groups = find_company_duplicates(ROWS)
    assert groups, "the sample must produce groups"
    by_id = {group.group_id: group for group in groups}
    # G-0001: row 1 has a valid USCC and strictly more fields than rows 2/3
    assert by_id["G-0001"].suggested_master == "row:1"
    # G-0002: both rows carry the same USCC, so rule 2 decides -> row 5
    assert by_id["G-0002"].suggested_master == "row:5"
    for group in groups:
        assert group.suggested_master in group.members


def test_criteria_03_priority_order_is_documented() -> None:
    """The order the tests prove is the order the code documents."""
    for fragment in ("有合法统一社会信用代码", "非空字段数量", "入会日期早", "身份标识"):
        assert fragment in MASTER_PRIORITY_DOC
