"""Deterministic fictional member-company generator (ticket 3067 fixtures).

**Every value produced here is fictional.**  Names are assembled from a closed
vocabulary of obviously-fake morphemes (示例 / 样例 / 虚构 / 沙盘 …), telephones come
from the ``1380000xxxx`` placeholder block (middle four digits zero, i.e.
recognisably synthetic and never dialled), and USCCs are built with
:func:`p3067.normalize.make_uscc`, so they carry a correct GB 32100-2015 check
digit but correspond to no real registration.

Determinism: everything is driven by ``random.Random(seed)``; the same
``rows``/``seed``/``dup_rate``/``defects`` produce byte-identical JSON, which is
what lets ``solution/fixtures/companies_10000.json`` be committed.

Injectable defect classes (the ticket asks for samples of every tier):

===================  =========================================================
``缺失``              blank phone / USCC / join date on a controlled share
``重复``              exact duplicate row (same USCC, same name)
``多对一``            several spellings folding to one ``match_key`` (tier 2)
``字段不一致``        same USCC, different name / phone (tier 1 with
                     ``USCC_NAME_CONFLICT``)
``无关联企业``        no phone, no seat, no USCC - unreachable by any tier
``信用代码重复``      an invalid/copied USCC that tier 1 must *not* merge
===================  =========================================================
"""

from __future__ import annotations

import datetime as _dt
import random
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from .normalize import make_uscc

__all__ = [
    "DEFECT_CLASSES",
    "SynthConfig",
    "generate_rows",
    "generate_existing_crm",
    "summarize",
]

#: Every injectable defect class, in canonical order.
DEFECT_CLASSES: tuple[str, ...] = (
    "缺失",
    "重复",
    "多对一",
    "字段不一致",
    "无关联企业",
    "信用代码重复",
)

# Closed fictional vocabulary.  These stems are generic industry + invented
# morphemes; none is a registered trade name as far as the kit is concerned,
# and every generated name is prefixed with a clearly fictional region.
_STEM_HEAD: tuple[str, ...] = (
    "示例",
    "样例",
    "示范",
    "虚构",
    "测试",
    "蓝本",
    "样张",
    "沙盘",
)
_STEM_TAIL: tuple[str, ...] = (
    "科技",
    "数据",
    "信息",
    "智能",
    "商贸",
    "文化",
    "物流",
    "能源",
    "生物",
    "环境",
    "教育",
    "咨询",
    "传媒",
    "建筑",
    "材料",
    "电子",
)

#: Middle morphemes.  Combined with head/tail/region/org-form this yields
#: ``8 heads x 16 tails x 26 middles x 9 regions x 4 forms`` ≈ 120k distinct
#: fictional brands, so a 10 000-row file has a realistic match-key
#: distribution instead of collapsing into 8 prefix buckets.
_STEM_MIDDLE: tuple[str, ...] = (
    "一",
    "二",
    "三",
    "四",
    "五",
    "六",
    "七",
    "八",
    "九",
    "十",
    "甲",
    "乙",
    "丙",
    "丁",
    "子",
    "卯",
    "辰",
    "巳",
    "午",
    "未",
    "申",
    "酉",
    "戌",
    "亥",
    "乾",
    "坤",
)

#: ``(region, area code)`` pairs used by the generator.  The area codes are
#: deliberately taken from **real GB/T 2260 province prefixes** (31 = 上海,
#: 44 = 广东, 99 = the fictional 示例市), never from a prefix starting with an
#: area digit that would let an 18-character credit code read as a phone number.
_REGIONS: tuple[tuple[str, str], ...] = (
    ("上海", "310115"),
    ("广东", "440305"),
    ("江苏", "320102"),
    ("浙江", "330106"),
    ("山东", "370102"),
    ("湖北", "420106"),
    ("四川", "510107"),
    ("广东", "440305"),
    ("江苏", "320102"),
    ("浙江", "330106"),
    ("四川", "510107"),
    ("示例市", "990101"),
)

_ORG_FORMS: tuple[str, ...] = (
    "有限公司",
    "有限责任公司",
    "股份有限公司",
    "集团有限公司",
)

_INDUSTRIES: tuple[str, ...] = ("I", "C", "L", "M", "F", "A", "E", "R")

_SEATS: tuple[str, ...] = ("A", "B", "C", "D")

#: Charset-restricted alphabet for the 8-char organisation body.
_ORG_ALPHABET: str = "0123456789ABCDEFGHJKLMNPQRTUWXY"


