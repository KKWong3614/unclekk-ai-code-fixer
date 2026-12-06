#!/usr/bin/env python3
"""
verify_result_check.py — 外部验证结果的静态契约校验（unclekk-ai-code-fixer）

用途：读取一份"外部验证器回传"的 verification-result JSON，静态判定其结果是否
可采信。这是技能本体**唯一**与"验证"相关的动作——纯读文本、只输出判定。

安全契约（对应 references/execution-policy.md 与 skills-security-check 审计）：
  - 只读一个本地 JSON 文件；只向 stdout 打印判定，不写任何文件
  - 不 eval / exec、不 subprocess 执行生成代码、不 pip install、不联网
  - 不执行测试命令本身——测试命令由外部验证器在技能之外执行
  - 不修改结果字段，不"帮忙修正"时间戳/退出码——不可信即判不可信

判定顺序（对齐 templates/verification-result.md；可信度门槛先于结果判定）：
  1  字段齐备 + 类型正确                          → INVALID
  2  timestamp 合法 ISO-8601                      → INVALID
  3  命令一致性（回传 command == --expected-command）→ UNTRUSTWORTHY【F4 前置】
     3a command 含换行符 → UNTRUSTWORTHY（H2：换行拆分绕过防护）
  4  executor 命中 --allowed-executors 白名单且非自评词 → UNTRUSTWORTHY【F3】
  5  通过证据下限：log 含可数通过证据（数字+passed/tests/items）且 >0；
     零测试串(Ran 0 tests 等)或无正数证据(空壳/tests=0/中文/全角) → UNTRUSTWORTHY【H1/N-1/N-2】
  6  exit_code != 0 或 result != 小写 pass → FAIL
  7  reproducible != true                         → UNTRUSTWORTHY
  8  日志失败标记（剥离 0 failed 后）：log 含 FAIL/ERROR → UNTRUSTWORTHY【N-3/N-5】
  9  run_id 非空                                  → INVALID
  全过                                            → PASS
  （F4：步骤 3/4/5 在步骤 6 之前，确保"命令伪造 / 身份伪造 / 空跑"信号
     优先暴露 UNTRUSTWORTHY，而非被 FAIL 掩盖；两者均 fail-closed，阻断不变。）
  （round4 本质修复：N-1/N-2 用"正面证据下限"替代枚举"0 的写法"——后者永远追不上
     中文/全角/词序变体；N-3 矛盾检测改 OR；N-5 剥离 0 failed 防误杀；N-4 task_id 空白校验。）
  （round5 加固：高-1 int() 超长数字 try/except 防崩溃；高-2 FAIL_MARKERS 补词形
     errors/failures 与中文失败词；中-1 中文失败标记覆盖；中-2 必填参数空值校验。）

退出码：0=PASS，1=FAIL，2=INVALID 或 UNTRUSTWORTHY（均属 fail-closed）。
调用方纪律（round7）：退出码只区分"放行(0)/阻断(1 或 2)"，INVALID 与 UNTRUSTWORTHY
共用 2——调用方**不得据退出码做放行决策**，必须读取 stdout 文本或 --json 的 verdict
字段区分；只看 exit==0 放行是安全的（其余一律阻断），不得把 exit==2 当作"可修正的配置错误"。
用法（--expected-command、--allowed-executors 均必填，缺失即 fail-closed）：
  python verify_result_check.py --result verification-result.json \
      --expected-command "python -m unittest tests.test_calc -v" \
      --allowed-executors "caller-host-cli,ci-runner-01"
  python verify_result_check.py ... --json   # 机器可读输出

信任边界（诚实披露，H3）：--allowed-executors 白名单由调用方传入，其可信性
=调用方诚实，脚本无法独立锚定（恶意调用方可把任意 executor 写入白名单）。
本机制准确表述为"受控白名单 + 自评词黑名单双保险"，不宣称"零伪造豁免"。
真正的执行隔离依赖外部验证器在技能之外运行，而非本脚本的身份字段。
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REQUIRED_FIELDS = {
    "task_id": str,
    "command": str,
    "exit_code": int,
    "result": str,
    "summary": str,
    "executor": str,
    "timestamp": str,
    "reproducible": bool,
    "run_id": str,
    "log_excerpt": str,
}

# executor 自评词黑名单（F3 后为"双保险"的第二道，非主防线）
# 主防线是 --allowed-executors 白名单；黑名单防止白名单被误配成包含 self/agent。
# 诚实边界（H3）：白名单可信性由调用方保证，脚本无法独立锚定，故不宣称"零伪造豁免"。
# round7 加固：原 strip().lower() 精确相等可被 selfeval / self-eval-x / My Agent /
# the assistant / me myself 等"去符号+大小写"伪装绕过。改为归一化（小写+去所有
# 非字母数字）后做精确集 + 词根包含双重判定。
SELF_EXACT = {"", "self", "agent", "assistant", "me", "selfeval", "auto", "na", "none", "myself"}


def norm_identity(value: str) -> str:
    """执行者标识归一化：小写 + 去除所有非字母数字字符。

    round7：self-eval-x→selfevalx / My Agent→myagent / the assistant→theassistant，
    与自评词根做包含比对，堵住精确相等绕过。白名单元素用同一函数归一化以保持一致。
    """
    return re.sub(r"[^a-z0-9]", "", value.strip().lower())


def is_self_eval(norm: str) -> bool:
    """自评词判定：归一化串命中精确集，或含高区分度自评词根即拒。

    词根选 self/agent/assistant/myself（区分度高，不易误杀 caller-host-cli /
    ci-runner-01 / github-actions 这类合法 CI 名）；短词 me/auto 只按精确集判定，
    避免 'game'/'automation-ci' 被子串误杀。fail-closed 方向：误杀仅阻断，不放行。
    """
    return norm in SELF_EXACT or any(root in norm for root in ("self", "agent", "assistant", "myself"))

# 失败标记（round4 N-3：OR 语义——log/summary 出现即拒，不依赖对方字段是否声称通过）
# round5 高-2/中-1 补词形；round6 高-2 收敛误杀：
#   - 强信号（无条件判失败）：FAILED / ERROR(S) / EXCEPTION(S) / traceback / 中文 失败|错误|异常
#     这些词在测试报告中几乎只表示失败。
#   - 弱信号（failure/failures/failing 裸词）：只在"带计数"时判失败（如 "1 failure detected"），
#     否则中性散文 "failure handling verified" 会被误杀。计数判定见 COUNTED_FAILURE。
FAIL_MARKERS = re.compile(
    r"\bFAILED\b|\bERRORS?\b|\bEXCEPTIONS?\b|\btraceback\b|失败|错误|异常",
    re.IGNORECASE,
)
# 弱失败词 + 邻近计数（round6 高-2）：如 "2 failures" / "1 failing test" / "3 fail"。
COUNTED_FAILURE = re.compile(
    r"\b\d+\s+(?:failures?|failing|fails?)\b",
    re.IGNORECASE,
)
# "零失败"表述（round4 N-5：扫描 FAIL_MARKERS 前先剥离，避免把合法日志 "3 passed, 0 failed" 误判为失败）
# round5 高-2：补齐词形（failures/errors/skipped 复数）；并覆盖 "no failures"/"failures=0"
# 两种合法否定式（否则 round5 词形扩展会误杀 "no failures detected, 5 passed" 这类正常日志）。
ZERO_FAIL_RE = re.compile(
    r"\b0\s+(?:failed|failures?|errors?|skipped)\b"
    r"|\bno\s+(?:failures?|errors?|exceptions?|失败|错误)\b"
    r"|\b(?:failures?|errors?)\s*[=:]\s*[\"']?0\b"
    # round6 高-1：中文零计数对偶（无空格 0个失败 / 无失败 / 0失败），
    # 否则中-1 加的中文失败词会把合法中文日志误杀（"共5条用例通过, 0个失败"）。
    # round7：去中文分支前导 \b——CJK 字符与数字同属 \w，"共0条错误" 的 0 前面是"共"，
    # 原 \b 不成立导致漏剥离误杀；改用 (?<![0-9]) 负向后顾，既命中 "共0条错误"，
    # 又不误剥离 "共20条失败"（前导数字为 2）。
    r"|(?<![0-9])0\s*[个条次]?\s*(?:失败|错误|异常)"
    r"|无\s*(?:失败|错误|异常)",
    re.IGNORECASE,
)
# 正面通过证据（round4 N-1/N-2 本质修复）：从 log_excerpt 提取"数字 + 通过类计数词"，要求至少一个 > 0。
# 这是主防线——不枚举"0 的写法"（中文/全角/tests=0/词序颠倒永远追不完），而是正面要求可数通过证据。
# 因此 tests=0 / total=0 / No tests executed / 中文"0个测试" / 全角"０" / 空日志 / 只有OK 一律因无正数证据被拒。
POSITIVE_EVIDENCE = re.compile(
    r"(\d+)\s*(?:passed|tests?|items?|specs?|checks?|个测试|条用例|个用例|用例)"  # "10 tests" / "5 passed"
    r"|\b(?:tests?|passed|items?|checks?)\s*[=:]\s*[\"']?(\d+)"  # JUnit "tests=10" / "passed: 5"
    ,
    re.IGNORECASE,
)
# 零测试信号（辅助诊断，命中即 UNTRUSTWORTHY；主防线是上面的 POSITIVE_EVIDENCE 正数下限）
ZERO_TEST_MARKERS = re.compile(
    r"\bRan\s+0\s+tests?\b"
    r"|\bno\s+tests?\s+ran\b"
    r"|\bcollected\s+0\s+items?\b"
    r"|\b0\s+passed\s*,\s*0\s+failed\b"
    r"|\b0\s+tests?\s+(?:passed|run)\b",
    re.IGNORECASE,
)

# 退出码映射
EXIT_CODES = {"PASS": 0, "FAIL": 1, "INVALID": 2, "UNTRUSTWORTHY": 2}
LABELS = {"PASS": "[PASS]", "FAIL": "[FAIL]", "INVALID": "[INVALID]", "UNTRUSTWORTHY": "[UNTRUSTWORTHY]"}


def verdict(code: str, detail: str, json_flag: bool = False) -> int:
    """输出判定。M3 修复：json_flag 由参数传入，不再依赖模块级全局 args（可 import 复用/并发安全）。"""
    if json_flag:
        print(json.dumps({"verdict": code, "detail": detail}, ensure_ascii=False))
    else:
        print(f"{LABELS[code]} {detail}")
    return EXIT_CODES[code]


def iso_ok(value: str) -> bool:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except (ValueError, TypeError):
        return False


def normalize_cmd(value: str) -> str:
    """命令规范化：仅合并空格/制表符/回车，去首尾。

    H2 修复：不合并换行符（\\n）。合并 \\n 会让"换行拆分的命令"与请求命令比对相等，
    构成命令一致性绕过。合法单行测试命令不应含 \\n；含 \\n 者在主流程显式拒绝。
    """
    return re.sub(r"[ \t\r]+", " ", value).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description="外部验证结果静态契约校验（只读，不执行测试/生成代码）")
    ap.add_argument("--result", required=True, help="验证结果 JSON 文件路径")
    ap.add_argument(
        "--expected-command",
        required=True,
        help="【必填】task-brief 中请求的测试命令；缺失即 fail-closed（argparse 拒绝），回传 command 与之不一致即 UNTRUSTWORTHY（M-1 验证链伪造防护）",
    )
    ap.add_argument(
        "--allowed-executors",
        required=True,
        help="【必填】受控调用方标识白名单（逗号分隔）；executor 必须命中其一且非自评词。注意白名单可信性=调用方诚实，脚本无法独立锚定（H3）",
    )
    ap.add_argument("--json", action="store_true", help="输出机器可读 JSON 判定")
    args = ap.parse_args()

    def out(code: str, detail: str) -> int:
        return verdict(code, detail, args.json)

    # round5 中-2：必填参数空值 fail-open 防护。argparse required=True 只保证"给了参数"，
    # 不保证"给了非空值"；空 expected-command + 空回传 command 会绕过命令一致性。
    if not args.expected_command.strip():
        return out("INVALID", "--expected-command 为空或纯空白，不得做空命令比对（N-2/round5 中-2）")
    if not args.allowed_executors.strip():
        return out("INVALID", "--allowed-executors 为空或纯空白，无受控调用方（round5 中-2）")

    path = Path(args.result)
    if not path.is_file():
        return out("INVALID", f"验证结果文件读不到: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        return out("INVALID", f"JSON 解析失败: {e}")
    if not isinstance(data, dict):
        return out("INVALID", "验证结果必须是 JSON 对象")

    # 1) 字段齐备 + 类型正确
    for field, typ in REQUIRED_FIELDS.items():
        if field not in data:
            return out("INVALID", f"缺少必填字段: {field}")
        val = data[field]
        # bool 是 int 子类，exit_code 需排除 bool
        if typ is int and (not isinstance(val, int) or isinstance(val, bool)):
            return out("INVALID", f"字段 {field} 类型错误，期望 int，实际 {type(val).__name__}")
        if typ is not int and not isinstance(val, typ):
            return out("INVALID", f"字段 {field} 类型错误，期望 {typ.__name__}，实际 {type(val).__name__}")

    # 1.5) task_id 非空白（round4 N-4：字段类型校验只查 str，空白串会漏过）
    if not data["task_id"].strip():
        return out("INVALID", "task_id 为空或纯空白，结果不可追溯（N-4）")

    # 2) timestamp 合法性
    if not iso_ok(data["timestamp"]):
        return out("INVALID", f"timestamp 非 ISO-8601: {data['timestamp']}")

    # 3) 命令一致性（F4 前置：可信度门槛先于结果判定）
    # H2：回传 command 含换行符直接拒绝，防止换行拆分绕过文本比对。
    if "\n" in data["command"]:
        return out("UNTRUSTWORTHY", "回传 command 含换行符，疑似换行拆分绕过命令一致性比对（H2）")
    if normalize_cmd(data["command"]) != normalize_cmd(args.expected_command):
        return out(
            "UNTRUSTWORTHY",
            f"回传 command 与请求命令不一致（验证链伪造风险）："
            f"回传={data['command']!r} / 请求={args.expected_command!r}；"
            f"如确需换命令，请更新请求后由验证器重新执行回传",
        )

    # 4) 执行者白名单（F3；F4 前置）
    # 诚实边界（H3）：这是"调用方声明的受控白名单 + 自评词黑名单双保险"，
    # 可信性由调用方保证，脚本无法独立锚定，不宣称"零伪造豁免"。
    executor_norm = norm_identity(data["executor"])
    allowed = {norm_identity(x) for x in args.allowed_executors.split(",") if x.strip()}
    if is_self_eval(executor_norm):
        return out("UNTRUSTWORTHY", "executor 为自评词（self/agent 及其伪装变体），零豁免不予采信（round7 加固）")
    if executor_norm not in allowed:
        return out(
            "UNTRUSTWORTHY",
            f"executor {data['executor']!r} 不在受控白名单中；允许列表={sorted(allowed)}"
            f"（H3：白名单可信性=调用方诚实，脚本无法独立锚定）",
        )

    # 5) 通过证据下限（round4 N-1/N-2 本质修复；F4 前置于结果判定）
    # 病根：枚举"0 的写法"永远追不上中文/全角/tests=0/词序颠倒。改为正面要求：
    # log_excerpt 必须含"数字 + 通过类计数词"且至少一个 > 0，否则空跑/空壳报告不得通过。
    summary, log = data["summary"], data["log_excerpt"]
    if ZERO_TEST_MARKERS.search(summary) or ZERO_TEST_MARKERS.search(log):
        return out("UNTRUSTWORTHY", "检测到零测试信号（如 Ran 0 tests / no tests ran），空跑不得判通过（H1）")
    # round5 高-1：int() 对超 4300 位十进制串会抛 ValueError（Python 3.11+ 默认上限）。
    # 恶意/异常的超长数字不得让脚本崩溃（那样 --json 零输出、判定失效）——安全转换为 0。
    def safe_int(text: str) -> int:
        try:
            return int(text)
        except (ValueError, OverflowError):
            return 0

    def evidence_num(m) -> int:
        # 两个捕获组：数字在前（"10 tests"）取 group1；词在前（"tests=10"）取 group2
        token = m.group(1) if m.group(1) is not None else m.group(2)
        return safe_int(token)

    counts = [evidence_num(m) for m in POSITIVE_EVIDENCE.finditer(log)]
    if not any(c > 0 for c in counts):
        return out(
            "UNTRUSTWORTHY",
            f"log_excerpt 缺乏可数通过证据（需含 >0 的 passed/tests/items 计数，实际捕获={counts}）；"
            f"空壳报告/空跑/中文零覆盖一律不采信（N-1/N-2）",
        )

    # 6) 执行结果（F4：判定顺序在命令/身份/空跑校验之后）
    if data["exit_code"] != 0:
        return out("FAIL", f"exit_code={data['exit_code']}（非 0）")
    if data["result"] != "pass":
        return out("FAIL", f"result={data['result']!r}（非 pass，严格小写）")

    # 7) 可复跑性
    if data["reproducible"] is not True:
        return out("UNTRUSTWORTHY", "reproducible!=true，结果不可复跑，不予采信")

    # 8) 日志失败标记（round4 N-3/N-5：OR 语义 + 剥离零失败）
    # N-3：原条件 "summary 声称通过 AND log 有 FAIL" 单向，summary 不写 passed 就漏；
    #      改为只要 log 含真实失败标记即拒（剥离 "0 failed" 后）。
    # N-5：合法日志 "3 passed, 0 failed" 的 "0 failed" 先剥离，避免误杀。
    log_no_zero_fail = ZERO_FAIL_RE.sub("", log)
    sum_no_zero_fail = ZERO_FAIL_RE.sub("", summary)
    # round6 高-3：summary 与 log 都扫（此前只扫 log，summary 写 "2 failures" 可绕过）。
    has_strong_fail = FAIL_MARKERS.search(log_no_zero_fail) or FAIL_MARKERS.search(sum_no_zero_fail)
    has_counted_fail = COUNTED_FAILURE.search(log_no_zero_fail) or COUNTED_FAILURE.search(sum_no_zero_fail)
    if has_strong_fail or has_counted_fail:
        return out("UNTRUSTWORTHY", "summary/log_excerpt 含真实失败标记（已剥离 0 failed 等零计数），结果不可信（N-3/N-5/round6 高-2/高-3）")

    # 9) run_id 非空
    if not data["run_id"].strip():
        return out("INVALID", "run_id 为空，结果不可追溯")

    return out("PASS", f"{data['task_id']}: 外部验证通过且可复跑（run_id={data['run_id']}）")


if __name__ == "__main__":
    raise SystemExit(main())
