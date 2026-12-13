# 执行计划 — #3067 【S2-IMP-014】会员空间平台 · 清洗规则：会员企业三级查重与疑似重复分组

- 生成时间（UTC）：`2026-12-12T23:10:05Z`
- 状态：`planned`
- 平台元信息：类别 `data` · 难度 `hard` · 预算 $160.00（16000 分） · 托管 `funded`
- 原始详情缓存：`Research/raw/details/3067.json`

## 1. 本单摘要

实现会员企业查重 find_company_duplicates，同时覆盖文件内查重与导入数据对系统内已有企业的查重（已有企业通过会员 CRM 的企业查询接口获取，先用接口桩）。三级规则：第一级，统一社会信用代码校验通过且相同 → 判为同一企业（confidence 1.0），导入时直接关联为 update；若两边名称 match_key 不同，记 warning USCC_NAME_CONFLICT。第二级，match_key 相同且至少一方无信用代码 → 很可能重复（confidence 0.9），是否自动关联由配置项 IMPORT_DEDUP_AUTO_TIER2 决定（默认 false）。第三级，match_key 相似度不小于 0.85（rapidfuzz 本地计算）且联系电话或工位号至少一项相同 → 疑似重复，必须人工裁决，不得自动合并。输出疑似重复组：group_id、tie

## 2. 交付族与套件

- 交付族：**`cleaning_rules`** — 字段清洗规则库（纯函数 + 参数化/属性测试）
- 判定置信度：0.9
- 得分：cleaning_rules=17.25，mapper_reconcile=0.0，statemachine_api=1.0，generic_python=1.94
- 套件：`Reusable_Tools/task_kits/cleaning_rules`（可用：True）
- 判定信号：
  - [title] 清洗规则标题 ×1 (+1.5)
  - [scope] 问题代码/警告码 ×3 (+4.1)
  - [body] 金额转分 ×1 (+0.5)
  - [scope] 查重/去重 ×13 (+11.2)

## 3. 验收标准清单（买家逐条核对的就是这些）

- [ ] **#1**（test_assertable）信用代码相同但名称不同的两行被分到同一组且出现 USCC_NAME_CONFLICT（测试断言）
- [ ] **#2**（test_assertable）第三级疑似重复不会被自动关联为 update（测试断言）
- [ ] **#3**（test_assertable）suggested_master 选择顺序符合三条规则（测试断言）
- [ ] **#4**（test_assertable）10000 家虚构企业查重耗时不超过 30 秒（README 附耗时记录）

## 4. 交付文件清单（`Projects/3067/` 内）

- `deliverable/README.md`
- `deliverable/SHA256SUMS`
- `solution/<module>/rules.py           # 清洗纯函数（clean_* / normalize_*）`
- `solution/<module>/synonyms.yaml      # 同义词 / 正则规则表`
- `solution/<module>/codes.py           # 问题代码与 warning 常量`
- `tests/test_<module>.py               # 参数化 / 属性测试`
- `evidence/RUNLOG.json                 # assemble 阶段真实执行记录（自动生成）`
- `evidence/QUALITY_REPORT.json         # 质量门禁报告（自动生成）`
- `evidence/CRITERIA_EVIDENCE.md        # 验收标准 → 证据表（自动生成）`
- `evidence/DELIVERY.json               # 平台提交载荷（自动生成，不自动提交）`
- `evidence/SUBMIT_COMMAND.txt          # 人工提交命令（自动生成，不自动执行）`

## 5. 测试计划（验收标准 → 测试名）

> 下表是**计划**，不是结果。`status=planned` 表示尚未有真实执行证据；
> `assemble` 阶段只有 RUNLOG 里真实出现并通过的测试节点才能把状态改成 `covered`，
> 否则必须标记 `MISSING` 并阻塞交付。

