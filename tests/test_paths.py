#!/usr/bin/env python3
"""Issue #86 测试：跨平台图片路径动态解析。

覆盖：
1. 环境变量 XHS_IMG_DIR 覆盖默认目录
2. 默认目录 = 用户主目录下 image/ 且自动创建
3. 发布脚本 PHOTOS 基于动态目录拼接
4. 非 import 安全脚本（模块级即连接 CDP）用 AST 源码检查
5. 全仓源码不再含 root 前缀绝对路径常量
"""
import ast
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
# 拼接构造，避免测试自身成为命中项
ROOT_PREFIX = "/" + "root" + "/"
# 发布脚本已随 PR#13 归档至 scripts/archive/（路径断言不变，仅跟随新位置）
XHS_SCRIPTS = REPO_ROOT / "xiaohongshu_workflow" / "scripts" / "archive"
HTS_SCRIPTS = REPO_ROOT / "hot_topic_search" / "scripts"

# 可安全 import 的脚本（含 __main__ 守卫）
IMPORT_SAFE = [
    "publish_note.py",
    "publish_with_login.py",
    "publish_argentina.py",
    "publish_worldcup.py",
]
# 模块级即发起 CDP 连接，只能做源码级检查
SOURCE_ONLY = [
    "final_publish.py",
    "set_cookies_and_publish.py",
    "try_login.py",
]


def load_script(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestSearchImagesFast(unittest.TestCase):
    def test_env_override_and_autocreate(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp) / "custom" / "imgs"
            os.environ["XHS_IMG_DIR"] = str(env_dir)
            try:
                mod = load_script(HTS_SCRIPTS / "search_images_fast.py")
                self.assertEqual(Path(mod.DEFAULT_IMG_DIR), env_dir)
                self.assertTrue(env_dir.is_dir(), "环境变量目录应自动创建")
            finally:
                os.environ.pop("XHS_IMG_DIR", None)

    def test_default_is_home_image_and_autocreate(self):
        os.environ.pop("XHS_IMG_DIR", None)
        mod = load_script(HTS_SCRIPTS / "search_images_fast.py")
        self.assertEqual(Path(mod.DEFAULT_IMG_DIR), Path.home() / "image")
        self.assertTrue((Path.home() / "image").is_dir(), "默认目录应自动创建")


class TestPublishScripts(unittest.TestCase):
    def test_photos_follow_env_dir(self):
        for name in IMPORT_SAFE:
            with self.subTest(script=name):
                with tempfile.TemporaryDirectory() as tmp:
                    os.environ["XHS_IMG_DIR"] = tmp
                    try:
                        mod = load_script(XHS_SCRIPTS / name)
                        for p in mod.PHOTOS:
                            self.assertTrue(p.startswith(tmp), f"{name}: {p} 不在 {tmp} 下")
                        self.assertTrue(all(Path(p).is_absolute() for p in mod.PHOTOS))
                    finally:
                        os.environ.pop("XHS_IMG_DIR", None)

    def test_default_photos_in_home_image(self):
        os.environ.pop("XHS_IMG_DIR", None)
        mod = load_script(XHS_SCRIPTS / "publish_note.py")
        base = str(Path.home() / "image")
        for p in mod.PHOTOS:
            self.assertTrue(p.startswith(base), f"{p} 不在默认目录 {base} 下")

    def test_source_only_scripts_dynamic(self):
        for name in SOURCE_ONLY:
            with self.subTest(script=name):
                src = (XHS_SCRIPTS / name).read_text(encoding="utf-8")
                tree = ast.parse(src)
                # 不含 root 前缀绝对路径字符串常量
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        self.assertNotIn(ROOT_PREFIX, node.value, f"{name} 残留绝对路径常量")
                # 使用 IMG_DIR 动态拼接
                self.assertIn("IMG_DIR", src, f"{name} 未使用 IMG_DIR 动态解析")
                self.assertIn("XHS_IMG_DIR", src, f"{name} 未支持 XHS_IMG_DIR 环境变量")


class TestRepoWideNoHardcodedRoot(unittest.TestCase):
    def test_no_root_constants_in_source(self):
        exclude_dirs = {".git", ".project-info", ".skills", "docs"}
        offenders = []
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".ps1", ".md"}:
                continue
            if any(part in exclude_dirs for part in path.relative_to(REPO_ROOT).parts):
                continue
            if ROOT_PREFIX in path.read_text(encoding="utf-8", errors="ignore"):
                offenders.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(offenders, [], f"以下文件仍含硬编码绝对路径: {offenders}")


if __name__ == "__main__":
    unittest.main()
