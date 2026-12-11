"""Command-line entry point for the three-tier company de-duplicator (ticket 3067).

Usage (from the project root)::

    python solution/scripts/dedup_cli.py --input rows.json
    python solution/scripts/dedup_cli.py --input rows.json --crm crm.json --out groups.json
    python solution/scripts/dedup_cli.py --perf --input fixtures/companies_10000.json --runs 3

``--input`` is the import file (a JSON array of row objects); ``--crm`` is the
"companies already in the CRM" answer, i.e. exactly what the CRM query stub
returns, so the CLI exercises the same code path as an importer would.

Exit codes: ``0`` success, ``2`` bad arguments / unreadable input.  A row the
de-duplicator cannot read is reported as a warning and never aborts the batch.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve()
#: ``p3067`` lives next to this script inside one root.  The same script ships in
#: two layouts -- the project repository (``<root>/solution/scripts/``) and the
#: delivery tree (``Delivery/solution/scripts/``, where it is also invoked as
#: ``solution/scripts/dedup_cli.py``) -- so the package root is the first directory
#: that actually contains ``p3067/``, never a hard-coded depth.  Falling back to
#: ``<repo>/solution`` keeps the project layout working even from a copied file.
_CANDIDATES = (
    SCRIPT.parents[1],                  # <repo>/solution  or  Delivery/solution
    SCRIPT.parents[2] / "solution",     # <repo>/solution  when copied deeper
    SCRIPT.parents[2],                  # Delivery/  (package at the root)
)
SOLUTION = next(
    (path for path in _CANDIDATES if (path / "p3067" / "__init__.py").is_file()),
    SCRIPT.parents[1],
)
if str(SOLUTION) not in sys.path:
    sys.path.insert(0, str(SOLUTION))

from p3067 import crm_query_stub, find_company_duplicates, groups_to_import_issues  # noqa: E402
from p3067.dedup import DedupConfig, duplicate_env_config  # noqa: E402


def _load(path: Path) -> list[dict]:
    """Read a JSON array of rows (or an object with a ``rows`` member)."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("rows") or []
    if not isinstance(payload, list):
        raise ValueError(f"{path} 必须是 JSON 数组或含 rows 的对象")
    return [row for row in payload if isinstance(row, dict)]


def _write(payload: object, out: Path | None) -> None:
    """Print to stdout and, when ``out`` is given, also write the file."""
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.write(text)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")


def cmd_dedup(args: argparse.Namespace) -> int:
    """Run the de-duplication once and print groups + import issues."""
    rows = _load(Path(args.input))
    crm_rows = _load(Path(args.crm)) if args.crm else []
    started = time.perf_counter()
    groups = find_company_duplicates(rows, crm_query=crm_query_stub(crm_rows) if crm_rows else None)
    elapsed = time.perf_counter() - started
    issues = groups_to_import_issues(groups)
    _write(
        {
            "ok": True,
            "input_rows": len(rows),
            "crm_rows": len(crm_rows),
            "groups": [group.as_dict() for group in groups],
            "import_issues": issues,
            "config": duplicate_env_config().as_dict(),
            "elapsed_seconds": round(elapsed, 4),
            "data_notice": "全部样本为虚构数据，电话仅作占位，请勿拨打",
        },
        Path(args.out) if args.out else None,
    )
    return 0


def cmd_perf(args: argparse.Namespace) -> int:
    """Measure the de-duplication on ``--input`` and report the median elapsed time."""
    rows = _load(Path(args.input))
    config = duplicate_env_config()
    samples: list[float] = []
    groups: list = []
    for _ in range(max(1, args.runs)):
        started = time.perf_counter()
        groups = find_company_duplicates(rows, config=config)
        samples.append(time.perf_counter() - started)
    median = statistics.median(samples)
    budget = float(args.budget)
    _write(
        {
            "ok": median < budget,
            "rows": len(rows),
            "runs": len(samples),
            "samples_seconds": [round(value, 4) for value in samples],
            "elapsed_seconds": round(median, 4),
            "budget_seconds": budget,
            "groups_found": len(groups),
            "python": sys.version.split()[0],
            "note": "单机单线程实测中位数，不是生产环境承诺",
        },
        Path(args.out) if args.out else None,
    )
    return 0 if median < budget else 1


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="dedup_cli.py",
        description="会员企业三级查重 find_company_duplicates（全部样本为虚构数据）",
    )
    parser.add_argument("--input", required=True, help="导入文件（JSON 数组）")
    parser.add_argument("--crm", default=None, help="CRM 已有企业（JSON 数组，接口桩返回形态）")
    parser.add_argument("--out", default=None, help="把结果同时写入该文件")
    parser.add_argument("--perf", action="store_true", help="只做耗时测量，不输出分组明细")
    parser.add_argument("--runs", type=int, default=3, help="--perf 的重复次数（默认 3）")
    parser.add_argument("--budget", type=float, default=30.0, help="--perf 的预算秒数（默认 30）")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch; return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    path = Path(args.input)
    if not path.is_file():
        print(json.dumps({"ok": False, "error": f"输入文件不存在：{path}"}, ensure_ascii=False))
        return 2
    if args.crm and not Path(args.crm).is_file():
        print(json.dumps({"ok": False, "error": f"CRM 文件不存在：{args.crm}"}, ensure_ascii=False))
        return 2
    try:
        return cmd_perf(args) if args.perf else cmd_dedup(args)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
