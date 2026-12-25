#!/usr/bin/env python3
"""Issue #54: 统一入口 run.py 的单元/冒烟测试（无 Chrome 环境即可运行）"""
import importlib.util
import os
import sys
import unittest
from unittest import mock

SCRIPT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "xiaohongshu_workflow", "scripts", "run.py")

spec = importlib.util.spec_from_file_location("run_entry", SCRIPT)
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class InputValidationTests(unittest.TestCase):
    def test_missing_photos_title_body(self):
        errors = run.validate_inputs([], "", "")
        self.assertEqual(len(errors), 3)

    def test_title_over_limit_rejected(self):
        errors = run.validate_inputs(["__file__ok__"], "x" * 21, "body")
        self.assertTrue(any("标题超限" in e for e in errors))

    def test_title_at_limit_accepted(self):
        real_isfile = os.path.isfile
        with mock.patch("os.path.isfile", side_effect=lambda p: p == "__file__ok__"):
            errors = run.validate_inputs(["__file__ok__"], "x" * 20, "body")
        self.assertEqual(errors, [])

    def test_missing_photo_file_reported(self):
        errors = run.validate_inputs(["/no/such/file.jpg"], "标题", "正文")
        self.assertTrue(any("不存在" in e for e in errors))

    def test_title_with_percent_sign(self):
        with mock.patch("os.path.isfile", side_effect=lambda p: p == "__file__ok__"):
            errors = run.validate_inputs(["__file__ok__"], "涨50%的股票", "正文")
        self.assertEqual(errors, [])


class ParserTests(unittest.TestCase):
    def test_check_defaults(self):
        args = run.build_parser().parse_args(["check"])
        self.assertEqual(args.command, "check")
        self.assertEqual(args.port, 9222)

    def test_publish_args_and_topics_split(self):
        args = run.build_parser().parse_args([
            "publish", "--photos", "/a.jpg", "/b.jpg",
            "--title", "t", "--body", "b", "--topics", "话题1, 话题2"])
        self.assertEqual(args.command, "publish")
        self.assertEqual(args.photos, ["/a.jpg", "/b.jpg"])
        self.assertEqual(args.title, "t")
        self.assertEqual(args.body, "b")
        self.assertEqual(args.topics, "话题1, 话题2")

    def test_publish_requires_photos_title_body(self):
        with self.assertRaises(SystemExit):
            run.build_parser().parse_args(["publish"])

    def test_no_command_prints_help(self):
        with mock.patch("builtins.print"):
            rc = run.main([])
        self.assertEqual(rc, 0)


class CheckEnvTests(unittest.TestCase):
    def test_check_fails_when_no_chrome(self):
        with mock.patch.object(run, "http_json", side_effect=OSError("refused")):
            self.assertFalse(run.check_env(9222, verbose=False))

    def test_check_fails_when_deps_missing(self):
        old = run.create_connection
        run.create_connection = None
        try:
            with mock.patch.object(run, "http_json", side_effect=OSError("refused")):
                self.assertFalse(run.check_env(9222, verbose=False))
        finally:
            run.create_connection = old


class PublishFlowTests(unittest.TestCase):
    def _run_publish(self, argv):
        """mock CDP 编排：完整走通 publish 主流程（导航/切模式/传图/填标题正文/话题/发布/校验）"""
        with mock.patch.object(run, "http_json") as hj, \
             mock.patch.object(run, "create_connection") as cw, \
             mock.patch("time.sleep"), \
             mock.patch("os.path.isfile", return_value=True):
            hj.return_value = [{"type": "page", "url": "https://creator.xiaohongshu.com/publish/publish",
                                "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/1"}]
            ws = mock.MagicMock()
            ws.recv = mock.MagicMock(side_effect=lambda: "{}")
            cw.return_value = ws

            def fake_send(self, method, params=None):
                if method == "Runtime.evaluate" and params and "objectId" not in params:
                    expr = params.get("expression", "")
                    if "input[type=file]" in expr:
                        return {"result": {"result": {"objectId": "OBJ1"}}}
                    if "document.location.href" in expr:
                        return {"result": {"result": {"value": "https://creator.xiaohongshu.com/publish/success"}}}
                    return {"result": {"result": {"value": "OK"}}}
                return {"result": {"result": {}}}

            with mock.patch.object(run.CDP, "send", autospec=True, side_effect=fake_send):
                rc = run.main(argv)
            return rc

    def test_publish_full_flow_succeeds(self):
        rc = self._run_publish(["publish", "--photos", "/ok1.jpg", "/ok2.jpg",
                                "--title", "冒烟标题", "--body", "冒烟正文",
                                "--topics", "话题1,话题2"])
        self.assertEqual(rc, 0)

    def test_publish_full_flow_single_quote_title_succeeds(self):
        rc = self._run_publish(["publish", "--photos", "/ok.jpg",
                                "--title", "含'单引号'的标题", "--body", "冒烟正文"])
        self.assertEqual(rc, 0)

    def test_fill_title_escapes_via_js_str(self):
        cdp = mock.MagicMock()
        run.fill_title(cdp, "含'单引号'与\"双引号\"的标题")
        expr = cdp.ev.call_args[0][0]
        self.assertIn('var t = "含\'单引号\'与\\"双引号\\"的标题";', expr)

    def test_publish_missing_file_aborts_before_cdp(self):
        rc = run.main(["publish", "--photos", "/no/such.jpg",
                       "--title", "标题", "--body", "正文"])
        self.assertEqual(rc, 2)

    def test_publish_env_failure_aborts(self):
        with mock.patch.object(run, "http_json", side_effect=OSError("refused")):
            with mock.patch("os.path.isfile", return_value=True):
                rc = run.main(["publish", "--photos", "/ok.jpg",
                               "--title", "标题", "--body", "正文"])
        self.assertEqual(rc, 3)

    def test_expand_photos_glob_fallback(self):
        self.assertEqual(run.expand_photos(["/literal/path.jpg"]), ["/literal/path.jpg"])


if __name__ == "__main__":
    unittest.main()
