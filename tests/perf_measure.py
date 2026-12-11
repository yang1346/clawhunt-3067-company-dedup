"""Write the recorded performance measurement (ticket 3067, acceptance criterion #4).

This is the *performance test script* the ticket asks for.  Run it from the
project root::

    python tests/perf_measure.py --runs 3

It loads ``solution/fixtures/companies_10000.json`` (10 000 fictional rows),
runs the real entry point ``--runs`` times, prints every sample, and writes the
median plus the environment to ``solution/fixtures/perf_measurement.json``.  The
number recorded there is the one the buyer-facing README quotes; the record ships
with the delivery (``deliverable/solution/fixtures/perf_measurement.json``) so a
buyer can reconcile the README against it, and acceptance criterion #4
re-measures live in ``tests/test_criteria_04.py`` and refuses a README figure
that is better than what the machine actually achieves.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT / "solution") not in sys.path:
    sys.path.insert(0, str(PROJECT / "solution"))

from p3067 import find_company_duplicates  # noqa: E402
from p3067.dedup import DedupConfig  # noqa: E402

DATASET = PROJECT / "solution" / "fixtures" / "companies_10000.json"
#: The record ships with the delivery (``solution/fixtures/`` is mirrored into the
#: deliverable), so the buyer can reconcile the README against it.
OUT_PATH = PROJECT / "solution" / "fixtures" / "perf_measurement.json"
BUDGET_SECONDS = 30.0
DEFAULT_RUNS = 3


def measure(runs: int = DEFAULT_RUNS) -> dict[str, object]:
    """Run de-duplication ``runs`` times over the 10 000-row file.

    Args:
        runs: number of timed repetitions; the median is reported.

    Returns:
        A JSON-ready record: samples, median, budget verdict, group count,
        configuration and the environment it ran on.
    """
    rows = json.loads(DATASET.read_text(encoding="utf-8"))
    config = DedupConfig(auto_tier2=False, similarity_threshold=0.85)
    samples: list[float] = []
    groups: list = []
    for _ in range(max(1, runs)):
        started = time.perf_counter()
        groups = find_company_duplicates(rows, config=config)
        samples.append(time.perf_counter() - started)
    median = statistics.median(samples)
    return {
        "rows": len(rows),
        "dataset": DATASET.relative_to(PROJECT).as_posix(),
        "runs": len(samples),
        "samples_seconds": [round(value, 4) for value in samples],
        "elapsed_seconds": round(median, 4),
        "budget_seconds": BUDGET_SECONDS,
        "within_budget": median < BUDGET_SECONDS,
        "headroom_factor": round(BUDGET_SECONDS / median, 1) if median else None,
        "groups_found": len(groups),
        "config": config.as_dict(),
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "note": "样本为虚构数据；耗时为本机实测中位数，不是生产环境承诺",
    }


def write(record: dict[str, object]) -> Path:
    """Persist ``record`` to ``solution/fixtures/perf_measurement.json``."""
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return OUT_PATH


def test_perf_measurement_written() -> None:
    """Criterion #4 support: a real single run stays in budget and is persisted."""
    record = measure(runs=1)
    write(record)
    assert record["rows"] == 10_000
    assert record["within_budget"] is True
    assert record["elapsed_seconds"] < BUDGET_SECONDS


def main(argv: list[str] | None = None) -> int:
    """Measure, print, persist; exit 0 when inside the budget."""
    parser = argparse.ArgumentParser(description="10000 行虚构会员企业查重耗时测量")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help="重复次数（默认 3，取中位数）")
    args = parser.parse_args(argv)
    record = measure(runs=args.runs)
    path = write(record)
    print(json.dumps(record, ensure_ascii=False, indent=2))
    print(f"wrote {path.relative_to(PROJECT).as_posix()}", file=sys.stderr)
    return 0 if record["within_budget"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
