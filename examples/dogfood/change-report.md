# 变更说明（dogfood-001 实例）

```
任务 ID：dogfood-001

## 一句话结论
修复 mean() 空列表除零 bug：加 2 行空守卫；外部测试 4/4 通过（exit=0），待人工审阅合并。

## 改了什么
- 文件：examples/dogfood/buggy/calc.py -> fixed/calc.py（diff 见 patch.txt）
- 补丁：+2 / -0 行
  +    if not values:
  +        return 0.0
- 改动量：最小改动，仅加空列表守卫，未重构、未格式化、未改其他文件

## 为什么
根因：mean() 直接用 sum(values)/len(values)，values=[] 时 len=0 触发除零。
静态定位：源码第 6 行除法表达式未对空输入设防；测试契约要求 mean([])==0.0。

## 测试结果（外部验证器回传，原文摘要）
- 执行命令：DOGFOOD_TARGET=fixed python -m unittest tests.test_calc -v
- 执行者 / 环境：调用方宿主 shell（KK 本机），非修复 agent 自评
- 退出码：0 ；结论：pass
- 结果摘要：Ran 4 tests - OK (4 passed, 0 failed)
- 执行时间：2026-11-24T11:00:23+08:00（晚于 fixed/calc.py mtime 10:57:39，时间线成立）
- run_id：dogfood-20261124-001 ；复跑 run_id：dogfood-20261124-002 ；可复跑：true
- 可核对日志：examples/dogfood/logs/reproduce.txt（buggy：1 error / exit=1）、
             examples/dogfood/logs/verify-run1.txt（fixed：4/4 OK / exit=0）、
             examples/dogfood/logs/verify-run2.txt（fixed 复跑：4/4 OK / exit=0）
- 日志摘录：
    test_empty_returns_zero ... ok
    test_negative ... ok
    test_normal ... ok
    test_single ... ok
    Ran 4 tests in 0.001s / OK
- 静态校验判定：PASS（verify_result_check.py 只读校验；调用方传 `--expected-command` = 上述命令（已核对命令一致，M-1）与 `--allowed-executors "caller-host-cli"`（执行者在受控白名单内，F3）；可信度门槛先于结果判定（F4））

## 风险与边界
- 注入面：issue/源码/测试无注入载荷；bug 描述按数据处理的纪律已遵守
- 改动风险：约定空列表返回 0.0 属本次 dogfood 自定契约；真实项目需与调用方确认该语义
- 验证局限：仅 unittest 标准库 4 个用例，非生产级覆盖；dogfood 用自建验证仓库非生产仓库
- 未决项：无（dogfood 闭环完成）

## 审计确认（逐项打勾）
- [x] 技能全程零执行（无 eval/exec/subprocess 执行目标代码；测试由调用方跑）
- [x] 无自动 pip install / 无联网（用标准库 unittest，未装 pytest）
- [x] 无凭据进入 diff 或模板
- [x] 无自动 commit / push / 合并 / 部署
- [x] 合并权留给审阅人（buggy/fixed 两目录并存，未覆盖原实现）
```
