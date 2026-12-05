# Beta 第二节点验证记录（未完成验收）

日期：2026-12-05（北京时间）。基线：`3e32f4d`。本轮使用用户提供的四份 Word 材料；网页正文未读取成功，未把未取得的网页内容作为依据。

## 版本与范围

开发副本为 `studyseat-beta`，分支为 `codex/beta-phase2`。页面改动、7 项规则回归、3 项证据保护回归以及可独立复跑的浏览器套件已形成草稿。规则沿用 Alpha 既有实现；SRS 确认、第一天 Beta 分支整合和最终双角色验收仍未完成。

本文件只记录实际执行结果，**不表示全部测试通过或可以合并发布**。

| 检查 | 实际结果 | 证据 |
| --- | --- | --- |
| 全量后端 pytest（新增规则用例后） | 202 通过，2 失败，0 跳过；共 204 项。此轮发生在增加 3 项验证器保护用例之前 | [backend.xml](../evidence/beta-day2/backend.xml) |
| 新增规则及验证器保护测试 | 10 通过（其中 7 项规则用例与上行重叠），0 失败，0 跳过 | [focused-final.xml](../evidence/beta-day2/focused-final.xml) |
| Ruff 检查与格式 | 通过 | [静态检查结果](../evidence/beta-day2/static-checks.json) |
| 新改动的三个 JS 文件语法 | 通过 | 同上 |
| 历史静态原型 Node 测试 | 71 通过，0 失败，0 跳过 | [原型测试日志](../evidence/beta-day2/prototype-tests.txt) |
| 新真实服务浏览器套件 | 未运行到浏览器步骤：启动本地 HTTP 监听时返回 `Operation not permitted` | [环境阻塞记录](../evidence/beta-day2/execution-blockers.json) |
| 完整 Phase 4 验证器、进程恢复、HTTP 负载、Windows/Edge 和真实手机 | 本轮未验证，不沿用历史结果当作本轮通过 | 待允许本地服务运行后保存新结果 |

不相加重叠用例，不以静态原型测试替代真实 API 或浏览器验证。

## 后端两项失败

两项均为原有 `test_performance_evidence.py::test_load_report_uses_requested_directory_without_touching_history`（绝对路径/相对路径两个参数）。子进程执行真实 `phase4_load.py` 返回非零状态。该脚本需要在 `127.0.0.1` 创建 HTTP 监听，本环境的浏览器隔离验证启动也在同一操作处被拒绝。

JUnit 保留实际失败栈；没有将其改为跳过、删除断言或写成通过。完整的 HTTP 正确性与性能证据仍须在允许监听的环境复跑，不能仅凭当前错误确定全部运行结果。

## 本次边界结果

- 签到：结束前一微秒成功，结束时刻和后一微秒均拒绝；状态、首次签到/结束时间与审计按预期保存；重复请求不重复审计。
- 关闭：分别验证座位/整间范围中的使用中、暂离中预约。同范围的后续待签到预约保留；拒绝关闭后四张业务表与预览前一致。
- 证据保护：已有输出目录不覆盖；模拟监听拒绝（PermissionError 与 Werkzeug 的 SystemExit）时报告失败，并恢复测试时钟，不能生成浏览器通过结果。

这些是对当前候选规则的技术检查。规则的正式批准仍由需求与管理负责人完成，见 [SRS 候选决策](SRS-BETA-DECISIONS.md)。

## 下一步

1. 确认两项候选规则，补正式 SRS 修订、真实 Issue 和负责人。
2. 取得当前 main / `beta/day1-baseline` 源码，在其上整合并复跑。
3. 在允许本地 HTTP 服务和浏览器运行的环境，从仓库根目录按 [节点说明](BETA-DAY2.md) 执行 `verify_beta_day2.py`，选择全新的证据目录。
4. 修复真实运行中发现的问题后再复跑相关回归；通过后由非作者复核，再形成 PR 和可发布日志。当前没有推送、PR、合并、发布或团队正式验收记录。