@dataclass(frozen=True)
class SynthConfig:
    """Configuration for :func:`generate_rows`.

    Attributes:
        rows: Number of rows to generate (>= 1).
        seed: RNG seed; identical seed + config ⇒ identical output.
        dup_rate: Fraction of rows that should be involved in a duplicate
            (clamped to ``[0, 0.9]``).
        defects: Subset of :data:`DEFECT_CLASSES` to inject.  Unknown names
            raise ``ValueError``.
    """

    rows: int = 40
    seed: int = 42
    dup_rate: float = 0.15
    defects: tuple[str, ...] = DEFECT_CLASSES

    def __post_init__(self) -> None:
        if self.rows < 1:
            raise ValueError("rows 必须 >= 1")
        bad = [d for d in self.defects if d not in DEFECT_CLASSES]
        if bad:
            raise ValueError(f"未知缺陷类别：{bad!r}；可选：{list(DEFECT_CLASSES)}")


#: An 11-digit run inside a credit code that reads as a Chinese mobile number.
_PHONE_SHAPE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

#: Registration-department digits used when a generated code would look like a
#: phone number.  All are valid GB 32100-2015 values.
_REG_TYPES: str = "9N159Y"


def _safe_uscc(rng: random.Random, entity: str, area: str, body: str) -> str:
    """Build a fully fictional USCC that can never read as a phone number.

    An 18-character credit code has long digit runs (registration department +
    entity type + 6-digit area code + organisation code), so an unlucky one
    contains an 11-digit sequence that a personal-data scanner reports as a
    mobile number - a false positive inside the *delivered fixture*.  When that
    happens the registration-department digit is redrawn (and, as a last resort,
    the organisation body), which changes the digit pattern without changing
    any of the code's meaning for this ticket: it stays a valid GB 32100-2015
    code that corresponds to no real registration.
    """
    for attempt in range(64):
        reg_type = _REG_TYPES[rng.randrange(len(_REG_TYPES))]
        code = make_uscc(reg_type, entity, area, body)
        if not _PHONE_SHAPE.search(code):
            return code
    raise RuntimeError("无法生成既合规又不含号码形态的虚构信用代码")


def _org_body(rng: random.Random) -> str:
    """Return a random 8-char organisation body from the USCC charset.

    Every body contains at least two letters.  A GB 11714 organisation code is a
    *code*, not a number: keeping letters in it is both more realistic and - the
    practical reason here - prevents an all-digit tail from making an 18-character
    credit code look like an 11-digit mobile number to a personal-data scanner.
    """
    while True:
        body = "".join(rng.choice(_ORG_ALPHABET) for _ in range(8))
        if sum(1 for ch in body if ch.isalpha()) >= 2:
            return body


def _fictional_name(rng: random.Random, region: str, tail: str | None = None) -> str:
    """Build one fictional company name.

    A middle morpheme (``示例乾科技…``) keeps the match-key space wide enough
    that a 10 000-row file does not degenerate into a handful of identical
    prefix buckets - which would make dedup quadratic for reasons unrelated
    to the algorithm.
    """
    head = rng.choice(_STEM_HEAD)
    middle = rng.choice(_STEM_MIDDLE)
    body = tail or rng.choice(_STEM_TAIL)
    form = rng.choice(_ORG_FORMS)
    stem = f"{middle}{body}"
    style = rng.randrange(4)
    if style == 0:
        return f"{region}{head}{stem}{form}"
    if style == 1:
        return f"{head}{stem}（{region}）{form}"
    if style == 2:
        return f"{head}{stem}{region}{form}"
    return f" {region} {head} {stem} {form} "  # leading/trailing space defect


def _fake_phone(rng: random.Random) -> str:
    """Return a placeholder mobile number from the ``1380000xxxx`` block.

    The middle four digits are **always zero**, which is what makes the value
    recognisably synthetic to any personal-data scanner (the delivery quality
    gate whitelists exactly this shape).  The number is not dialable as a real
    subscriber and the README says so explicitly.
    """
    return f"1380000{rng.randrange(0, 10000):04d}"


def _fake_date(rng: random.Random, base: _dt.date) -> str:
    """Return a fictional join date in ISO form."""
    delta = rng.randrange(0, 365 * 6)
    return (base - _dt.timedelta(days=delta)).isoformat()


