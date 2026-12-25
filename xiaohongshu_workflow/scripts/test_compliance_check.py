#!/usr/bin/env python3
"""Issue #65 合规自检模块单元测试。

运行: python3 -m unittest xiaohongshu_workflow.scripts.test_compliance_check -v
或:   cd xiaohongshu_workflow/scripts && python3 -m unittest test_compliance_check -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import compliance_check as cc


CUSTOM_CSV = (
    "word,category,replacement,whitelist\n"
    "最好用,ad_law,很好用,0\n"
    "最,ad_law,特别,0\n"
    "独家,limit,,1\n"
)

TITLE = "全网第一的神器，限时免费领！"
BODY = "这是最好的选择，加微信马上了解，独家渠道内部消息。"


class TestLoadWordlist(unittest.TestCase):
    def test_builtin_load(self):
        wl = cc.load_wordlist()
        self.assertIn("最", wl)
        self.assertEqual(wl["最"]["category"], "ad_law")
        self.assertTrue(wl["最"]["replacement"])
        self.assertGreater(len(wl), 30)

    def test_merge_custom_csv_dedup_override(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8") as tf:
            tf.write(CUSTOM_CSV)
            path = tf.name
        try:
            wl = cc.load_wordlist(path)
            self.assertIn("最好用", wl)                       # 新增
            self.assertEqual(wl["最"]["replacement"], ["特别"])  # 覆盖
            self.assertEqual(len([w for w in wl if w == "最"]), 1)  # 去重
        finally:
            os.unlink(path)

    def test_whitelist_excluded_from_active(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8") as tf:
            tf.write(CUSTOM_CSV)
            path = tf.name
        try:
            wl = cc.load_wordlist(path)
            active = {w for w, _ in cc.active_words(wl)}
            self.assertNotIn("独家", active)
            self.assertIn("最好用", active)
        finally:
            os.unlink(path)


class TestScan(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8") as tf:
            tf.write(CUSTOM_CSV)
            self.path = tf.name
        self.wl = cc.load_wordlist(self.path)

    def tearDown(self):
        os.unlink(self.path)

    def test_scan_finds_title_and_body_hits_with_position(self):
        hits = cc.scan(TITLE, BODY, self.wl)
        words = {h["word"] for h in hits}
        self.assertIn("全网第一", words)
        self.assertIn("限时免费", words)
        self.assertIn("加微信", words)
        hit = [h for h in hits if h["word"] == "全网第一"][0]
        self.assertEqual(hit["field"], "title")
        self.assertEqual(hit["start"], 0)
        self.assertEqual(hit["end"], len("全网第一"))
        self.assertTrue(hit["context"])

    def test_whitelist_word_not_hit(self):
        hits = cc.scan(TITLE, BODY, self.wl)
        self.assertNotIn("独家", {h["word"] for h in hits})

    def test_scan_custom_word_from_merged_csv(self):
        hits = cc.scan("这个真的最好用了", "", self.wl)
        self.assertIn("最好用", {h["word"] for h in hits})


class TestHighlight(unittest.TestCase):
    def test_highlight_marks_hits(self):
        wl = cc.load_wordlist()
        hits = cc.scan("限时免费福利", "", wl)
        hl = cc.highlight("限时免费福利", hits, "title")
        self.assertIn("【⚠限时免费⚠】", hl)


class TestPolish(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8") as tf:
            tf.write(CUSTOM_CSV)
            self.path = tf.name
        self.wl = cc.load_wordlist(self.path)

    def tearDown(self):
        os.unlink(self.path)

    def test_polish_replaces_and_reports_unresolved(self):
        pt, pb, unresolved = cc.polish(TITLE, BODY, self.wl)
        self.assertIn("限时福利", pt)
        self.assertIn("特别", pb)
        self.assertIn("加微信", {h["word"] for h in unresolved})  # 无替换建议
        self.assertNotIn("限时免费", pt)

    def test_polish_clean_text_unchanged(self):
        pt, pb, unresolved = cc.polish("普通标题", "普通正文", self.wl)
        self.assertEqual((pt, pb), ("普通标题", "普通正文"))
        self.assertEqual(unresolved, [])


class TestReport(unittest.TestCase):
    def test_report_files_and_content(self):
        wl = cc.load_wordlist()
        hits = cc.scan(TITLE, BODY, wl)
        pt, pb, unresolved = cc.polish(TITLE, BODY, wl)
        with tempfile.TemporaryDirectory() as rd:
            jp, mp = cc.generate_report(TITLE, BODY, hits, pt, pb, unresolved,
                                        report_dir=rd, wordlist=wl)
            self.assertTrue(os.path.isfile(jp))
            self.assertTrue(os.path.isfile(mp))
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["total_hits"], len(hits))
            self.assertEqual(data["after"]["title"], pt)
            self.assertTrue(all("position" in h for h in data["hits"]))
            md = open(mp, encoding="utf-8").read()
            self.assertIn("合规自检报告", md)
            self.assertIn("【⚠", md)


class TestPrePublishCheck(unittest.TestCase):
    def test_clean_text_no_report_no_block(self):
        res = cc.run_pre_publish_check("普通标题", "普通正文", verbose=False)
        self.assertEqual(res["hits"], [])
        self.assertIsNone(res["report"])
        self.assertFalse(res["blocked"])

    def test_hits_with_unresolved_and_strict_block(self):
        res = cc.run_pre_publish_check(TITLE, BODY, auto_polish=True,
                                       strict=False, verbose=False)
        self.assertTrue(res["hits"])
        self.assertTrue(res["unresolved"])           # 加微信无替换建议
        self.assertFalse(res["blocked"])
        self.assertIn("限时福利", res["title"])      # 已润色
        self.assertIsNotNone(res["report"])

        res2 = cc.run_pre_publish_check(TITLE, BODY, auto_polish=True,
                                        strict=True, verbose=False)
        self.assertTrue(res2["blocked"])             # strict 阻断

    def test_no_polish_mode_marks_all_unresolved(self):
        res = cc.run_pre_publish_check(TITLE, BODY, auto_polish=False,
                                       strict=True, verbose=False)
        self.assertEqual(res["title"], TITLE)        # 未润色保持原文
        self.assertTrue(res["blocked"])


if __name__ == "__main__":
    unittest.main()
