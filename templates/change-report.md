# 变更说明模板（Change Report）

> 用途：Step 4 交付件之一，与 diff + 外部测试报告一起交付。
> 铁律：测试结果只能抄录外部回传原文 + 静态校验判定；不得由技能自评、不得编造。

```
任务 ID：<task_id>

## 一句话结论
<如：修复 divide() 除零未处理的问题，外部测试 12/12 通过，待人工审阅合并>

## 改了什么
- 文件：<改动文件列表>
- 补丁：<patch.txt 路径 / 或内联 diff 摘要>
- 改动量：<+X / -Y 行，最小改动说明>

## 为什么
<根因分析：静态定位到的 bug 成因，引用源码位置，不臆测>

## 测试结果（外部验证器回传）
- 执行命令：<command 原文>
- 执行者 / 环境：<executor>
- 退出码：<exit_code> ；结论：<result>
- 结果摘要：<summary>
- run_id：<run_id> ；可复跑：<reproducible>
- 日志摘录：<log_excerpt 原文摘要>
- 静态校验判定：<verify_result_check.py 输出 PASS/FAIL/...>

## 风险与边界
- 注入面：<issue / 仓库内容是否含可疑指令，如何处理>
- 改动风险：<补丁可能影响的边界，未覆盖的场景>
- 验证局限：<测试覆盖范围、未测试路径、验证器独立性说明>
- 未决项：<需人工确认的点>

## 审计确认（逐项打勾）
- [ ] 技能全程零执行（无 eval/exec/subprocess 执行生成代码）
- [ ] 无自动 pip install / 无联网
- [ ] 无凭据进入 diff 或模板
- [ ] 无自动 commit / push / 合并 / 部署
- [ ] 合并权留给审阅人
```

## 交付清单

三件套齐备才算完成：**① patch.txt ② verification-result.json（外部回传 + 静态判定）③ 本 change-report.md**。缺一 = 未完成，不交付"通过"结论。
