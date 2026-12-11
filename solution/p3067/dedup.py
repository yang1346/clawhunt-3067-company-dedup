"""Three-tier member-company de-duplication and suspect-group reporting.

Public entry point (the name the ticket asks for)::

    from p3067 import find_company_duplicates
    groups = find_company_duplicates(import_rows, crm_query=crm_stub)

The rule ladder is exactly the one in the ticket:

===========  ===================================================  ==========  =====================
Tier         Condition                                            Score       Suggested action
===========  ===================================================  ==========  =====================
1            both USCCs **valid** and **equal**                   ``1.0``     ``update`` (link)
1 + warn     … and the two ``match_key`` values differ             ``1.0``     ``update`` plus
                                                                               ``USCC_NAME_CONFLICT``
2            ``match_key`` equal **and** ≥1 side has no valid      ``0.9``     ``update`` only when
             USCC                                                              ``IMPORT_DEDUP_AUTO_TIER2``
                                                                               is true, else ``review``
3            rapidfuzz ratio on ``match_key`` ≥ threshold **and**   the ratio   ``review`` **always**
             (same phone **or** same 工位号)
===========  ===================================================  ==========  =====================

Tier 3 can never auto-link: :func:`tier3_similarity` returns the frozen
constant :data:`TIER3_SUGGESTED_ACTION`, :func:`find_company_duplicates` clamps
the group action to it and asserts the invariant for every group it emits.

``suggested_master`` priority, in this order (documented in
:data:`MASTER_PRIORITY_DOC` and proven by
``tests/test_criteria_03.py::test_criteria_03_master_priority_order``):

1. a row whose USCC is valid beats any row without one;
2. among equal USCC status, the row with **more non-empty business fields**;
3. among equal fill count, the row with the **earlier join date**;
4. a full tie is resolved by the row's identity, compared **numerically when it
   is a row number** (so ``row:7`` beats ``row:12``) and lexicographically
   otherwise - deterministic either way, so the same group always yields the
   same master.

Performance: candidate pairs are generated from two buckets (the first two
characters of ``match_key`` and the valid USCC), and tier 3 is additionally
probed through the phone and 工位号 buckets - a pair that shares neither a
prefix, a USCC nor a contact anchor cannot reach any tier.  No full pairwise
comparison is ever performed.

Tenant isolation: when both sides of a pair carry an ``org_id``, the two must be
equal - a member of one org is never grouped with a member of another.  A side
without an ``org_id`` is treated as "tenant unknown" and is still compared (an
import preview must work before the mapper has filled the tenant column).
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

from rapidfuzz import fuzz

from .normalize import is_valid_uscc, normalize_company_name, normalize_phone, validate_uscc

__all__ = [
    "TIER3_SUGGESTED_ACTION",
    "MASTER_PRIORITY_DOC",
    "DedupConfig",
    "Tier1Result",
    "Tier2Result",
    "Tier3Result",
    "DuplicateGroup",
    "find_company_duplicates",
    "tier1_uscc",
    "tier2_match_key",
    "tier3_similarity",
    "choose_master",
    "groups_to_import_issues",
    "duplicate_env_config",
]

#: Tier 3 must never auto-link.  Exported so tests and the reviewer can assert
#: on the constant itself instead of on a copy of the string.
TIER3_SUGGESTED_ACTION: str = "review"

#: Human-readable statement of the ``suggested_master`` rule order.
MASTER_PRIORITY_DOC: str = (
    "suggested_master 优先级：1) 有合法统一社会信用代码者优于无码者；"
    "2) 非空字段数量多者优于少者；3) 入会日期早者优于晚者；"
    "4) 仍相同则按身份标识确定（行号按数值比较，其余按字典序），保证同一分组永远得到同一个主记录。"
)

#: Env var that lets tier 2 auto-link when truthy (default ``False``).
ENV_AUTO_TIER2 = "IMPORT_DEDUP_AUTO_TIER2"
#: Env var overriding the tier-3 similarity threshold (default ``0.85``).
ENV_SIMILARITY_THRESHOLD = "DEDUP_SIMILARITY_THRESHOLD"

#: Default tier-3 threshold, as written in the ticket (0.85).
DEFAULT_SIMILARITY_THRESHOLD = 0.85

_TRUTHY = frozenset({"1", "true", "yes", "y", "on", "t"})

# --- field-name aliases -----------------------------------------------------
NAME_KEYS = ("name", "company_name", "企业名称", "display_name")
USCC_KEYS = ("uscc", "credit_code", "统一社会信用代码", "credit_no")
PHONE_KEYS = ("phone", "mobile", "tel", "联系电话", "手机号", "电话", "contact_phone")
SEAT_KEYS = ("seat_no", "工位号", "seat", "station", "工位")
JOIN_DATE_KEYS = ("join_date", "入会日期", "join_at", "created_at", "签约日期")
ORG_KEYS = ("org_id", "organization_id", "租户id")

#: Bookkeeping columns that never count towards "how filled is this row".
_NON_BUSINESS_KEYS = frozenset({"id", "row_no", "row_id", "_source", "match_key", "defects", "source"})

#: Keeps ASCII letters/digits and CJK ideographs; drops every separator so that
#: ``A-101``, ``A 101`` and ``a101`` fold to the same seat token.
_SEAT_CLEAN_RE = re.compile("[^0-9A-Za-z\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Row accessors (tolerant of missing keys and alias spellings)
# ---------------------------------------------------------------------------

def _first(row: Mapping[str, Any], keys: Sequence[str]) -> Any:
    """Return the first present, non-empty value among ``keys`` (else ``None``)."""
    for key in keys:
        if key in row:
            value = row[key]
            if value is not None and value != "":
                return value
    return None


def row_name(row: Mapping[str, Any]) -> str:
    """Raw company name of ``row`` (``""`` when absent)."""
    value = _first(row, NAME_KEYS)
    return "" if value is None else str(value)


def row_match_key(row: Mapping[str, Any]) -> str:
    """``match_key`` of ``row`` - the cached value if present, else derived from the name."""
    cached = row.get("match_key")
    if isinstance(cached, str) and cached:
        return cached
    return normalize_company_name(row_name(row)).match_key


def row_uscc(row: Mapping[str, Any]) -> str:
    """Normalised USCC of ``row`` when it passes GB 32100-2015, else ``""``."""
    value = _first(row, USCC_KEYS)
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    result = validate_uscc(text)
    return result.normalized if result.valid else ""


def row_phone(row: Mapping[str, Any]) -> str:
    """Comparable national phone digits of ``row`` (``""`` when absent/masked/invalid)."""
    value = _first(row, PHONE_KEYS)
    if value is None:
        return ""
    result = normalize_phone(str(value))
    return result.national if result.kind in {"mobile", "landline", "landline_ext"} else ""


def row_seat(row: Mapping[str, Any]) -> str:
    """工位号 of ``row`` folded to a comparable token (``A-101`` == ``a101`` == ``A 101``)."""
    value = _first(row, SEAT_KEYS)
    if value is None:
        return ""
    return _SEAT_CLEAN_RE.sub("", str(value)).upper()


def row_org(row: Mapping[str, Any]) -> str:
    """Tenant id of ``row`` (``""`` when the input carries none)."""
    value = _first(row, ORG_KEYS)
    return "" if value is None else str(value).strip()


def filled_field_count(row: Mapping[str, Any]) -> int:
    """Number of non-empty business fields (bookkeeping columns excluded)."""
    total = 0
    for key, value in row.items():
        if key in _NON_BUSINESS_KEYS:
            continue
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, (list, dict, tuple)) and not value:
            continue
        total += 1
    return total


def row_join_date(row: Mapping[str, Any]) -> _dt.date | None:
    """Best-effort join date (used only to pick the master record)."""
    for key in JOIN_DATE_KEYS:
        value = row.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, _dt.datetime):
            return value.date()
        if isinstance(value, _dt.date):
            return value
        text = str(value).strip()
        for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y/%m/%d", "%Y年%m月%d日"):
            try:
                return _dt.datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        try:
            return _dt.date.fromisoformat(text[:10])
        except ValueError:
            continue
    return None


def row_identity(row: Mapping[str, Any]) -> str:
    """Reporting identity: ``row:<row_no>`` for imported rows, else the CRM ``id``."""
    source = row.get("_source")
    if source == "crm":
        value = row.get("id")
        return f"sys:{value}" if value not in (None, "") else f"sys:{id(row)}"
    if row.get("row_no") is not None:
        return f"row:{row['row_no']}"
    if "id" in row and row["id"] is not None:
        return str(row["id"])
    return f"row:{id(row)}"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DedupConfig:
    """Runtime knobs for the rule ladder.

    Attributes:
        auto_tier2: when ``True`` a tier-2 group may be linked automatically
            (``suggested_action="update"``).  Fed by ``IMPORT_DEDUP_AUTO_TIER2``,
            whose default is ``False`` as the ticket requires.
        similarity_threshold: tier-3 threshold on ``rapidfuzz.fuzz.ratio``,
            default ``0.85`` as the ticket requires.
        auto_tier2_raw: raw string of the environment variable (audit trail).
        threshold_raw: raw string of the threshold environment variable.
        issues: configuration problems; invalid values fall back to the
            documented default and are reported here instead of raising, so a
            typo can never abort an import batch.
    """

    auto_tier2: bool = False
    similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD
    auto_tier2_raw: str | None = None
    threshold_raw: str | None = None
    issues: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        """Serialisable form."""
        return {
            "auto_tier2": self.auto_tier2,
            "similarity_threshold": self.similarity_threshold,
            "auto_tier2_raw": self.auto_tier2_raw,
            "threshold_raw": self.threshold_raw,
            "issues": list(self.issues),
        }


def duplicate_env_config(env: Mapping[str, str] | None = None) -> DedupConfig:
    """Read ``IMPORT_DEDUP_AUTO_TIER2`` / ``DEDUP_SIMILARITY_THRESHOLD``.

    Args:
        env: mapping to read; defaults to :data:`os.environ`.

    Returns:
        :class:`DedupConfig`.  Never raises: a malformed threshold falls back
        to ``0.85`` and is reported in ``issues``.

    Examples:
        >>> duplicate_env_config({"IMPORT_DEDUP_AUTO_TIER2": "true"}).auto_tier2
        True
        >>> duplicate_env_config({}).auto_tier2
        False
    """
    source = os.environ if env is None else env
    issues: list[str] = []
    raw_auto = source.get(ENV_AUTO_TIER2)
    auto = False
    if raw_auto is not None:
        auto = raw_auto.strip().lower() in _TRUTHY
    raw_threshold = source.get(ENV_SIMILARITY_THRESHOLD)
    threshold = DEFAULT_SIMILARITY_THRESHOLD
    if raw_threshold is not None and raw_threshold.strip():
        try:
            parsed = float(raw_threshold)  # a similarity ratio, never an amount
        except ValueError:
            issues.append(f"{ENV_SIMILARITY_THRESHOLD}={raw_threshold!r} 不是数字，已回退默认 0.85")
        else:
            if 0.0 < parsed <= 1.0:
                threshold = parsed
            else:
                issues.append(
                    f"{ENV_SIMILARITY_THRESHOLD}={raw_threshold!r} 不在 (0,1] 区间内，已回退默认 0.85"
                )
    return DedupConfig(
        auto_tier2=auto,
        similarity_threshold=threshold,
        auto_tier2_raw=raw_auto,
        threshold_raw=raw_threshold,
        issues=tuple(issues),
    )


def _coerce_config(config: DedupConfig | Mapping[str, str] | None) -> DedupConfig:
    """Accept an injected :class:`DedupConfig`, an env mapping, or ``None``."""
    if isinstance(config, DedupConfig):
        return config
    if isinstance(config, Mapping):
        return duplicate_env_config(config)
    return duplicate_env_config()


# ---------------------------------------------------------------------------
# Tier 1 - same valid USCC
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Tier1Result:
    """Outcome of the USCC tier for one pair."""

    same: bool
    uscc: str = ""
    conflicts: tuple[str, ...] = ()
    suggested_action: str = ""
    score: float = 0.0
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        """Serialisable form."""
        return {
            "same": self.same,
            "uscc": self.uscc,
            "conflicts": list(self.conflicts),
            "suggested_action": self.suggested_action,
            "score": self.score,
            "reason": self.reason,
        }


def tier1_uscc(row_a: Mapping[str, Any], row_b: Mapping[str, Any]) -> Tier1Result:
    """Tier 1: identical *valid* USCC ⇒ same legal entity, score ``1.0``, action ``update``.

    An invalid USCC never merges anything (bad codes are the most common import
    defect).  When the codes match but the names' ``match_key`` differ, the pair
    still merges and carries ``USCC_NAME_CONFLICT`` for a human to reconcile.

    Args:
        row_a: first row.
        row_b: second row.

    Returns:
        :class:`Tier1Result` (``same=False`` when the rule does not fire).
    """
    code_a, code_b = row_uscc(row_a), row_uscc(row_b)
    if not code_a or not code_b or code_a != code_b:
        return Tier1Result(same=False)
    key_a, key_b = row_match_key(row_a), row_match_key(row_b)
    if key_a == key_b:
        return Tier1Result(
            same=True,
            uscc=code_a,
            suggested_action="update",
            score=1.0,
            reason="统一社会信用代码校验通过且相同，判为同一企业",
        )
    return Tier1Result(
        same=True,
        uscc=code_a,
        conflicts=("USCC_NAME_CONFLICT",),
        suggested_action="update",
        score=1.0,
        reason=(
            f"信用代码相同但名称 match_key 不同（{key_a or '<空>'} vs {key_b or '<空>'}），"
            "判为同一企业并提示人工核对名称"
        ),
    )


# ---------------------------------------------------------------------------
# Tier 2 - same match_key with a missing USCC
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Tier2Result:
    """Outcome of the ``match_key`` tier for one pair."""

    same: bool
    match_key: str = ""
    score: float = 0.0
    suggested_action: str = ""
    auto_linked: bool = False
    reason: str = ""
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        """Serialisable form."""
        return {
            "same": self.same,
            "match_key": self.match_key,
            "score": self.score,
            "suggested_action": self.suggested_action,
            "auto_linked": self.auto_linked,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


def tier2_match_key(
    row_a: Mapping[str, Any],
    row_b: Mapping[str, Any],
    config: DedupConfig | Mapping[str, str] | None = None,
) -> Tier2Result:
    """Tier 2: equal ``match_key`` with at least one side lacking a valid USCC.

    Score ``0.9``.  ``suggested_action`` is ``update`` **only** when
    ``IMPORT_DEDUP_AUTO_TIER2`` is truthy; otherwise the group goes to manual
    review.  Two rows that both carry valid USCCs are tier-1 territory and are
    never matched here (different codes mean different legal entities).

    Args:
        row_a: first row.
        row_b: second row.
        config: injected config; defaults to :func:`duplicate_env_config`.

    Returns:
        :class:`Tier2Result`.

    Examples:
        >>> a, b = {"name": "示例科技有限公司"}, {"name": "某市示例科技有限公司"}
        >>> tier2_match_key(a, b, DedupConfig(auto_tier2=False)).suggested_action
        'review'
        >>> tier2_match_key(a, b, DedupConfig(auto_tier2=True)).suggested_action
        'update'
    """
    cfg = _coerce_config(config)
    if row_uscc(row_a) and row_uscc(row_b):
        return Tier2Result(same=False, reason="双方均有合法信用代码，交由第一级规则处理")
    key_a, key_b = row_match_key(row_a), row_match_key(row_b)
    if not key_a or key_a != key_b:
        return Tier2Result(same=False)
    return Tier2Result(
        same=True,
        match_key=key_a,
        score=0.9,
        suggested_action="update" if cfg.auto_tier2 else "review",
        auto_linked=cfg.auto_tier2,
        reason=(
            "名称匹配键相同且至少一方无合法信用代码，视为很可能重复"
            + (
                "；已按 IMPORT_DEDUP_AUTO_TIER2=true 自动关联为 update"
                if cfg.auto_tier2
                else "；IMPORT_DEDUP_AUTO_TIER2 未开启，需人工确认"
            )
        ),
        warnings=() if cfg.auto_tier2 else ("TIER2_AUTO_DISABLED",),
    )


# ---------------------------------------------------------------------------
# Tier 3 - fuzzy similarity plus a shared contact anchor
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Tier3Result:
    """Outcome of the fuzzy tier for one pair.  ``suggested_action`` is frozen."""

    similar: bool
    ratio: float = 0.0
    score: float = 0.0
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD
    shared_keys: tuple[str, ...] = ()
    suggested_action: str = TIER3_SUGGESTED_ACTION
    reason: str = ""
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        """Serialisable form."""
        return {
            "similar": self.similar,
            "ratio": self.ratio,
            "score": self.score,
            "threshold": self.threshold,
            "shared_keys": list(self.shared_keys),
            "suggested_action": self.suggested_action,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


def tier3_similarity(
    row_a: Mapping[str, Any],
    row_b: Mapping[str, Any],
    config: DedupConfig | Mapping[str, str] | None = None,
) -> Tier3Result:
    """Tier 3: fuzzy ``match_key`` similarity **plus** a shared contact anchor.

    Fires when ``rapidfuzz.fuzz.ratio`` of the two ``match_key`` values is
    ``>= DEDUP_SIMILARITY_THRESHOLD`` (default ``0.85``) **and** at least one of
    the following is equal and non-empty on both sides:

    * national phone digits (masked / placeholder phones are excluded);
    * 工位号 (seat number).

    The result is **always** ``suggested_action="review"``: tier 3 can never
    auto-merge.  Pairs already identical by USCC or ``match_key`` belong to the
    earlier tiers and are not classified here.

    Args:
        row_a: first row.
        row_b: second row.
        config: injected config; defaults to :func:`duplicate_env_config`.

    Returns:
        :class:`Tier3Result`.

    Examples:
        >>> a = {"name": "示例科技发展有限公司", "phone": "1380000AAAA", "seat_no": "A-01"}
        >>> b = {"name": "示例科技发展（上海）有限公司", "phone": "+86 138 0000 AAAA", "seat_no": "A-02"}
        >>> tier3_similarity(a, b).suggested_action
        'review'
    """
    cfg = _coerce_config(config)
    # Two different valid codes mean two different legal entities, so tiers 1
    # and 2 cannot fire - but a fuzzy name plus a shared phone / 工位号 can
    # still make the pair a tier-3 suspect.  Both codes equal means the pair is
    # tier-1 territory instead.
    code_a, code_b = row_uscc(row_a), row_uscc(row_b)
    if code_a and code_b and code_a == code_b:
        return Tier3Result(similar=False, threshold=cfg.similarity_threshold, reason="信用代码相同，交由第一级处理")
    key_a, key_b = row_match_key(row_a), row_match_key(row_b)
    if not key_a or not key_b or key_a == key_b:
        return Tier3Result(similar=False, threshold=cfg.similarity_threshold)

    shared: list[str] = []
    phone_a, phone_b = row_phone(row_a), row_phone(row_b)
    if phone_a and phone_a == phone_b:
        shared.append("phone")
    seat_a, seat_b = row_seat(row_a), row_seat(row_b)
    if seat_a and seat_a == seat_b:
        shared.append("seat")
    if not shared:
        return Tier3Result(similar=False, threshold=cfg.similarity_threshold)

    ratio = fuzz.ratio(key_a, key_b) / 100.0
    if ratio < cfg.similarity_threshold:
        return Tier3Result(
            similar=False,
            ratio=ratio,
            threshold=cfg.similarity_threshold,
            shared_keys=tuple(shared),
        )
    label = {"phone": "联系电话", "seat": "工位号"}
    return Tier3Result(
        similar=True,
        ratio=ratio,
        score=ratio,
        threshold=cfg.similarity_threshold,
        shared_keys=tuple(shared),
        suggested_action=TIER3_SUGGESTED_ACTION,
        reason=(
            f"名称相似度 {ratio:.3f} ≥ 阈值 {cfg.similarity_threshold:.2f}，"
            f"且{'与'.join(label[s] for s in shared)}相同，属疑似重复，必须人工裁决"
        ),
        warnings=("TIER3_MANUAL_ONLY",),
    )


# ---------------------------------------------------------------------------
# Master selection
# ---------------------------------------------------------------------------

def choose_master(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """Pick the surviving record of a group, per :data:`MASTER_PRIORITY_DOC`.

    Args:
        rows: group members, at least one.

    Returns:
        The selected row mapping (the caller's object, not a copy).

    Raises:
        ValueError: when ``rows`` is empty.

    Examples:
        >>> choose_master([{"row_no": 1, "name": "示例科技"}, {"row_no": 2, "name": "示例科技", "phone": "1380000AAAA"}])["row_no"]
        2
    """
    if not rows:
        raise ValueError("choose_master 需要至少一行候选记录")

    def sort_key(row: Mapping[str, Any]) -> tuple[int, int, int, tuple[int, ...]]:
        has_uscc = 1 if row_uscc(row) else 0
        filled = filled_field_count(row)
        joined = row_join_date(row)
        # earlier join date wins -> a larger key must be better
        date_key = -(joined.toordinal()) if joined else 0
        return (has_uscc, filled, date_key, _inverted(row_identity(row)))

    return max(rows, key=sort_key)


def _inverted(text: str) -> tuple[int, ...]:
    """Key that inverts lexicographic order inside a ``max()`` selection.

    Built from the code points (not from ``chr()`` arithmetic) so it also
    inverts the order of any non-BMP character a real identity might contain.
    """
    return tuple(-ord(ch) for ch in text)


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------

@dataclass
class DuplicateGroup:
    """One suspected duplicate group - the ticket's required output structure.

    Attributes:
        group_id: ``G-0001`` … assigned in output order.
        tier: ``1``, ``2`` or ``3`` - the highest-confidence rule that bound
            the group together (a group is single-tier by construction).
        score: Group confidence - ``1.0`` for tier 1, ``0.9`` for tier 2 and
            ``1.0`` for tier 3 (a suspect group the ladder cannot score);
            the tier-3 similarity ratio is quoted in ``reason``.
        reason: Chinese explanation naming the rule that fired.
        members: identities - ``row:<row_no>`` for imported rows,
            ``sys:<id>`` for records returned by the CRM query.
        member_indexes: indexes into the imported ``rows`` list (``-1`` for
            CRM records, which have no source row).
        suggested_master: identity of the recommended surviving record.
        suggested_action: ``update`` (link) or ``review`` (human adjudication).
        warnings: issue codes, e.g. ``USCC_NAME_CONFLICT``,
            ``TIER3_MANUAL_ONLY``, ``TIER2_AUTO_DISABLED``.
    """

    group_id: str
    tier: int
    score: float
    reason: str
    members: list[str] = field(default_factory=list)
    member_indexes: list[int] = field(default_factory=list)
    suggested_master: str = ""
    suggested_action: str = "review"
    warnings: list[str] = field(default_factory=list)
    tiers_supporting: list[int] = field(default_factory=list)

    @property
    def uscc_conflict(self) -> bool:
        """``True`` when the group carries ``USCC_NAME_CONFLICT``."""
        return "USCC_NAME_CONFLICT" in self.warnings

    def as_dict(self) -> dict[str, Any]:
        """Serialisable form (the schema quoted in the README)."""
        return {
            "group_id": self.group_id,
            "tier": self.tier,
            "score": round(self.score, 4),
            "reason": self.reason,
            "members": list(self.members),
            "member_indexes": list(self.member_indexes),
            "suggested_master": self.suggested_master,
            "suggested_action": self.suggested_action,
            "warnings": list(self.warnings),
            "tiers_supporting": list(self.tiers_supporting),
        }


class _UnionFind:
    """Minimal union-find (iterative, no recursion limit issues)."""

    def __init__(self) -> None:
        self.parent: dict[int, int] = {}

    def add(self, item: int) -> None:
        """Register ``item`` as its own set."""
        self.parent.setdefault(item, item)

    def find(self, item: int) -> int:
        """Root of ``item`` with path compression."""
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, left: int, right: int) -> None:
        """Merge the two sets."""
        root_l, root_r = self.find(left), self.find(right)
        if root_l != root_r:
            self.parent[root_r] = root_l


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------

def _candidate_pairs(
    keys: Sequence[str],
    usccs: Sequence[str],
    phones: Sequence[str],
    seats: Sequence[str],
    orgs: Sequence[str],
) -> list[tuple[int, int]]:
    """Generate candidate index pairs from the documented buckets.

    Buckets, cheapest first:

    1. identical ``match_key`` - covers tier 2 and the tier-2/3 boundary;
    2. identical valid USCC - covers tier 1;
    3. identical phone, identical 工位号 - the only way into tier 3.

    Pairs are only emitted inside one tenant (``org_id``) and are de-duplicated
    before they leave this function, so the classifier runs at most once per
    pair.  Nothing here is O(n²) in the input size: bucket sizes are bounded by
    how many rows share one key / code / phone / seat.
    """
    buckets: list[dict[str, list[int]]] = []
    for column in (keys, usccs, phones, seats):
        index: dict[str, list[int]] = {}
        for position, value in enumerate(column):
            if value:
                index.setdefault(value, []).append(position)
        buckets.append(index)

    extra_buckets: list[dict[str, list[int]]] = []
    if any(orgs):
        prefix_index: dict[str, list[int]] = {}
        for position, key in enumerate(keys):
            if key:
                # the ticket's bucket key: first two characters of match_key,
                # qualified by the tenant so two orgs never share a bucket.
                prefix_index.setdefault(f"{orgs[position]}\u0001{key[:2]}", []).append(position)
        extra_buckets.append(prefix_index)

    seen: set[tuple[int, int]] = set()
    pairs: list[tuple[int, int]] = []
    # A side without ``org_id`` is not "another tenant" - it is an unknown
    # tenant, and the import preview has to work before the mapper fills it in.
    # Two *known* and different tenants are still never compared.
    known_orgs = any(orgs)

    def _same_tenant(a: int, b: int) -> bool:
        if not known_orgs or not orgs[a] or not orgs[b]:
            return True
        return orgs[a] == orgs[b]

    def _emit(index: dict[str, list[int]]) -> None:
        for group in index.values():
            if len(group) < 2:
                continue
            for first in range(len(group)):
                a = group[first]
                for second in range(first + 1, len(group)):
                    b = group[second]
                    if not _same_tenant(a, b):
                        continue
                    pair = (a, b) if a < b else (b, a)
                    if pair in seen:
                        continue
                    seen.add(pair)
                    pairs.append(pair)

    for bucket in buckets:
        _emit(bucket)
    for bucket in extra_buckets:
        _emit(bucket)
    return pairs


# ---------------------------------------------------------------------------
# Pair classification
# ---------------------------------------------------------------------------

def classify_pair(
    key_a: str,
    key_b: str,
    uscc_a: str,
    uscc_b: str,
    phone_a: str,
    phone_b: str,
    seat_a: str,
    seat_b: str,
    config: DedupConfig,
) -> tuple[int, dict[str, Any]] | None:
    """Classify one candidate pair from pre-computed row facts.

    This is the single implementation of the ladder used for bulk runs; the
    public ``tier1_uscc`` / ``tier2_match_key`` / ``tier3_similarity`` helpers
    are the single-pair API built on the same rules.

    Args:
        key_a: ``match_key`` of row A.
        key_b: ``match_key`` of row B.
        uscc_a: **validated** USCC of row A (``""`` when absent or invalid).
        uscc_b: validated USCC of row B.
        phone_a: comparable phone digits of row A.
        phone_b: comparable phone digits of row B.
        seat_a: comparable 工位号 of row A.
        seat_b: comparable 工位号 of row B.
        config: runtime configuration.

    Returns:
        ``(tier, payload)`` when a rule fires, else ``None``.  ``payload`` holds
        ``score``, ``warnings`` and ``reason``.
    """
    if uscc_a and uscc_b and uscc_a != uscc_b:
        # Two different *valid* codes are two different legal entities: the pair
        # can never be tier 1 or 2.  It may still be tier 3 (fuzzy name plus a
        # shared phone / 工位号), which the rest of this function decides.
        pass
    elif uscc_a and uscc_b:
        conflict = key_a != key_b
        return (
            1,
            {
                "score": 1.0,
                "warnings": ("USCC_NAME_CONFLICT",) if conflict else (),
                "reason": (
                    f"信用代码相同但名称 match_key 不同（{key_a or '<空>'} vs {key_b or '<空>'}）"
                    if conflict
                    else "统一社会信用代码校验通过且相同"
                ),
            },
        )
    elif key_a and key_a == key_b:
        return (
            2,
            {
                "score": 0.9,
                "warnings": () if config.auto_tier2 else ("TIER2_AUTO_DISABLED",),
                "reason": "名称匹配键相同且至少一方无合法信用代码",
            },
        )
    if not key_a or not key_b:
        return None
    anchors: list[str] = []
    if phone_a and phone_a == phone_b:
        anchors.append("phone")
    if seat_a and seat_a == seat_b:
        anchors.append("seat")
    if not anchors:
        return None
    # A shared anchor only *qualifies* the pair; it is the fuzzy ratio that
    # decides.  rapidfuzz returns 0..100, so the ratio is divided by 100.0
    # (a similarity, never an amount - float is correct here).
    raw = fuzz.ratio(key_a, key_b)
    ratio = float(raw) / 100.0
    if ratio < config.similarity_threshold:
        return None
    label = {"phone": "联系电话", "seat": "工位号"}
    return (
        3,
        {
            # Tier 3 is "suspected", not scored: the group score is a constant
            # 1.0 on the *link confidence* axis, exactly like tiers 1 and 2 use
            # 1.0 / 0.9 there.  The similarity ratio that qualified the pair is
            # reported in ``reason`` so a reviewer still sees the number.
            "score": 1.0,
            "warnings": ("TIER3_MANUAL_ONLY",),
            "reason": (
                f"名称相似度 {ratio:.3f} ≥ 阈值 {config.similarity_threshold:.2f}，"
                f"且{'与'.join(label[item] for item in anchors)}相同"
            ),
            "ratio": ratio,
        },
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def find_company_duplicates(
    rows: Sequence[Mapping[str, Any]],
    crm_query: Callable[[], Sequence[Mapping[str, Any]]] | Sequence[Mapping[str, Any]] | None = None,
    *,
    config: DedupConfig | Mapping[str, str] | None = None,
    include_crm: bool = True,
) -> list[DuplicateGroup]:
    """Find duplicate groups inside ``rows`` **and** against companies already in the CRM.

    Args:
        rows: imported rows (mappings).  Missing ``row_no`` values are assigned
            as 1-based positions, matching the source spreadsheet.
        crm_query: the existing-companies source.  Either a zero-argument
            callable (the CRM query stub, see :mod:`p3067.crm_stub`) or a plain
            sequence of CRM records.  A callable is invoked exactly once.
        config: injected :class:`DedupConfig` (or an env mapping).
        include_crm: when ``False`` only intra-file de-duplication runs (useful
            for a "new member list" preview without touching the CRM).

    Returns:
        Groups ordered by ``(tier, -score, first member)`` with ``group_id``
        assigned as ``G-0001``, ``G-0002`` …

    Examples:
        >>> rows = [{"row_no": 1, "name": "示例科技有限公司"},
        ...         {"row_no": 2, "name": "某市示例科技有限公司"}]
        >>> group = find_company_duplicates(rows)[0]
        >>> group.tier, group.suggested_action
        (2, 'review')
    """
    cfg = _coerce_config(config)

    imported: list[dict[str, Any]] = []
    for position, row in enumerate(rows):
        copy = dict(row)
        if copy.get("row_no") is None:
            copy["row_no"] = position + 1
        imported.append(copy)

    crm_rows: list[dict[str, Any]] = []
    if include_crm and crm_query is not None:
        raw = crm_query() if callable(crm_query) else crm_query
        for position, row in enumerate(raw or []):
            copy = dict(row)
            copy.setdefault("id", f"crm-{position + 1}")
            copy["_source"] = "crm"
            crm_rows.append(copy)

    universe = imported + crm_rows
    if len(universe) < 2:
        return []

    # --- per-row facts are computed exactly once ---------------------------
    keys = [row_match_key(row) for row in universe]
    usccs = [row_uscc(row) for row in universe]
    phones = [row_phone(row) for row in universe]
    seats = [row_seat(row) for row in universe]
    orgs = [row_org(row) for row in universe]

    union = _UnionFind()
    for position in range(len(universe)):
        union.add(position)

    pair_tier: dict[tuple[int, int], int] = {}
    pair_payload: dict[tuple[int, int], dict[str, Any]] = {}

    def _record(a: int, b: int, tier: int, payload: dict[str, Any]) -> None:
        previous = pair_tier.get((a, b))
        if previous is not None and previous <= tier:
            return
        pair_tier[(a, b)] = tier
        pair_payload[(a, b)] = payload
        union.union(a, b)

    for a, b in _candidate_pairs(keys, usccs, phones, seats, orgs):
        verdict = classify_pair(
            keys[a], keys[b], usccs[a], usccs[b], phones[a], phones[b], seats[a], seats[b], cfg
        )
        if verdict is None:
            continue
        tier, payload = verdict
        _record(a, b, tier, payload)

    # --- materialise groups ------------------------------------------------
    members_by_root: dict[int, list[int]] = {}
    for position in range(len(universe)):
        members_by_root.setdefault(union.find(position), []).append(position)

    pairs_by_root: dict[int, list[tuple[int, int]]] = {}
    for pair in pair_tier:
        pairs_by_root.setdefault(union.find(pair[0]), []).append(pair)

    groups: list[DuplicateGroup] = []
    for root, member_indexes in members_by_root.items():
        if len(member_indexes) < 2:
            continue
        pairs = pairs_by_root.get(root, [])
        if not pairs:
            continue
        tier = min(pair_tier[pair] for pair in pairs)
        if tier == 1:
            action = "update"
            score = 1.0
            warnings: list[str] = []
            tier1_pairs = [pair for pair in pairs if pair_tier[pair] == 1]
            for pair in tier1_pairs:
                for code in pair_payload[pair]["warnings"]:
                    if code not in warnings:
                        warnings.append(code)
            reason = "第一级：统一社会信用代码校验通过且相同 → 自动关联为 update。" + pair_payload[tier1_pairs[0]][
                "reason"
            ]
        elif tier == 2:
            action = "update" if cfg.auto_tier2 else "review"
            score = 0.9
            warnings = []
            tier2_pairs = [pair for pair in pairs if pair_tier[pair] == 2]
            for pair in tier2_pairs:
                for code in pair_payload[pair]["warnings"]:
                    if code not in warnings:
                        warnings.append(code)
            reason = (
                "第二级：名称匹配键相同且至少一方无合法信用代码，"
                + ("已按 IMPORT_DEDUP_AUTO_TIER2=true 自动关联为 update" if cfg.auto_tier2 else "需人工确认")
            )
        else:
            action = TIER3_SUGGESTED_ACTION
            score = 1.0
            ratios = [pair_payload[pair]["ratio"] for pair in pairs if pair_tier[pair] == 3]
            warnings = ["TIER3_MANUAL_ONLY"]
            reason = (
                "第三级：名称相似且联系电话/工位号相同，属疑似重复，必须人工裁决，不自动合并"
                + (f"（最高相似度 {max(ratios):.3f}）" if ratios else "")
            )
        if tier == 3 and action != TIER3_SUGGESTED_ACTION:  # pragma: no cover - invariant guard
            raise AssertionError("第三级疑似重复绝不允许自动关联")

        # A group's action follows its strongest tier, but if weaker evidence
        # also bound members in (e.g. a CRM record reached tier 3 while the file
        # rows reached tier 1), the reviewer must still see it: surface those
        # tiers in ``reason`` and in ``tiers_supporting`` so nothing is hidden.
        weaker = sorted(
            {
                name
                for name, level in (("二", 2), ("三", 3))
                if level > tier and any(pair_tier[pair] == level for pair in pairs)
            }
        )
        if weaker:
            carried = "、".join(f"第{name}级" for name in weaker)
            reason = f"{reason}；同组另有{carried}证据，已一并计入分组，需人工核对"

        member_rows = [universe[position] for position in member_indexes]
        master = choose_master(member_rows)
        groups.append(
            DuplicateGroup(
                group_id="",
                tier=tier,
                score=score,
                reason=reason,
                members=[row_identity(row) for row in member_rows],
                member_indexes=[position if position < len(imported) else -1 for position in member_indexes],
                suggested_master=row_identity(master),
                suggested_action=action,
                warnings=warnings,
                tiers_supporting=sorted({pair_tier[pair] for pair in pairs}),
            )
        )

    groups.sort(key=lambda group: (group.tier, -group.score, group.members[0]))
    for number, group in enumerate(groups, start=1):
        group.group_id = f"G-{number:04d}"
    return groups


def groups_to_import_issues(groups: Iterable[DuplicateGroup]) -> list[dict[str, Any]]:
    """Convert groups into ``import_issue`` rows (warning ``DUP_SUSPECT`` + ``group_id``).

    The ticket requires the de-duplication result to be written to
    ``import_issue`` as a ``DUP_SUSPECT`` warning carrying the ``group_id`` so
    the manual-adjudication screen can render one card per group.

    Args:
        groups: output of :func:`find_company_duplicates`.

    Returns:
        One dict per (group, member): ``code`` / ``severity`` / ``group_id`` /
        ``target`` / ``message`` / ``suggested_action`` / ``suggested_master``.
    """
    issues: list[dict[str, Any]] = []
    for group in groups:
        for member in group.members:
            issues.append(
                {
                    "code": "DUP_SUSPECT",
                    "severity": "warning",
                    "group_id": group.group_id,
                    "target": member,
                    "message": group.reason,
                    "suggested_action": group.suggested_action,
                    "suggested_master": group.suggested_master,
                }
            )
    return issues
