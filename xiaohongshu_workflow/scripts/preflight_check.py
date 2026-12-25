#!/usr/bin/env python3
"""部署环境快速自检脚本（Issue #116）。

只做检查与提示，不做任何自动修复。检查项：
1. 基础依赖版本（Python / websocket-client / websockets / Pillow / Chrome）
2. 目标端口占用（默认 Chrome 调试端口 9222）
3. 必要配置文件与基础字段（cookies.json / constraints.json / 环境变量凭据）
4. 工作目录读写权限

输出三级结构化报告：致命错误(FATAL) / 警告(WARN) / 正常(OK)。
存在致命错误时退出码 1，否则 0。

用法:
    python3 xiaohongshu_workflow/scripts/preflight_check.py
    python3 xiaohongshu_workflow/scripts/preflight_check.py --port 9222
    python3 xiaohongshu_workflow/scripts/preflight_check.py --json
"""
import argparse
import importlib.util
import json
import os
import shutil
import socket
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(os.path.dirname(SCRIPTS_DIR), "tests")

LEVEL_FATAL = "fatal"
LEVEL_WARN = "warn"
LEVEL_OK = "ok"
LEVEL_LABEL = {LEVEL_FATAL: "致命错误", LEVEL_WARN: "警告", LEVEL_OK: "正常"}

MIN_PYTHON = (3, 8)

REQUIRED_PACKAGES = [
    ("websocket-client", "websocket"),
    ("websockets", "websockets"),
    ("Pillow", "PIL"),
]

CHROME_CANDIDATES = [
    "google-chrome", "google-chrome-stable",
    "chrome", "chromium", "chromium-browser",
]

DEFAULT_PORT = 9222

COOKIE_REQUIRED_FIELDS = [
    "access-token-creator.xiaohongshu.com",
    "web_session",
    "x-user-id-creator.xiaohongshu.com",
]
COOKIE_PLACEHOLDER_PREFIX = "YOUR_"

CONSTRAINTS_BASE_FIELDS = [
    "max_publish_per_session",
    "max_reply_per_session",
    "jitter_ratio",
]

CREDENTIAL_ENV_VARS = [
    ("XHS_PHONE", "登录/发短信类脚本（send_sms.py / send_code.py）使用的手机号"),
]

PROBE_PREFIX = ".preflight_probe_"


class CheckResult:
    """单项检查结果。section 用于报告分节（依赖环境/端口/配置/目录权限）。"""

    def __init__(self, section, name, level, message, hint=""):
        self.section = section
        self.name = name
        self.level = level
        self.message = message
        self.hint = hint

    def to_dict(self):
        return {
            "name": self.name,
            "level": self.level,
            "message": self.message,
            "hint": self.hint,
        }


def check_python():
    """检查 Python 解释器版本是否满足项目要求（>= 3.8）。"""
    if sys.version_info >= MIN_PYTHON:
        return CheckResult(
            "依赖环境", "Python 版本", LEVEL_OK,
            "Python %d.%d.%d（要求 >= %d.%d）"
            % (sys.version_info[:3] + MIN_PYTHON),
        )
    return CheckResult(
        "依赖环境", "Python 版本", LEVEL_FATAL,
        "Python %d.%d.%d 低于要求的 %d.%d"
        % (sys.version_info[:3] + MIN_PYTHON),
        "修复提示: 安装 Python %d.%d 及以上版本（README 快速开始要求 Python 3.8+）"
        % MIN_PYTHON,
    )


def check_packages():
    """检查第三方依赖包是否可导入。"""
    results = []
    missing = []
    for pip_name, module in REQUIRED_PACKAGES:
        try:
            spec = importlib.util.find_spec(module)
        except (ImportError, ValueError):
            spec = None
        if spec is None:
            missing.append(pip_name)
    if missing:
        results.append(CheckResult(
            "依赖环境", "Python 依赖",
            LEVEL_FATAL,
            "缺少依赖: %s" % ", ".join(missing),
            "修复提示: pip install %s" % " ".join(missing),
        ))
    else:
        results.append(CheckResult(
            "依赖环境", "Python 依赖",
            LEVEL_OK,
            "已安装: %s" % ", ".join(p for p, _ in REQUIRED_PACKAGES),
        ))
    return results


def check_chrome():
    """检查 Chrome/Chromium 可执行文件是否存在。"""
    for exe in CHROME_CANDIDATES:
        path = shutil.which(exe)
        if path:
            return CheckResult("依赖环境", "Chrome 浏览器", LEVEL_OK, "已找到: %s (%s)" % (exe, path))
    return CheckResult(
        "依赖环境", "Chrome 浏览器", LEVEL_WARN,
        "未在 PATH 中找到 Chrome/Chromium（仅浏览器自动化流程需要）",
        "修复提示: 安装 google-chrome-stable 或 chromium，"
        "参见 README「快速开始」第 3 步",
    )


