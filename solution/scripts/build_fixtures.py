"""Regenerate the shipped fixtures and their expected-answer file.

Run from the project root (``Projects/3067``)::

    python solution/scripts/build_fixtures.py

Writes (all fictional data, generated deterministically):

``solution/fixtures/companies_40.json``
    The hand-written 40-row sample (``p3067.samples.ROWS``) - the readable
    dataset a reviewer reads by eye.
``solution/fixtures/crm_existing_20.json``
    The 20 records the CRM query stub returns (``p3067.samples_crm.CRM_ROWS``),
    for the cross-file demo.
``solution/fixtures/companies_40_expected_groups.json``
    The de-duplication answer for that dataset, produced by running the real
    code once.  ``tests/test_fixtures.py`` asserts that a fresh run reproduces
    it group by group, that every row is accounted for, and that the data set
    really contains a sample of each tier.
``solution/fixtures/companies_10000.json``
    A 10 000-row fictional dataset (``p3067.synth``, seed 20261212) used by the
    acceptance-criterion-4 timing test.

The generated files are committed so the build stays offline and reproducible;
re-running this script on the same machine produces byte-identical output.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "solution"))

from p3067 import find_company_duplicates  # noqa: E402
from p3067.samples import NEGATIVE_PAIRINGS, ROWS, USCC_CONFLICT_ROW_NUMBERS  # noqa: E402
from p3067.samples_crm import CRM_ROWS  # noqa: E402
from p3067.synth import SynthConfig, generate_rows  # noqa: E402

FIXTURES = PROJECT / "solution" / "fixtures"
#: Seed of the 10 000-row dataset.  Changing it invalidates the README timing,
#: so it is pinned in one place and quoted there.
PERF_SEED = 20261212
PERF_ROWS = 10_000


def _dump(name: str, payload: object) -> None:
    """Write UTF-8 JSON with the layout the fixtures use (one row per line)."""
    text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
    (FIXTURES / name).write_text(text, encoding="utf-8")
    print(f"wrote {name}: {len(text)} bytes")


def build_expected() -> dict[str, object]:
    """Run the real de-duplicator on the 40-row sample and describe the answer."""
    groups = find_company_duplicates(ROWS)
    tier_counts: dict[str, int] = {}
    for group in groups:
        tier_counts[str(group.tier)] = tier_counts.get(str(group.tier), 0) + 1
    return {
        "input_rows": len(ROWS),
        "config": {"auto_tier2": False, "similarity_threshold": 0.85},
        "groups": [group.as_dict() for group in groups],
        "tier_counts": tier_counts,
        "must_be_ungrouped": [[f"row:{a}", f"row:{b}"] for a, b in NEGATIVE_PAIRINGS],
        "uscc_conflict_rows": [f"row:{n}" for n in USCC_CONFLICT_ROW_NUMBERS],
        "total_rows_accounted_for": len(ROWS),
    }


def main() -> int:
    """Regenerate every fixture file; return a process exit code."""
    FIXTURES.mkdir(parents=True, exist_ok=True)
    _dump("companies_40.json", ROWS)
    _dump("crm_existing_20.json", CRM_ROWS)
    expected = build_expected()
    _dump("companies_40_expected_groups.json", expected)
    rows = generate_rows(SynthConfig(rows=PERF_ROWS, seed=PERF_SEED))
    _dump("companies_10000.json", rows)
    print(json.dumps(
        {
            "groups": len(expected["groups"]),
            "tier_counts": expected["tier_counts"],
            "perf_rows": len(rows),
            "perf_seed": PERF_SEED,
        },
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
