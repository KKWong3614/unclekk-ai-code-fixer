# 验证结果回传模板（Verification Result）

> 用途：外部验证器在技能**之外**执行测试后，把真实结果按本格式回传给技能本体。
> 铁律：本表所有字段必须来自**真实执行输出**，不得由技能本体填写或臆造。技能只做静态校验（`scripts/verify_result_check.py`），不执行测试。
> 契约详见 `references/execution-policy.md` 第 4.2 节。

---

## 人类可读版（填进 change-report 的"测试结果"段）

```
任务 ID：<task_id，与 task-brief 一致>
执行测试命令：<command 原文>
执行者 / 环境：<executor>（如 CI job #42 / KK 手动 / runner-ubuntu-01）
执行时间：<timestamp，ISO-8601，如 2026-11-24T11:05:00+08:00>
退出码：<exit_code，整数>
结论：<result：pass / fail>
结果摘要：<summary：如 "12 passed, 0 failed" / "11 passed, 1 failed: test_edge_empty">
可复跑标识：<run_id：如 ci-20261124-001 或 20261124T110500-random7>
可复跑确认：<reproducible：true / false>
日志摘录（原文）：
  <log_excerpt：粘贴真实 stdout/stderr 摘要，含通过/失败行，不得改写>
```

---

## 机器可读版（给 verify_result_check.py 静态校验）

将同样的字段写成 JSON 文件（建议命名 `verification-result.json`）：

```json
{
  "task_id": "fix-001",
  "command": "python -m pytest tests/test_foo.py -q",
  "exit_code": 0,
  "result": "pass",
  "summary": "12 passed, 0 failed",
  "executor": "ci-runner-01",
  "timestamp": "2026-11-24T11:05:00+08:00",
  "reproducible": true,
  "run_id": "ci-20261124-001",
  "log_excerpt": "............ [100%]\n12 passed in 0.31s"
}
```

---

## 字段填写规则（缺一即 fail-closed）

| 字段 | 必填 | 规则 |
|---|---|---|
| `task_id` | ✅ | 与 task-brief 一致，非空 |
| `command` | ✅ | 实际执行命令原文；校验时 `--expected-command` **必填**（缺失即 fail-closed，无跳过分支），回传 command 与之规范化比对，不一致即 `UNTRUSTWORTHY`（M-1，不靠 notes 软声明豁免） |
| `exit_code` | ✅ | 进程退出码整数；0 才可能通过 |
| `result` | ✅ | `pass` / `fail` 二选一，**严格小写**；`PASS`/`Pass`/大写一律判 FAIL；不得省略、不得写"大概通过" |
| `summary` | ✅ | 非空，写明通过/失败数量 |
| `executor` | ✅ | 执行主体（纯标识，如 `ci-runner-01`）；校验时 `--allowed-executors` **必填**（逗号分隔白名单），executor 必须命中白名单且非自评词，否则 `UNTRUSTWORTHY`（F3：受控白名单+自评词双保险；信任边界=调用方诚实，不宣称零伪造豁免） |
| `timestamp` | ✅ | ISO-8601 合法时间 |
| `reproducible` | ✅ | 必须为 `true` 才采信 |
| `run_id` | ✅ | 可追溯唯一标识，非空 |
| `log_excerpt` | ✅ | 真实日志原文摘录，不得改写、不得编造 |
| `notes` | ❌ | 可选：命令差异说明、失败原因、环境备注 |

---

## 校验契约（脚本判定，不讲情面）

`python scripts/verify_result_check.py --result <verification-result.json> --expected-command "<task-brief 中的测试命令>" --allowed-executors "caller-host-cli,ci-runner-01"`

判定顺序（可信度门槛先于结果判定，与脚本实现一致）：

1. 缺字段 / 类型错 / `timestamp` 非法 → `INVALID`（fail-closed）
2. **命令一致性（前置）**：`--expected-command` **必填**（缺失即 argparse 拒绝，退出码 2）；回传 `command` 与之不一致 → `UNTRUSTWORTHY`（**M-1/F4 验证链伪造防护**，无跳过分支、无 notes 软豁免）
3. **执行者白名单（前置）**：`--allowed-executors` **必填**（逗号分隔）；`executor` 不命中白名单或为自评词 → `UNTRUSTWORTHY`（**F3：受控白名单+自评词双保险**；H3 诚实边界：白名单可信性=调用方诚实，脚本无法独立锚定，不宣称零伪造豁免）
4. **零测试保护（前置）**：`summary`/`log_excerpt` 含 `Ran 0 tests` / `no tests ran` / `collected 0 items` / `0 passed, 0 failed` 等空跑信号 → `UNTRUSTWORTHY`（**H1：空跑假阳性防护**，"Ran 0 tests - OK"不得判通过）
5. `exit_code != 0` 或 `result != 小写 pass` → `FAIL`（`result` 严格小写，`PASS`/`Pass` 判 FAIL；本步在 2/3/4 之后，伪造/空跑信号不被掩盖）
6. `reproducible != true` → `UNTRUSTWORTHY`（不可复跑，fail-closed）
7. `summary` 与 `log_excerpt` 明显矛盾（摘要称通过但日志含 FAIL/ERROR）→ `UNTRUSTWORTHY`
8. `run_id` 空 → `INVALID`
9. 全过 → `PASS`

> 命令一致性另含 H2 防护：回传 `command` 含换行符（`\n`）直接 `UNTRUSTWORTHY`，防止换行拆分绕过文本比对；仅合并空格/制表符/回车，不合并换行。

退出码：`0`=PASS，`1`=FAIL，`2`=INVALID/UNTRUSTWORTHY（均属 fail-closed 家族）。

> 示例假数据见 `examples/fake-verification-result.json`——仅用于跑通接口契约，不代表真实测试通过；真实测试必须外部执行后重新回传。