def check_port(port=DEFAULT_PORT):
    """检查目标端口是否被占用。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2)
    try:
        code = sock.connect_ex(("127.0.0.1", port))
    finally:
        sock.close()
    if code == 0:
        return CheckResult(
            "端口", "端口 %d" % port, LEVEL_WARN,
            "端口 %d 已被占用（可能是已启动的调试 Chrome，也可能是冲突）" % port,
            "修复提示: 先确认占用者: curl -s http://127.0.0.1:%d/json 。"
            "若非调试 Chrome，请更换端口或释放占用进程" % port,
        )
    return CheckResult("端口", "端口 %d" % port, LEVEL_OK, "端口空闲，可供调试 Chrome 使用")


def check_cookie_config(cookie_file=None):
    """检查 cookies.json 是否存在、必填字段是否填写（非占位值）。"""
    path = cookie_file or os.path.join(SCRIPTS_DIR, "cookies.json")
    if not os.path.exists(path):
        example = os.path.join(SCRIPTS_DIR, "cookies.example.json")
        hint = "修复提示: 参考 %s 创建真实配置文件" % (
            os.path.relpath(example, REPO_ROOT)
            if os.path.exists(example) else "scripts/cookies.example.json"
        )
        return [CheckResult(
            "配置", "Cookie 配置 (%s)" % os.path.relpath(path, REPO_ROOT),
            LEVEL_FATAL, "配置文件不存在",
            hint,
        )]
    results = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        return [CheckResult(
            "配置", "Cookie 配置 (%s)" % os.path.relpath(path, REPO_ROOT),
            LEVEL_FATAL, "读取/解析失败: %s" % e,
            "修复提示: 确认该文件为 UTF-8 编码的合法 JSON 数组",
        )]
    if not isinstance(data, list) or not data:
        return [CheckResult(
            "配置", "Cookie 配置 (%s)" % os.path.relpath(path, REPO_ROOT),
            LEVEL_FATAL, "格式错误: 期望非空 JSON 数组",
            "修复提示: 参考 cookies.example.json 的数组结构",
        )]
    by_name = {}
    for item in data:
        if isinstance(item, dict) and "name" in item:
            by_name[item["name"]] = str(item.get("value", ""))
    missing = [f for f in COOKIE_REQUIRED_FIELDS if f not in by_name]
    if missing:
        results.append(CheckResult(
            "配置", "Cookie 必填字段", LEVEL_FATAL,
            "缺少必填 Cookie: %s" % ", ".join(missing),
            "修复提示: 从 creator.xiaohongshu.com 登录态导出这些 Cookie（见 cookie_auth.py）",
        ))
        return results
    placeholders = [
        f for f in COOKIE_REQUIRED_FIELDS
        if not by_name[f] or by_name[f].startswith(COOKIE_PLACEHOLDER_PREFIX)
    ]
    if placeholders:
        results.append(CheckResult(
            "配置", "Cookie 必填字段", LEVEL_FATAL,
            "字段仍为空或占位值: %s" % ", ".join(placeholders),
            "修复提示: 替换 YOUR_* 占位值为真实登录 Cookie",
        ))
    else:
        results.append(CheckResult(
            "配置", "Cookie 必填字段", LEVEL_OK,
            "必填字段已填写（%d 项）" % len(COOKIE_REQUIRED_FIELDS),
        ))
    return results


def check_constraints(path=None):
    """检查 constraints.json 是否存在且基础字段完整。"""
    path = path or os.path.join(os.path.dirname(SCRIPTS_DIR), "constraints.json")
    label = "防风控配置 (%s)" % os.path.relpath(path, REPO_ROOT)
    if not os.path.exists(path):
        return CheckResult(
            "配置", label, LEVEL_WARN, "constraints.json 不存在",
            "修复提示: 流量采集等脚本将回退内置默认值；如需自定义请参考 anti_risk.py 创建该文件",
        )
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        return CheckResult(
            "配置", label, LEVEL_WARN, "读取/解析失败: %s" % e,
            "修复提示: 修正为合法 JSON 后重试",
        )
    if not isinstance(data, dict):
        return CheckResult(
            "配置", label, LEVEL_WARN, "格式错误: 期望 JSON 对象",
            "修复提示: 参考 anti_risk.py 的 DEFAULT_LIMITS 结构",
        )
    missing = [k for k in CONSTRAINTS_BASE_FIELDS if k not in data]
    if missing:
        return CheckResult(
            "配置", label, LEVEL_WARN,
            "缺少基础字段: %s（将回退默认值）" % ", ".join(missing),
            "修复提示: 补充字段或删除该文件以完全使用默认值",
        )
    return CheckResult("配置", label, LEVEL_OK, "基础字段完整")


def check_env_credentials():
    """检查凭据类环境变量是否设置（未设置仅提示，按需使用）。"""
    results = []
    for var, usage in CREDENTIAL_ENV_VARS:
        if os.environ.get(var):
            results.append(CheckResult(
                "配置", "环境变量 %s" % var, LEVEL_OK, "已设置",
            ))
        else:
            results.append(CheckResult(
                "配置", "环境变量 %s" % var, LEVEL_WARN, "未设置",
                "修复提示: 仅 %s 需要；使用前执行 export %s=<值>" % (usage, var),
            ))
    return results


def _probe_rw(directory):
    """在目录内实际创建/删除探针文件，验证读写权限。"""
    if not os.path.isdir(directory):
        return "missing"
    probe = os.path.join(directory, PROBE_PREFIX + str(os.getpid()))
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("probe")
        os.remove(probe)
    except OSError:
        return "no_access"
    return "ok"


def check_dir_permissions():
    """检查关键工作目录的读写权限。"""
    results = []
    for label, directory in [
        ("仓库根目录", REPO_ROOT),
        ("scripts 目录", SCRIPTS_DIR),
        ("tests 目录", TESTS_DIR),
    ]:
        state = _probe_rw(directory)
        shown = os.path.relpath(directory, REPO_ROOT) if label != "仓库根目录" else directory
        if state == "missing":
            level = LEVEL_WARN
            msg = "目录不存在: %s" % shown
            hint = "修复提示: 确认仓库完整性（git status / 重新克隆）"
        elif state == "no_access":
            level = LEVEL_FATAL
            msg = "无读写权限: %s" % shown
            hint = "修复提示: chmod u+rwX %s 或以有权限的用户运行" % shown
        else:
            level = LEVEL_OK
            msg = "可读写: %s" % shown
            hint = ""
        results.append(CheckResult("目录权限", "目录权限 · %s" % label, level, msg, hint))
    return results


def run_all_checks(port=DEFAULT_PORT, cookie_file=None, constraints_file=None):
    """执行全部检查并返回 CheckResult 列表。"""
    results = []
    results.append(check_python())
    results.extend(check_packages())
    results.append(check_chrome())
    results.append(check_port(port))
    results.extend(check_cookie_config(cookie_file))
    results.append(check_constraints(constraints_file))
    results.extend(check_env_credentials())
    results.extend(check_dir_permissions())
    return results


def render_report(results):
    """渲染文本报告。"""
    lines = ["=" * 62, "部署环境自检报告（preflight_check）", "=" * 62]
    order = [LEVEL_FATAL, LEVEL_WARN, LEVEL_OK]
    for section in ("依赖环境", "端口", "配置", "目录权限"):
        lines.append("")
        lines.append("【%s】" % section)
        for r in [r for r in results if r.section == section]:
            lines.append("  [%s] %s: %s" % (
                {"fatal": "X", "warn": "!", "ok": "OK"}[r.level], r.name, r.message))
            if r.hint:
                lines.append("        " + r.hint)
    counts = {lv: sum(1 for r in results if r.level == lv) for lv in order}
    lines.append("")
    lines.append("-" * 62)
    lines.append(
        "汇总: 致命错误 %d | 警告 %d | 正常 %d"
        % (counts[LEVEL_FATAL], counts[LEVEL_WARN], counts[LEVEL_OK]))
    if counts[LEVEL_FATAL]:
        lines.append("结论: 存在致命错误，请先按上述修复提示处理后再部署。")
    elif counts[LEVEL_WARN]:
        lines.append("结论: 无致命错误，存在警告项，请按需确认。")
    else:
        lines.append("结论: 环境自检全部通过。")
    return "\n".join(lines)


def render_json(results):
    """渲染 JSON 报告。"""
    counts = {
        "fatal": sum(1 for r in results if r.level == LEVEL_FATAL),
        "warn": sum(1 for r in results if r.level == LEVEL_WARN),
        "ok": sum(1 for r in results if r.level == LEVEL_OK),
    }
    return json.dumps(
        {
            "summary": counts,
            "passed": counts["fatal"] == 0,
            "results": [r.to_dict() for r in results],
        },
        ensure_ascii=False,
        indent=2,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="部署环境快速自检（只检查不修复）")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="目标端口（默认 %d）" % DEFAULT_PORT)
    parser.add_argument("--cookie-file", default=None,
                        help="cookies.json 路径（默认 scripts/cookies.json）")
    parser.add_argument("--constraints-file", default=None,
                        help="constraints.json 路径（默认 xiaohongshu_workflow/constraints.json）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式报告")
    args = parser.parse_args(argv)

    results = run_all_checks(
        port=args.port,
        cookie_file=args.cookie_file,
        constraints_file=args.constraints_file,
    )
    if args.json:
        print(render_json(results))
    else:
        print(render_report(results))
    return 1 if any(r.level == LEVEL_FATAL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