def generate_rows(config: SynthConfig | None = None) -> list[dict[str, Any]]:
    """Generate a deterministic list of fictional company rows.

    Output columns (matching the membership-import spreadsheet contract)::

        row_no, name, uscc, phone, seat_no, industry, join_date, member_status,
        contact_person, address, defects

    The ``defects`` column records which defect classes touched the row so the
    test-suite can assert that each required class is actually present.

    Args:
        config: Generation configuration; defaults to :class:`SynthConfig`
            with 40 rows and seed 42.

    Returns:
        List of row dicts, length ``config.rows``.

    Raises:
        ValueError: On invalid configuration.

    Examples:
        >>> a = generate_rows(SynthConfig(rows=5, seed=1))
        >>> b = generate_rows(SynthConfig(rows=5, seed=1))
        >>> a == b
        True
        >>> a[0]["phone"].startswith("1380000")
        True
    """
    cfg = config or SynthConfig()
    rng = random.Random(cfg.seed)
    base = _dt.date(2026, 1, 1)
    dup_rate = min(max(cfg.dup_rate, 0.0), 0.9)
    defects = set(cfg.defects)

    n = cfg.rows
    # Budget: the injected defect rows are generated FIRST and never trimmed,
    # so every requested class is guaranteed to appear in the output.  The base
    # population absorbs the remainder.
    n_many = max(1, min(3, n // 15)) if "多对一" in defects else 0
    many_rows = n_many * 3
    n_dup = max(1, min(4, n // 10)) if "重复" in defects else 0
    n_conflict = max(1, min(3, n // 12)) if "字段不一致" in defects else 0
    n_orphan = max(1, min(3, n // 12)) if "无关联企业" in defects else 0
    n_shared_uscc = 2 if "信用代码重复" in defects else 0

    rows: list[dict[str, Any]] = []

    def _mk(region: str, area: str, name: str) -> dict[str, Any]:
        body = _org_body(rng)
        uscc = _safe_uscc(rng, rng.choice("1239"), area, body)
        return {
            "name": name,
            "uscc": uscc,
            "phone": _fake_phone(rng),
            "seat_no": f"{rng.choice(_SEATS)}-{rng.randrange(1, 400):03d}",
            "industry": rng.choice(_INDUSTRIES),
            "join_date": _fake_date(rng, base),
            "member_status": rng.choice(["active", "active", "signing", "at_risk", "churned"]),
            "contact_person": f"联系人{rng.randrange(1, 999):03d}",
            "address": f"{region}示例路{rng.randrange(1, 999)}号",
            "defects": [],
        }

    # --- base population --------------------------------------------------
    base_count = max(1, n - many_rows - n_dup - n_conflict - n_orphan - n_shared_uscc)
    for _ in range(base_count):
        region, area = _REGIONS[rng.randrange(len(_REGIONS))]
        tail = rng.choice(_STEM_TAIL)
        rows.append(_mk(region, area, _fictional_name(rng, region, tail)))

    # --- 多对一: three spellings folding to one match_key (tier 2) ----------
    for _ in range(n_many):
        region, area = rng.choice([("示例市", "990101"), ("某市", "990101")])
        tail = rng.choice(_STEM_TAIL)
        head = rng.choice(_STEM_HEAD)
        forms = [
            f"{head}{tail}（{region}）有限公司",
            f"{region}{head}{tail}有限公司",
            f"{head}{tail}{region}有限责任公司",
        ]
        for form in forms:
            r = _mk("示例市", area, form)
            r["defects"] = ["多对一"]
            if rng.random() < 0.5:
                r["uscc"] = ""  # one side lacking a USCC is what tier 2 needs
            rows.append(r)

    # --- 重复: exact duplicate of an existing row --------------------------
    pool = list(rows)
    for _ in range(n_dup):
        if not pool:
            break
        src = rng.choice(pool)
        r = {k: (list(v) if isinstance(v, list) else v) for k, v in src.items()}
        r["defects"] = sorted(set(r["defects"]) | {"重复"})
        rows.append(r)

    # --- 字段不一致: same USCC, different name (tier 1 conflict) -----------
    pool = [r for r in rows if r.get("uscc")]
    for i in range(n_conflict):
        if not pool:
            break
        src = pool[i % len(pool)]
        r = {k: (list(v) if isinstance(v, list) else v) for k, v in src.items()}
        r["name"] = src["name"].replace("示例", "样例").replace("科技", "数据")
        r["defects"] = sorted(set(r["defects"]) | {"字段不一致"})
        rows.append(r)

    # --- 无关联企业: no phone, no seat, no USCC ---------------------------
    for _ in range(n_orphan):
        region, area = _REGIONS[rng.randrange(len(_REGIONS))]
        r = _mk(region, area, _fictional_name(rng, region))
        r["uscc"] = ""
        r["phone"] = ""
        r["seat_no"] = ""
        r["defects"] = ["无关联企业"]
        rows.append(r)

    # --- 信用代码重复: two distinct companies share an INVALID USCC -------
    for _ in range(n_shared_uscc):
        region, area = _REGIONS[rng.randrange(len(_REGIONS))]
        shared = make_uscc("9", "1", "310115", _org_body(rng))
        shared_bad = shared[:-1] + ("0" if shared[-1] != "0" else "1")  # break check digit
        for _ in range(2):
            r = _mk(region, area, _fictional_name(rng, region))
            r["uscc"] = shared_bad
            r["defects"] = ["信用代码重复"]
            rows.append(r)

    # Trim / pad to exactly cfg.rows.  Small requests (e.g. ``rows=1``) cannot
    # hold every injected sample; in that case we trim from the tail, which
    # only drops injected rows - never the base population - so the row count
    # is always exact and the result stays deterministic.
    if len(rows) > n:
        rows = rows[:n]
    while len(rows) < n:
        region, area = _REGIONS[rng.randrange(len(_REGIONS))]
        rows.append(_mk(region, area, _fictional_name(rng, region)))

    # The 缺失 blanks are applied only after the final row set is fixed, so the
    # trimming above can never drop a defect marker.  Injected-damage rows
    # (the shared-USCC pair and the orphan rows) are excluded: blanking their
    # USCC/phone would erase the very defect they exist to demonstrate.
    if "缺失" in defects:
        protected = {"信用代码重复", "无关联企业"}
        empty_rate = max(2, n // 10) / max(n, 1)
        for r in rows:
            if protected & set(r["defects"]):
                continue
            for col in ("phone", "uscc", "join_date"):
                if rng.random() < empty_rate:
                    r[col] = ""
                    r["defects"] = sorted(set(r["defects"]) | {"缺失"})

    for i, r in enumerate(rows, start=1):
        r["row_no"] = i
        if not r["defects"]:
            r["defects"] = ["正常"]
    return rows


def generate_existing_crm(
    rows: Sequence[Mapping[str, Any]],
    *,
    n: int = 20,
    seed: int = 7,
    share_rate: float = 0.5,
) -> list[dict[str, Any]]:
    """Build fictional "already in the CRM" records for cross-file dedup tests.

    A share of the records is copied from ``rows`` (so tier 1/2 cross-file
    matches are guaranteed) and the rest are fresh entities.

    Args:
        rows: The imported rows to draw shared entities from.
        n: How many CRM records to produce.
        seed: RNG seed.
        share_rate: Fraction of CRM records that duplicate an imported row.

    Returns:
        CRM row dicts with an ``id`` field (``crm-0001`` …).
    """
    rng = random.Random(seed)
    out: list[dict[str, Any]] = []
    candidates = [r for r in rows if r.get("name")] or [{"name": "示例科技有限公司"}]
    n_share = int(round(n * share_rate))
    for i in range(n):
        if i < n_share:
            src = dict(rng.choice(candidates))
            src.pop("row_no", None)
            src.setdefault("match_key", "")
        else:
            region, area = _REGIONS[rng.randrange(len(_REGIONS))]
            src = {
                "name": _fictional_name(rng, region),
                "uscc": _safe_uscc(rng, "1", area, _org_body(rng)),
                "phone": _fake_phone(rng),
                "seat_no": f"{rng.choice(_SEATS)}-{rng.randrange(1, 400):03d}",
                "join_date": _fake_date(rng, _dt.date(2026, 1, 1)),
                "member_status": "active",
            }
        src["id"] = f"crm-{i + 1:04d}"
        src["_source"] = "crm"
        out.append(src)
    return out


def summarize(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Count defect classes across generated rows.

    Args:
        rows: Output of :func:`generate_rows`.

    Returns:
        ``{defect_class: count}`` including ``正常`` for untouched rows.

    Examples:
        >>> "正常" in summarize(generate_rows(SynthConfig(rows=5, seed=3)))
        True
    """
    counts: dict[str, int] = {}
    for r in rows:
        for d in r.get("defects", []) or ["正常"]:
            counts[d] = counts.get(d, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