| # | 类型 | 验收标准 | 计划测试节点 | 状态 |
| ---: | --- | --- | --- | --- |
| 1 | test_assertable | 信用代码相同但名称不同的两行被分到同一组且出现 USCC_NAME_CONFLICT（测试断言） | `tests/test_criteria_01.py::test_c01_uscc_name_conflict` | planned |
| 2 | test_assertable | 第三级疑似重复不会被自动关联为 update（测试断言） | `tests/test_criteria_02.py::test_c02_deduplication` | planned |
| 3 | test_assertable | suggested_master 选择顺序符合三条规则（测试断言） | `tests/test_criteria_03.py::test_c03` | planned |
| 4 | test_assertable | 10000 家虚构企业查重耗时不超过 30 秒（README 附耗时记录） | `tests/test_criteria_04.py::test_c04_performance_documentation_review` | planned |

## 6. 时间线（72 小时窗口，内部硬截止 48 小时）

- 平台硬截止（hand-in）：`2026-12-15T23:10:05Z`（剩余 72.0 小时，档位 `ok`）
- 内部硬截止：`2026-12-14T23:10:05Z`（留 24.0 小时做人工复核与提交）
- 截止依据：`assumed award at now + 72h`；窗口估算：True

| 阶段 | 计划时点（UTC） | 距离中标 | 要做什么 |
| ---: | --- | ---: | --- |
| 0 · 计划与脚手架（intake + scaffold） | `2026-12-12T23:10:05Z` | 0h | 生成 PLAN.md、复制套件、建立可运行的空测试骨架 |
| 1 · 核心实现 + 第一条验收标准 | `2026-12-13T07:10:05Z` | 8h | 实现主导功能，先让验收标准 #1 有真实测试通过 |
| 2 · 覆盖全部验收标准 | `2026-12-13T19:10:05Z` | 20h | 逐条补测试；每条的规定阈值（条数 / 性能 / 边界）都要实测 |
| 3 · 冻结功能（feature freeze） | `2026-12-14T07:10:05Z` | 32h | 不再加功能，只修 bug；README 与对照表同步 |
| 4 · 证据固化（assemble） | `2026-12-14T15:10:05Z` | 40h | 跑 assemble：RUNLOG + 质量门禁 + DELIVERY.json，缺证据的条目必须补齐 |
| 5 · **内部硬截止**（internal deadline） | `2026-12-14T23:10:05Z` | 48h | 此时间点之后只允许人工复核与提交，不允许再改代码 |
| 6 · 人工复核 + 提交 | `2026-12-15T07:10:05Z` | 56h | 人工阅读 DELIVERY.json 与 QUALITY_REPORT.md，执行 SUBMIT_COMMAND.txt 中的命令 |
| 7 · 平台硬截止（hand-in window） | `2026-12-15T23:10:05Z` | 72h | 超时 = 本单失败 + 整账号暂停 30 天；必须在此之前提交 |

> **错过窗口的代价**：本单判失败，且该账号被平台暂停 **30 天**。因此 intake 在剩余时间低于
> `18` 小时时**拒绝开工**；内部硬截止之后只允许复核与提交，不再改代码。

## 7. 我们**不会**声称的内容（诚实边界）

- **不声称对接真实客户系统**：所有外部依赖（CRM / 员工目录 / 合同台账 / 数据库）均用接口桩或 mock；README 会写明对接点与替换方式。
- **不使用真实数据**：全部样例为虚构数据；交付物中不出现客户名称，不含任何真实个人信息或企业信息。
- **不声称图像类证据**：本流水线不读取、不生成、不保存任何图片；所有证据均为文本 / JSON / 日志。
- **不声称未跑过的测试通过**：`evidence/RUNLOG.json` 只记录真实执行过的命令与其真实输出；没有证据的验收标准一律标记 `MISSING` 并阻塞交付，绝不编造测试结果。
- **不声称生产级性能**：除非本单明确要求并有实测记录，否则不给出 QPS、并发、端到端时延等生产环境数字。
- **不声称完整实现跨工单依赖**：依赖的其他工单只提供接口桩，联调与真实集成不在本单范围。
- **不自动提交**：`assemble` 只生成 `DELIVERY.json` 与提交命令文本，提交动作必须由人工执行并确认。

## 8. 保密与数据约束（原文）

```text
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
```

---

下一步：`python -m execution_engine.cli scaffold 3067` → 在 `solution/` 写代码、在 `tests/` 写测试 → `assemble`。
