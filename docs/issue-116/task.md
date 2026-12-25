# Issue #116 任务拆解

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 1 | 需求文档与方案设计 | `docs/issue-116/spec.md` / `plan.md` | ✅ |
| 2 | 实现 `preflight_check.py`（依赖/端口/配置/权限四类检查 + 三级报告） | `xiaohongshu_workflow/scripts/preflight_check.py` | ✅ |
| 3 | 单元测试（覆盖各检查函数正常/异常分支 + CLI 退出码） | `xiaohongshu_workflow/tests/test_preflight_check.py` | ✅ |
| 4 | 自审查（5 轴）+ 提交 + 建 PR + A2A QA | PR | ✅ |

## 验收标准

- `python3 xiaohongshu_workflow/scripts/preflight_check.py` 在当前仓库环境输出结构化报告，无未捕获异常；
- 有致命错误时退出码 1，`--json` 输出机器可读结果；
- `python3 -m unittest xiaohongshu_workflow.tests.test_preflight_check` 全绿。
