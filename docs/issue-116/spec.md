# Issue #116 需求文档：部署环境快速自检脚本

## 背景

项目为纯 Python 脚本集合（无统一部署入口），新手本地部署时常见四类问题难以排查：
1. 依赖（Python 版本、websocket-client / websockets / Pillow、Chrome）缺失或版本不符；
2. Chrome 远程调试端口（默认 9222）被占用；
3. 配置文件缺失或字段未填写（`scripts/cookies.json`、`constraints.json`、`XHS_PHONE` 等环境变量）；
4. 工作目录无读写权限。

## 目标

新增一个自检脚本，执行后输出结构化报告，区分 **致命错误（FATAL）/ 警告（WARN）/ 正常（OK）** 三级，每项问题附简短修复提示。**只检查与提示，不做任何自动修复。**

## 范围

- 交付物：`xiaohongshu_workflow/scripts/preflight_check.py`（Python 3.8+，仅标准库实现检查逻辑本身）；
- 检查项：
  1. **依赖检查**：Python >= 3.8（FATAL）；`websocket-client`、`websockets`、`Pillow` 可导入（FATAL）；Chrome/Chromium 可执行文件存在（WARN，脚本类流程才需要）；
  2. **端口检查**：默认 9222（可用 `--port` 覆盖）是否被占用（占用 → WARN 提示确认是否为本机调试 Chrome）；
  3. **配置检查**：`scripts/cookies.json` 存在（缺失 → FATAL，指向 `cookies.example.json`）；必填 Cookie 字段已填写且非占位值（未填 → FATAL）；`constraints.json` 存在且基础字段完整（缺失/不完整 → WARN，缺省回退内置默认值）；`XHS_PHONE` 等环境变量仅在未设置时给 WARN 提示（登录类脚本才需要）；
  4. **目录权限**：仓库根目录、`scripts/`、`tests/` 可读可写（不可写 → FATAL）。
- 输出：文本报告（分节 + 三级标记 + 汇总计数）；`--json` 输出结构化 JSON；存在 FATAL 时退出码 1，否则 0。
- 测试：`xiaohongshu_workflow/tests/test_preflight_check.py`，覆盖各检查函数的正常/异常分支。

## 非目标

- 不自动安装依赖、不写配置文件、不杀端口进程（只提示）；
- 不改动现有脚本行为。
