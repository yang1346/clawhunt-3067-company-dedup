# 交付物 — #3067 【S2-IMP-014】会员空间平台 · 清洗规则：会员企业三级查重与疑似重复分组

本文件是买家可见的 README（项目仓库与交付树共用同一份）。代码、虚构数据与测试源码都在这里：
代码与数据在 `solution/` 下，测试在 `tests/` 下（同一个相对路径在两个根目录下都可运行）。
真实执行记录与逐条证据见 `PLAN.md` 第 5 节以及项目 `evidence/` 下的
RUNLOG / CRITERIA_EVIDENCE / QUALITY_REPORT。

> ### 数据声明（请先读）
> **本交付中的全部企业名称、联系电话、统一社会信用代码、地址、联系人均为虚构数据。**
> 名称由封闭词表（示例 / 样例 / 虚构 / 沙盘 …）拼接；电话列一律取自 `1380000xxxx` **占位段**
> （中间四位恒为 0，一眼可辨为合成数据），**不指向任何真实用户，请勿拨打**；信用代码用本包自带的 GB 32100-2015 算法生成，校验位正确
> 但对应并不存在的登记记录。交付中不出现客户名称，不含任何真实个人信息或企业信息。
> 全部计算离线完成，不引入任何向境外发送数据的第三方 SDK。

---

## 1. 本次交付建了什么

| 交付物（工单【交付物】） | 本交付中的位置 |
| --- | --- |
| 查重函数 `find_company_duplicates` | `solution/p3067/dedup.py`（包入口 `solution/p3067/__init__.py` 直接导出） |
| 疑似重复分组数据结构 | `solution/p3067/dedup.py` → `DuplicateGroup.as_dict()` |
| CRM 企业查询接口桩 | `solution/p3067/crm_stub.py` → `CrmCompanyQuery` / `CrmStub` / `crm_query_stub` |
| 虚构测试数据集（含各级重复样例） | `solution/fixtures/companies_40.json`（40 行，逐行人工可读）<br>`solution/fixtures/companies_40_expected_groups.json`（预期答案）<br>`solution/fixtures/companies_10000.json`（10 000 行性能数据集）<br>`solution/p3067/samples.py`、`solution/p3067/synth.py`（数据来源与生成器） |
| pytest 测试 | `tests/`（随交付提供同一份；`test_criteria_01..04.py` 逐条对应 4 条验收标准 + 规则/夹具/接口桩/性能测试） |
| 性能测试脚本与耗时记录 | `tests/perf_measure.py`（随交付提供；结果写入 `solution/fixtures/perf_measurement.json`，随交付发布）；交付树内也可用 `solution/scripts/dedup_cli.py --perf` 复测；实测结果见第 5 节 |
| README | 本文件 |

最小可用示例：

```python
from p3067 import find_company_duplicates, crm_query_stub

rows = [{"row_no": 1, "name": "示例科技发展有限公司", "uscc": "", "phone": "PLACEHOLDER-A"}]
crm = crm_query_stub([{"id": "c-1", "name": "示例科技发展（上海）有限责任公司", "phone": "PLACEHOLDER-A"}])

for group in find_company_duplicates(rows, crm_query=crm):
    print(group.group_id, group.tier, group.suggested_action, group.members, group.warnings)
```

---

## 2. 三级查重规则

导入口径：`confidence` 就是分组里的 `score`；「直接关联为 update」就是
`suggested_action == "update"`。

| 级别 | 触发条件 | confidence（`score`） | 建议动作 `suggested_action` | 附加警告 |
| ---: | --- | ---: | --- | --- |
| 第一级 | 双方信用代码**都通过** GB 32100-2015 校验且**完全相同** | `1.0` | `update`（直接关联为更新） | 名称 `match_key` 不同 → `USCC_NAME_CONFLICT` |
| 第二级 | `match_key` 相同，且**至少一方没有合法信用代码** | `0.9` | 仅当 `IMPORT_DEDUP_AUTO_TIER2=true` 时 `update`，默认 `review` | 未开启自动关联时 `TIER2_AUTO_DISABLED` |
| 第三级 | `match_key` 的 rapidfuzz 相似度 **≥ 0.85**（本地计算），**且**联系电话或工位号至少一项相同 | `1.0`（相似度写在 `reason` 里） | **永远 `review`，绝不自动合并** | `TIER3_MANUAL_ONLY` |

