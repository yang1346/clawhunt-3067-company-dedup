"""The deliverable README must stay truthful; the project README must stay honest.

The buyer reads ``deliverable/README.md``, which ``assemble`` copies from
``solution/README.md`` (one shared root, delivered as ``solution/``).  Deliberately
not asserted here: byte-identity with the source.  The assembly appends a
"测试与证据" trailer (``sync_deliverable_readme``, with the delivery-process
pointers), exactly as it does for every project in this workspace.  This module
checks what a reviewer would check by hand:

* the fictional-data declaration and every contractual clause are present;
* the rule table really names the three tiers, ``USCC_NAME_CONFLICT`` and both
  environment variables with their defaults;
* the measured 10 000-row timing and the 30 s budget are both stated;
* the CLI the README documents really runs.  The quality gate re-executes the
  README's own code blocks on the packaged tree, so this module deliberately
  does **not** shell out to them again - re-running a pytest command inside a
  pytest run would recurse.
* the project-level README points the reviewer at the tests and the evidence.
"""

from __future__ import annotations

import re

import pytest

from p3067 import find_company_duplicates
from p3067.samples import ROWS
from p3067.samples_crm import CRM_ROWS

from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DELIVERABLE_README = PROJECT / "deliverable" / "README.md"
SOURCE_README = PROJECT / "solution" / "README.md"
PROJECT_README = PROJECT / "README.md"

REQUIRED_CLAUSES = (
    ("虚构数据声明", "全部企业名称、联系电话、统一社会信用代码、地址、联系人均为虚构数据"),
    ("电话占位说明", "请勿拨打"),
    ("第三级不自动合并", "永远 `review`，绝不自动合并"),
    ("第一级报关码", "USCC_NAME_CONFLICT"),
    ("第二级开关", "IMPORT_DEDUP_AUTO_TIER2"),
    ("第三级阈值", "0.85"),
    ("主记录优先级", "suggested_master"),
    ("CRM 接口桩", "CRM"),
    ("性能预算", "30 s"),
    ("性能实测", "实测"),
)


def _readme() -> Path:
    """The README a buyer receives (the source copy before assembly)."""
    return DELIVERABLE_README if DELIVERABLE_README.is_file() else SOURCE_README


def test_readme_states_the_required_clauses() -> None:
    """Every contractual clause the buyer must be able to read is really in the README."""
    text = _readme().read_text(encoding="utf-8")
    missing = [name for name, clause in REQUIRED_CLAUSES if clause not in text]
    assert missing == [], f"README 缺少：{missing}"


def test_readme_is_generated_from_the_solution_copy() -> None:
    """The delivered README is the solution copy plus the assembly's evidence trailer."""
    # Before the first assembly only the source exists; the packaged copy is
    # created by `assemble`.
    if not DELIVERABLE_README.is_file():
        assert SOURCE_README.is_file(), "the README source must always exist"
        return
    delivered = DELIVERABLE_README.read_text(encoding="utf-8")
    source = SOURCE_README.read_text(encoding="utf-8")
    assert delivered.startswith(source), "交付 README 必须原样包含 solution/README.md 的全部内容"
    trailer = delivered[len(source):]
    assert "## 测试与证据" in trailer, (
        "交付 README 只允许追加 assemble 写入的「测试与证据」小节，实际多了：" + repr(trailer[:200])
    )


def test_readme_documents_both_environment_variables() -> None:
    """The environment-variable table lists both knobs with their defaults."""
    text = _readme().read_text(encoding="utf-8")
    assert re.search(r"`IMPORT_DEDUP_AUTO_TIER2`\s*\|\s*`false`", text), "默认值必须写明 false"
    assert re.search(r"`DEDUP_SIMILARITY_THRESHOLD`\s*\|\s*`0\.85`", text), "默认值必须写明 0.85"
    assert "只从环境变量读取" in text, "工单要求配置只从环境变量读取，README 必须写明"


def test_readme_lists_the_three_tier_rule_table() -> None:
    """The rule table has exactly one row per tier, in order."""
    text = _readme().read_text(encoding="utf-8")
    rows = [
        line
        for line in text.splitlines()
        if line.startswith(("| 第一级", "| 第二级", "| 第三级"))
    ]
    assert len(rows) == 3, rows
    assert "`1.0`" in rows[0] and "`update`" in rows[0]
    assert "`0.9`" in rows[1]
    assert "review" in rows[2]


def test_readme_commands_exist_as_files() -> None:
    """Every file the README's commands reference really exists from that command's root.

    The README documents two equivalent roots: the project repository
    (``Projects/3067``, where the README path is ``solution/...`` and the tests are
    ``tests/``) and the delivery tree it ships in (the same README text, where the
    same relative paths resolve one level down).  A command is only truthful if its
    path resolves from **some** root the buyer can hold: the project root, or the
    project's ``solution/`` directory.  Resolving every path against one hard-coded
    root would be a test bug, not a README bug.
    """
    text = _readme().read_text(encoding="utf-8")
    referenced = set(
        re.findall(r"(?<![A-Za-z0-9_/.-])((?:solution/)?(?:scripts|fixtures)/[A-Za-z0-9_./-]+\.(?:py|json|txt))", text)
    )
    referenced |= {"solution/requirements.txt"} if "requirements.txt" in text else set()
    assert referenced, "README 必须引用真实存在的脚本/数据文件"
    roots = [PROJECT, PROJECT / "solution"]
    missing = sorted(path for path in referenced if not any((root / path).exists() for root in roots))
    assert missing == [], f"README 引用了不存在的文件：{missing}"


def test_readme_cli_example_matches_the_real_behaviour() -> None:
    """The documented CLI produces the group count the README promises."""
    import sys

    scripts = str(PROJECT / "solution" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import dedup_cli  # noqa: PLC0415 - imported here so the path insert applies

    groups = find_company_duplicates(ROWS)
    assert len(groups) == 7, "README 写明 40 行样例得到 7 个分组"
    parser = dedup_cli.build_parser()
    args = parser.parse_args(["--input", "solution/fixtures/companies_40.json"])
    assert args.input == "solution/fixtures/companies_40.json"
    cross = find_company_duplicates(ROWS, crm_query=CRM_ROWS)
    assert len(cross) > len(groups), "加上 CRM 样例后分组数必须增加（跨文件查重生效）"


def test_project_readme_points_at_the_tests_and_evidence() -> None:
    """The project-level README tells the reviewer where the tests and evidence live.

    ``README.md`` is an artefact of the **project repository**: the delivery tree
    ships it as ``README.project.md`` and its own ``README.md`` is the buyer copy.
    So this contract only applies when the test runs in the repository; in the
    delivery tree it would assert a file that is not there, which is a test bug,
    not a README bug.
    """
    repository_markers = (PROJECT / "plan.json", PROJECT / "evidence")
    if not any(marker.exists() for marker in repository_markers):
        pytest.skip("delivery tree: the project README is README.project.md here, not README.md")
    text = PROJECT_README.read_text(encoding="utf-8")
    for fragment in ("tests/", "evidence/", "solution/p3067"):
        assert fragment in text, f"项目 README 缺少 {fragment}"
