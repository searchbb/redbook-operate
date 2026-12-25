#!/usr/bin/env python3
"""Issue #116 测试：部署环境快速自检脚本 preflight_check.py。

覆盖：
1. 依赖检查：Python 版本 / 第三方包
2. 端口检查：占用与空闲（起本地监听模拟占用）
3. 配置检查：cookies.json 缺失、占位值、正常；constraints.json 缺字段/正常；环境变量
4. 目录权限：正常、目录缺失
5. 报告渲染与 CLI 退出码（--json / fatal 退出 1）
"""
import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "preflight_check.py"


def load_script(path=SCRIPT):
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pf = load_script()


def write_cookies(path, values):
    """按必填字段生成 cookies.json 内容。values 为字段->值映射。"""
    items = [
        {"name": f, "value": values.get(f, ""), "domain": ".xiaohongshu.com", "path": "/"}
        for f in pf.COOKIE_REQUIRED_FIELDS
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f)


class TestDependencyChecks(unittest.TestCase):
    def test_python_ok_on_test_env(self):
        # 测试运行环境必然 >= 3.8（与项目要求一致）
        result = pf.check_python()
        self.assertEqual(result.level, pf.LEVEL_OK)
        self.assertEqual(result.section, "依赖环境")

    def test_packages_ok_or_fatal(self):
        results = pf.check_packages()
        self.assertEqual(len(results), 1)
        self.assertIn(results[0].level, (pf.LEVEL_OK, pf.LEVEL_FATAL))
        if results[0].level == pf.LEVEL_FATAL:
            self.assertIn("pip install", results[0].hint)

    def test_missing_package_fatal(self):
        # find_spec 对缺失顶层模块返回 None（不抛 ImportError）→ 应判缺失并 FATAL
        original_find_spec = importlib.util.find_spec
        importlib.util.find_spec = lambda module: None
        try:
            results = pf.check_packages()
        finally:
            importlib.util.find_spec = original_find_spec
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].level, pf.LEVEL_FATAL)
        self.assertIn("缺少依赖", results[0].message)
        self.assertIn("pip install", results[0].hint)


class TestPortCheck(unittest.TestCase):
    def test_free_port_ok(self):
        # 找一个确定空闲的端口
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            free_port = s.getsockname()[1]
        result = pf.check_port(free_port)
        self.assertEqual(result.level, pf.LEVEL_OK)

    def test_occupied_port_warn(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        try:
            result = pf.check_port(port)
        finally:
            server.close()
        self.assertEqual(result.level, pf.LEVEL_WARN)
        self.assertIn("curl", result.hint)


class TestCookieConfig(unittest.TestCase):
    def test_missing_file_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = pf.check_cookie_config(os.path.join(tmp, "cookies.json"))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].level, pf.LEVEL_FATAL)
        self.assertIn("cookies.example.json", result[0].hint)

    def test_placeholder_value_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cookies.json")
            write_cookies(path, {"web_session": "YOUR_WEB_SESSION"})
            results = pf.check_cookie_config(path)
        self.assertTrue(any(r.level == pf.LEVEL_FATAL for r in results))
        self.assertTrue(any("占位值" in r.message for r in results))

    def test_empty_value_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cookies.json")
            write_cookies(path, {})
            results = pf.check_cookie_config(path)
        self.assertTrue(any(r.level == pf.LEVEL_FATAL for r in results))

    def test_valid_file_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cookies.json")
            write_cookies(path, {f: "real_%d" % i for i, f in enumerate(pf.COOKIE_REQUIRED_FIELDS)})
            results = pf.check_cookie_config(path)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].level, pf.LEVEL_OK)

    def test_invalid_json_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cookies.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
            results = pf.check_cookie_config(path)
        self.assertEqual(results[0].level, pf.LEVEL_FATAL)


class TestConstraintsCheck(unittest.TestCase):
    def test_missing_file_warn(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = pf.check_constraints(os.path.join(tmp, "constraints.json"))
        self.assertEqual(result.level, pf.LEVEL_WARN)

    def test_missing_fields_warn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "constraints.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"max_publish_per_session": 1}, f)
            result = pf.check_constraints(path)
        self.assertEqual(result.level, pf.LEVEL_WARN)
        self.assertIn("缺少基础字段", result.message)

    def test_complete_file_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "constraints.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({k: 1 for k in pf.CONSTRAINTS_BASE_FIELDS}, f)
            result = pf.check_constraints(path)
        self.assertEqual(result.level, pf.LEVEL_OK)


class TestEnvCredentials(unittest.TestCase):
    def test_unset_env_warn(self):
        old = os.environ.pop("XHS_PHONE", None)
        try:
            results = pf.check_env_credentials()
        finally:
            if old is not None:
                os.environ["XHS_PHONE"] = old
        self.assertTrue(any(r.level == pf.LEVEL_WARN for r in results))
        self.assertTrue(all("export" in r.hint or not r.hint for r in results))

    def test_set_env_ok(self):
        old = os.environ.get("XHS_PHONE")
        os.environ["XHS_PHONE"] = "13800000000"
        try:
            results = pf.check_env_credentials()
        finally:
            if old is None:
                os.environ.pop("XHS_PHONE", None)
            else:
                os.environ["XHS_PHONE"] = old
        self.assertTrue(all(r.level == pf.LEVEL_OK for r in results))


class TestDirPermissions(unittest.TestCase):
    def test_normal_dirs_ok(self):
        results = pf.check_dir_permissions()
        # 测试环境可写，应全部 OK
        for r in results:
            self.assertEqual(r.level, pf.LEVEL_OK, r.message)

    def test_probe_rw_missing_dir(self):
        self.assertEqual(pf._probe_rw("/nonexistent_dir_xyz"), "missing")


class TestReportAndCli(unittest.TestCase):
    def test_report_contains_summary(self):
        results = pf.run_all_checks()
        report = pf.render_report(results)
        for keyword in ("依赖环境", "端口", "配置", "目录权限", "汇总"):
            self.assertIn(keyword, report)

    def test_json_report_structure(self):
        results = pf.run_all_checks()
        data = json.loads(pf.render_json(results))
        self.assertIn("summary", data)
        self.assertIn("passed", data)
        self.assertEqual(
            data["passed"], data["summary"]["fatal"] == 0)
        for item in data["results"]:
            self.assertIn(item["level"], ("fatal", "warn", "ok"))
            self.assertIn("name", item)

    def test_cli_exit_code_with_fatal(self):
        # 指向不存在的 cookie 文件 → 必然 fatal → 退出码 1
        with tempfile.TemporaryDirectory() as tmp:
            code = pf.main(["--cookie-file", os.path.join(tmp, "nope.json"), "--json"])
        self.assertEqual(code, 1)

    def test_cli_exit_code_zero_when_no_fatal(self):
        # 全部依赖可导入的运行环境 + 完整 cookie/constraints → 无 fatal
        with tempfile.TemporaryDirectory() as tmp:
            cookie = os.path.join(tmp, "cookies.json")
            write_cookies(cookie, {f: "v_%s" % f for f in pf.COOKIE_REQUIRED_FIELDS})
            constraints = os.path.join(tmp, "constraints.json")
            with open(constraints, "w", encoding="utf-8") as f:
                json.dump({k: 1 for k in pf.CONSTRAINTS_BASE_FIELDS}, f)
            code = pf.main([
                "--cookie-file", cookie, "--constraints-file", constraints, "--json",
            ])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
