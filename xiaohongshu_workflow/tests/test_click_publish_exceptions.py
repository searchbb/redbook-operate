#!/usr/bin/env python3
"""Issue #112 验收测试：click_publish.py 无裸 except，异常显式绑定并记录堆栈。"""
import ast
import unittest
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "scripts" / "archive" / "click_publish.py"


class NoBareExceptTest(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(TARGET.read_text(encoding="utf-8"))
        self.handlers = [
            node for node in ast.walk(self.tree) if isinstance(node, ast.ExceptHandler)
        ]

    def test_no_bare_except(self):
        bare = [h for h in self.handlers if h.type is None]
        self.assertEqual(bare, [], "存在裸 except:，会吞掉 KeyboardInterrupt/SystemExit")

    def test_handlers_bind_exception_object(self):
        unbound = [h for h in self.handlers if h.name is None]
        self.assertEqual(unbound, [], "存在未 as e 绑定异常对象的 except 处理器")

    def test_handlers_use_explicit_types(self):
        for handler in self.handlers:
            self.assertIsNotNone(handler.type, "except 必须显式列出异常类型")
            joined = ast.dump(handler.type)
            self.assertNotIn("KeyboardInterrupt", joined)
            self.assertNotIn("SystemExit", joined)

    def test_real_stack_logging(self):
        source = TARGET.read_text(encoding="utf-8")
        self.assertIn("exc_info=True", source, "异常处理需记录真实堆栈")

    def test_keyboardinterrupt_not_caught(self):
        source = ast.parse(TARGET.read_text(encoding="utf-8"))
        for node in ast.walk(source):
            if isinstance(node, ast.ExceptHandler):
                dumped = ast.dump(node.type or ast.Constant(value=None))
                self.assertNotIn("KeyboardInterrupt", dumped)
                self.assertNotIn("SystemExit", dumped)


if __name__ == "__main__":
    unittest.main()
