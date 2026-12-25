#!/usr/bin/env python3
"""Issue #1037 测试：依赖清单文档一致性（FAMILY_HIT #793 差异补充）。

覆盖：
1. README 说明根 requirements.txt 与 hot_topic_search/requirements.txt 的关系
2. hot_topic_search 子清单保留 Pillow>=10.0.0 更高下限，并注释与根清单的关系
3. 根清单存在时，断言其含 Pillow>=9，且 xiaohongshu_workflow 清单通过
   `-r ../requirements.txt` 引用根清单（PR #422 合入后的目标态）
4. 根清单缺失时，README 必须显式标注「前置依赖 PR #422」，避免文档悬空
5. README 记录与 #1023/PR #536 的 Python 版本口径收口
6. 依赖方案保持 Chrome CDP 9222，不引入 Playwright
"""
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
HTS_REQ = (REPO_ROOT / "hot_topic_search" / "requirements.txt").read_text(encoding="utf-8")
XHS_REQ = (REPO_ROOT / "xiaohongshu_workflow" / "requirements.txt").read_text(encoding="utf-8")
ROOT_REQ_PATH = REPO_ROOT / "requirements.txt"


class DependencyDocsTests(unittest.TestCase):
    def test_readme_documents_hot_topic_search_requirements_relationship(self):
        self.assertIn("hot_topic_search/requirements.txt", README)
        self.assertIn("Pillow>=10.0.0", README)
        self.assertIn("Pillow>=9", README)
        self.assertIn("根目录 `requirements.txt`", README)

    def test_hot_topic_search_requirements_keeps_stricter_pillow_and_relation_note(self):
        self.assertRegex(HTS_REQ, r"(?m)^Pillow>=10\.0\.0$")
        self.assertIn("requirements.txt", HTS_REQ)
        self.assertIn("Pillow>=9", HTS_REQ)

    def test_readme_marks_pr_422_as_prerequisite(self):
        self.assertIn("PR #422", README)
        self.assertIn("前置依赖", README)

    def test_readme_records_python_version_reconciliation_with_1023(self):
        self.assertIn("#1023", README)
        self.assertIn("3.10+", README)
        self.assertIn("3.11+", README)

    def test_dependency_contract_consistent_with_root_requirements(self):
        if ROOT_REQ_PATH.exists():
            root_req = ROOT_REQ_PATH.read_text(encoding="utf-8")
            self.assertRegex(root_req, r"(?m)^Pillow>=9")
            self.assertRegex(XHS_REQ, r"(?m)^-r \.\./requirements\.txt$")
        else:
            # PR #422 尚未合入：README 必须显式标注前置依赖，不能悬空断言可直接安装
            self.assertIn("前置依赖", README)
            self.assertIn("PR #422", README)
            self.assertIn("尚不存在", README)

    @unittest.skipUnless(ROOT_REQ_PATH.exists(), "根 requirements.txt 由 PR #422 引入，未合入时跳过目标态断言")
    def test_root_requirements_exists_with_pillow(self):
        root_req = ROOT_REQ_PATH.read_text(encoding="utf-8")
        self.assertRegex(root_req, r"(?m)^Pillow>=9")

    def test_no_playwright_dependency_introduced(self):
        for text in (README, HTS_REQ, XHS_REQ):
            self.assertNotRegex(text, re.compile(r"pip\s+install\s+playwright", re.IGNORECASE))
        self.assertIn("不依赖 Playwright", README)


if __name__ == "__main__":
    unittest.main()