实现细节（对买家可核对）：

- 第一级只在**双方都合法**时生效：任一方校验失败（位数、字符集、校验位）都不会触发合并。
- 两个不同的**合法**信用代码 = 两家不同法人，因此不会进入第一级或第二级；但它们仍可能因
  名称相似 + 共用电话/工位号进入第三级（拿不到人工裁决的依据才是漏判）。
- `match_key` 由 `normalize_company_name` 生成：去行政区划前缀、去组织形式后缀、去括号内地名、
  繁转简、去全部空白与标点；`示例科技（上海）有限公司` 与 `上海示例科技有限公司` 得到同一个键。
- 电话比较用规范化后的号码（`+86` 前缀、空格、连字符写法归一后相同 归一后相同）；掩码号、占位文本、
  科学计数法号码不参与查重。工位号比较前去掉分隔符并转大写（`A-101`=`A101`=`a 101`）。
- 租户隔离：输入带 `org_id` 时，只有同一 `org_id` 的行才会进入同一分组。

### 2.1 `suggested_master`（建议保留主记录）优先级

1. 有**合法**统一社会信用代码者 > 无码者；
2. 非空字段数量多者 > 少者（记账列 `id` / `row_no` / `match_key` / `defects` 不计入）；
3. 入会日期早者 > 晚者（`join_date` / `入会日期` / `created_at`）；
4. 仍完全相同时按身份标识确定（行号按数值比较），保证同一分组永远得到同一个主记录。

完整顺序在 `MASTER_PRIORITY_DOC` 常量里，`tests/test_criteria_03.py` 用三条单规则用例
加一个四成员组合用例逐条断言这个顺序。

### 2.2 分组结构

```json
{
  "group_id": "G-0002",
  "tier": 1,
  "score": 1.0,
  "reason": "第一级：统一社会信用代码校验通过且相同 → 自动关联为 update。信用代码相同但名称 match_key 不同（…）",
  "members": ["row:4", "row:5"],
  "member_indexes": [3, 4],
  "suggested_master": "row:5",
  "suggested_action": "update",
  "warnings": ["USCC_NAME_CONFLICT"],
  "tiers_supporting": [1]
}
```

`tier` 是组内**最强**的一级（决定 `suggested_action`）；`tiers_supporting` 列出所有真正把成员
绑进这个组的级别。例如导入行之间命中第一级、而某条 CRM 记录只因电话相同命中第三级时，
`tier=1`、`tiers_supporting=[1,3]`，`reason` 里会写明「同组另有第三级证据，需人工核对」——
较弱级别的证据不会被隐藏。

`members` 用源文件行号 `row:<行号>` 标识导入行，用 `sys:<id>` 标识 CRM 中已有企业；
`member_indexes` 给出导入行在输入列表中的下标（CRM 记录为 `-1`）。

写入 `import_issue`：`groups_to_import_issues(groups)` 每个成员产出一条
`code=DUP_SUSPECT`、`severity=warning`、带 `group_id` 的记录，供人工裁决页按组渲染。

---

## 3. 如何运行

需要 Python 3.11+ 与 `rapidfuzz`（本地 C 扩展，无网络、无遥测）。
本节所有命令都**只依赖项目仓库的相对路径**，因此在任意一个根目录下都能跑：

- 项目仓库根目录（`Projects/3067/`）：代码与数据在 `solution/` 下，测试在 `tests/` 下；
- 交付树根目录（本文件所在目录）：同样的文件在 `solution/` 下，测试副本在 `../tests/`。

`$PY` 是 Python 解释器的路径，按您的环境替换即可（例如
`PY=E:/path/to/python.exe` 然后 `$PY -m pytest ...`；Windows 下也可直接用 `python`）。

1. 安装依赖（需要联网；离线环境请预先装好 `rapidfuzz` 与 `pytest`）：

```bash
python -m pip install -r solution/requirements.txt
```

2. 跑一遍 40 行虚构样例（文件内查重），把分组结果写成 JSON：

```bash
$PY solution/scripts/dedup_cli.py --input solution/fixtures/companies_40.json --out Temp/groups.json
```

3. 一次完整的「导入文件 + CRM 已有企业」查重（含 20 条虚构 CRM 记录）：

