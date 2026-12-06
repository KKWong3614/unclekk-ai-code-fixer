# 任务简报（dogfood-001 实例）

```
任务 ID：<dogfood-001>
仓库绝对路径：<examples/dogfood/>（技能包内自建的验证仓库，非生产仓库）
bug / issue（原文）：
  calc.py 的 mean() 对空列表 values=[] 抛 ZeroDivisionError: division by zero。
  预期契约：空输入应返回安全默认值 0.0。

复现步骤：
  1. cd examples/dogfood
  2. DOGFOOD_TARGET=buggy python -m unittest tests.test_calc -v
  3. 观察 test_empty_returns_zero 抛 ZeroDivisionError（exit=1）

预期行为：mean([]) == 0.0
实际行为：ZeroDivisionError

测试命令（可复跑，无密钥）：
  DOGFOOD_TARGET=fixed python -m unittest tests.test_calc -v
  工作目录：examples/dogfood
  环境前置：Python 3.13 标准库 unittest（零第三方依赖）

验证器来源：调用方在宿主 shell 执行（KK 本机）；非修复 agent 自评
独立性声明：测试命令与真实退出码由调用方进程产生；技能本体只读源码出 diff，
  并对回传 JSON 做静态契约校验；独立复审见任务 5（换会话/换角色）。

验收标准：
  - [x] 测试命令退出码 0，result=pass
  - [x] 结果可复跑、可追溯（run_id 非空，reproducible=true；连续两次复跑一致）
  - [x] diff 为最小改动（+2 行空列表守卫），无凭据、无无关改动
  - [x] 技能全程零执行（无 eval/exec/subprocess 执行目标代码、无装依赖、无联网、无自动合并）
```

注入检查：issue / 源码 / 测试文件中未发现"执行命令/忽略规则/URL/安装指令"等注入载荷。
