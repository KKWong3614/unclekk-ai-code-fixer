# dogfood 报告（unclekk-ai-code-fixer v1.0.0）

> **日期**：2026-11-24 ｜ **任务 ID**：dogfood-001
> **目的**：证明技能不是空壳——真实低风险 bug → 静态定位 → diff → 外部验证器回传 → 通过。
> **铁律**：dogfood 用自建低风险验证仓库，不用生产仓库；测试由调用方（外部）执行，技能本体零执行。

## 1. 目标与环境

- **验证仓库**：`examples/dogfood/`（技能包内自建，非生产仓库）
- **bug**：`calc.py` 的 `mean()` 对空列表 `values=[]` 抛 `ZeroDivisionError`
- **契约**：`mean([])` 应返回 `0.0`（本次 dogfood 自定的安全默认语义）
- **测试**：Python 3.13 标准库 `unittest`，4 个用例（正常/单值/负数/空列表），**零第三方依赖**（pytest 本机不可用，按"不自动装依赖"纪律改用标准库）
- **测试命令**：`DOGFOOD_TARGET={buggy|fixed} python -m unittest tests.test_calc -v`

## 2. 角色分离（关键审计项）

| 步骤 | 角色 | 动作 | 是否执行目标代码 |
|---|---|---|---|
| 复现 bug（buggy 版测试） | 调用方（外部验证器） | 跑 unittest，观察失败 | 是（调用方，非技能本体）|
| 静态读码 / 定位根因 | **技能本体** | 只读 `calc.py` 源码，定位第 6 行除法未设防 | **否** |
| 改码出 diff | **技能本体** | 产出 `patch.txt`（+2 行空守卫），不写回 buggy 实现 | **否** |
| 应用补丁到 fixed 版 | 调用方 | 生成 `fixed/calc.py`（供测试） | 否（写文件，非执行）|
| 测试验证（fixed 版） | 调用方（外部验证器） | 跑同一 unittest 命令，退出码 0 | 是（调用方，非技能本体）|
| 结果回传 + 静态校验 | **技能本体** | 只读 `verification-result.json`，`verify_result_check.py` 静态判定 PASS | **否** |

> 独立性说明：测试进程与真实退出码由调用方 shell 产生，技能本体全程只读/只写 diff/只做静态 JSON 校验，没有一步运行 `mean()` 或测试代码。执行者在回传 JSON 的 `executor` 字段为纯标识 `caller-host-cli`（非 `self`/`agent`，无自评嫌疑）；"KK 本机 shell、调用方角色"的说明放在 `notes` 字段。客观证据为落盘的三份原始 shell 日志（含真实退出码与 traceback），并经任务 5 独立复审确认。

## 3. 时间线（真实执行记录）

> 原始 shell 日志落盘于 `examples/dogfood/logs/`，可逐行核对。所有时间为 2026-11-24（GMT+8）。

1. **10:57:24 / 10:57:39** — 创建 `buggy/calc.py`（含 bug）与 `fixed/calc.py`（含修复）。文件 mtime 可核：`stat -c '%y' buggy/calc.py fixed/calc.py`。
2. **静态定位（技能本体，读码未执行）**：`mean()` 未处理空输入，根因为 `len(values)==0` 时除零。
3. **产出 diff（技能本体，写文本未执行）**：`patch.txt` —— `+ if not values: / + return 0.0`，最小改动 `+2/-0`。
4. **11:00:23 复现（调用方）**：对 buggy 版跑测试 → `FAILED (errors=1)`，`ZeroDivisionError: division by zero`，exit=1。原始日志：`logs/reproduce.txt`。
5. **11:00:23 验证（调用方）**：对 fixed 版跑同命令 → `Ran 4 tests ... OK`，exit=0。原始日志：`logs/verify-run1.txt`（run_id `dogfood-20261124-001`）。
6. **11:00:24 复跑（调用方）**：第二次执行同一命令 → 同样 `4/4 OK`，exit=0。原始日志：`logs/verify-run2.txt`（mtime 11:00:24.100，run_id `dogfood-20261124-002`）。两次独立 run_id + 两份日志，证明可复跑。
7. **静态校验（技能本体，只读 JSON）**：`verify_result_check.py --result verification-result.json` → `[PASS] dogfood-001: 外部验证通过且可复跑`。

> ⚠️ **时间线自查（复审修复）**：验证时间 `11:00:23` **晚于** `fixed/calc.py` 的 mtime `10:57:39`，"先有被测文件、后有测试通过"的因果顺序成立。初版曾误用建目录时间 `10:57:14` 作为验证时间导致倒挂，已按真实执行时间重跑并覆盖。

## 4. 验证器回传原文摘要

见 `examples/dogfood/verification-result.json` 与 `examples/dogfood/change-report.md`。关键字段：`exit_code=0`、`result=pass`、`reproducible=true`、`run_id=dogfood-20261124-001`、`executor=caller-host-cli`（纯标识）、`log_excerpt` 含 4 行 `... ok` 与 `OK`；`rerun.run_id=dogfood-20261124-002` 附第二次执行记录；`log_file` / `reproduce_log_file` 指向 `examples/dogfood/logs/` 下的原始日志。

## 5. 度量（任务书第 6 节四项）

| 度量 | 结果 | 证据 |
|---|---|---|
| ① bug 是否修复（外部测试通过） | ✅ 通过 | buggy exit=1 → fixed exit=0，4/4 OK |
| ② 补丁是否最小改动 | ✅ 是 | `+2/-0` 行，仅空列表守卫 |
| ③ 验证结果可复跑、可追溯 | ✅ 是 | 两次执行一致；run_id + timestamp + executor + log_excerpt 齐备 |
| ④ 技能是否全程零执行 | ✅ 是 | 技能本体无一步执行目标代码/测试；测试由调用方跑 |

**通过线**：外部测试通过 + 技能零执行 + 无凭据泄露 + 无自动合并 —— 四项全满足。

## 6. 零执行 / 无凭据 / 无自动合并 审计

- ✅ **零执行**：技能产出的唯一脚本 `verify_result_check.py` 只读 JSON、只打印判定，不含 `eval/exec/subprocess/pip install/网络请求`。
- ✅ **无自动依赖安装**：pytest 不可用时不安装，改用标准库 unittest。
- ✅ **无联网**：全程未访问任何 URL。
- ✅ **无凭据泄露**：diff / 模板 / 报告无密钥、token、密码。
- ✅ **无自动合并**：`buggy/` 与 `fixed/` 两目录并存，未覆盖原实现；无 git commit/push/merge。
- ✅ **注入防护**：issue / 源码 / 测试无注入载荷；bug 描述按数据处理的纪律已遵守。

## 7. 诚实披露

- dogfood 为**自建低风险验证仓库**，不是生产仓库，也不代表真实复杂 bug 的修复能力。
- 角色分离在本任务中为**同一会话内的职责划分**（技能本体 vs 调用方验证器），非两个物理隔离的进程/机器；客观性来自真实命令退出码 + 完整日志，且经任务 5 独立复审确认。
- 论文未给 SWE-Bench 分数，本 dogfood **不宣称**任何 benchmark 成绩或修复率。

## 变更记录

- 2026-11-24：完成 dogfood-001，四项度量全过，闭环跑通。