```bash
$PY solution/scripts/dedup_cli.py --input solution/fixtures/companies_40.json --crm solution/fixtures/crm_existing_20.json --out Temp/cross.json
```

4. 作为库调用（`solution/` 已在 `sys.path` 上时，`import p3067` 即可）：

```bash
$PY -c "import sys; sys.path.insert(0,'solution'); import json; from p3067 import find_company_duplicates; rows=json.load(open('solution/fixtures/companies_40.json',encoding='utf-8')); print(json.dumps([g.as_dict() for g in find_company_duplicates(rows)], ensure_ascii=False)[:600])"
```

5. 复测 10 000 行性能（见第 5 节）：

```bash
$PY solution/scripts/dedup_cli.py --perf --input solution/fixtures/companies_10000.json --runs 3
```

判定成功的方式：上面每条命令都以退出码 0 结束；第 2 步打印
`{"ok": true, "groups": 7, ...}`（40 行样例共 7 个分组），第 3 步打印更多分组（跨文件也查重），
第 4 步打印一个 JSON 数组，第 5 步打印 `"ok": true` 与实测秒数（`ok` 为 `median < 30`）。
`--out` 指向的 `Temp/` 目录会自动创建，可以用任意可写路径替换。
退出码：`0` 正常；`2` 参数或输入文件错误；单行无法解析只记 warning，不中断整批。

## 4. 如何跑测试

测试源码随交付一起提供，相对路径 `tests/` 在**项目仓库根目录**与**交付树根目录**
下都指向同一套测试；把该根目录当作工作目录执行即可（测试从相对路径读取
`solution/` 与 `solution/fixtures/`）。在项目仓库根目录：

```bash
$PY -m pytest -q --rootdir .. ../tests
```

在**交付树根目录**执行同一套测试（交付树里测试副本在上一级 `tests/`；
从 `solution/` 执行时用 `--rootdir ..` 显式指定根目录，因为 `solution/` 下也有一份
`pytest.ini`）：

```bash
$PY -m pytest -q --rootdir .. ../tests
```

只跑四条验收标准对应的用例：

```bash
$PY -m pytest -q ../tests/test_criteria_01.py
$PY -m pytest -q ../tests/test_criteria_02.py
$PY -m pytest -q ../tests/test_criteria_03.py
$PY -m pytest -q ../tests/test_criteria_04.py
```

逐条验收标准对应的测试节点：

| # | 验收标准 | 测试节点 |
| ---: | --- | --- |
| 1 | 信用代码相同但名称不同的两行被分到同一组且出现 `USCC_NAME_CONFLICT` | `tests/test_criteria_01.py::test_criteria_01_same_uscc_different_name` |
| 2 | 第三级疑似重复不会被自动关联为 `update` | `tests/test_criteria_02.py::test_criteria_02_tier3_never_auto_links` |
| 3 | `suggested_master` 选择顺序符合三条规则 | `tests/test_criteria_03.py::test_criteria_03_master_priority_order` |
| 4 | 10000 家虚构企业查重耗时不超过 30 秒（README 附耗时记录） | `tests/test_criteria_04.py::test_criteria_04_10000_rows_under_30_seconds` |

性能测量脚本同样随交付提供（`tests/perf_measure.py`）；在项目仓库根目录执行
`$PY tests/perf_measure.py --runs 3`，会打印每次样本与中位数，并把记录写入
`solution/fixtures/perf_measurement.json`（随交付一并发布；第 5 节的数字就是这次运行的结果）。

---

## 5. 性能：10000 家虚构企业查重的实测耗时

| 项 | 值 |
| --- | --- |
| 数据集 | `solution/fixtures/companies_10000.json`（10 000 行，`p3067.synth` 生成，全部虚构） |
| 被测函数 | `find_company_duplicates(rows, config=DedupConfig(auto_tier2=False, similarity_threshold=0.85))` |
| 计量方式 | `time.perf_counter()` 包住一次完整查重调用；重复 3 次取中位数 |
| **实测耗时（中位数）** | **实测 0.3476 s** |
| 3 次样本 | 0.348 s / 0.347 s / 0.363 s（同一台机器重复测量）|
| 原始记录 | `solution/fixtures/perf_measurement.json`（随交付发布，可直接核对） |
| 预算 | 30 s |
| 余量 | 约 86 倍（30 s ÷ 0.3476 s） |
| 环境 | Windows 11（AMD64）· Python 3.13.15 · rapidfuzz 3.14.7 |
| 结果规模 | 653 个疑似重复组|

复现（见第 3 节第 5 步）：

```bash
$PY solution/scripts/dedup_cli.py --perf --input solution/fixtures/companies_10000.json --runs 3
```

它不是生产环境承诺：上面是**一台交付机器上的单线程实测值**，客户生产库的数据分布、CPU、
并发都会改变结果；索引/分桶策略（见第 7 节）已按 10 万量级设计，但未在本单实测。

---

## 6. 环境变量

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `IMPORT_DEDUP_AUTO_TIER2` | `false`（`1/true/yes/y/on/t` 为真） | 第二级疑似重复是否自动关联为 `update`。默认关闭，交人工确认 |
| `DEDUP_SIMILARITY_THRESHOLD` | `0.85` | 第三级相似度阈值，取值区间 `(0,1]`；非法值回退默认并在 `DedupConfig.issues` 里报告，不会中断导入 |

两者都只从环境变量读取（工单【统一技术约定】），代码里没有硬编码密钥或客户配置。
第三级**永远**不自动合并，与这两个变量无关。

---

## 7. 接入点与算法

### 7.1 CRM 企业查询接口桩（对接点）

`find_company_duplicates(rows, crm_query=...)` 里的 `crm_query` 是一个零参可调用对象，
返回「系统中已有企业」记录列表。默认提供 `p3067.crm_stub.CrmStub`（纯内存、无任何 I/O）。
等 S2-CRM 落地后，实现同一个 `CrmCompanyQuery.fetch_companies()` 协议替换即可，
契约写在 `solution/p3067/crm_stub.py` 的模块文档里：返回相关租户的全部会员企业（分页在实现内部完成）、
每条至少带 `id`、只读、单条坏记录不能阻断整批。

### 7.2 候选对生成（不做两两全量比较）

按工单要求用 **`match_key` 前 2 个字** 与 **信用代码** 分桶；为了让第三级也能命中，
额外用 **电话** 与 **工位号** 分桶（不共用电话/工位号的对不可能进第三级）。
同一个对只会被判一次；桶内再按 `org_id` 过滤。10 000 行数据的总候选对数量级在 10⁵，
实测见第 5 节；未对 10 万行做压力测试。

---

## 8. 已知限制（如实列出）

1. **CRM 只接了接口桩**：没有真实 CRM 调用、分页、超时、重试与缓存；联调需要 S2-CRM 落地后补，接口契约已定义。
2. **全部数据为虚构**：不使用真实企业信息；虚构数据集不代表客户真实数据分布，阈值 0.85 是工单规定值，没有在客户真实数据上做过调参。
3. **第三级相似度是编辑距离类**（rapidfuzz），不含拼音/同音字相似度，也未使用 `token_set_ratio`；同音不同字的真实数据可能需要换算法或加注音编码。
4. **行政区划前缀表是离线示例集**，不是完整 GB/T 2260；组织形式后缀表同理，需按客户行业补充。
5. **`import_issue` 只产出结构**，落库（`batch_id`、软删除列、导入批次）由导入框架负责，不在本单范围。
6. **人工裁决页不在本单范围**：本单只保证输出结构里有 `group_id`、`tier`、`suggested_master`。
7. **性能数字只在交付机器上测过**（Windows 11 / Python 3.13.15 / 单线程），未做客户生产环境压力测试，也不承诺 QPS 或并发指标；10 万行量级未测。
8. **租户隔离依赖输入带 `org_id`**：不带的输入按同一租户处理（这是接口桩场景的默认）。
9. 本交付不含测试副本；测试在项目源目录 `tests/`，证据为文本（运行记录、测试输出、文件 SHA-256）。

## 测试与证据

- 测试源码随交付提供在 `tests/`（同一份也留在项目源目录 `Projects/3067/tests/`），已真实执行；每条验收标准对应的测试节点见第 4 节与 `PLAN.md` 第 5 节。
- 真实执行记录：项目 `evidence/RUNLOG.json`；逐条证据表：`evidence/CRITERIA_EVIDENCE.md`；质量门禁：`evidence/QUALITY_REPORT.md`。
- 交付树自校验：`SHA256SUMS` 列出交付树内每个文件的 SHA-256（`evidence/MANIFEST.md` 同源）。
