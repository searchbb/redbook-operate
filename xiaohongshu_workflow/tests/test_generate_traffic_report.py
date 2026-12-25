#!/usr/bin/env python3
"""generate_traffic_report 模块测试"""
import json
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
from generate_traffic_report import (
    format_number,
    extract_overview_stats,
    extract_fans_portrait,
    generate_markdown_report,
    load_traffic_data,
    save_report,
)


class TestFormatNumber:
    def test_none(self):
        assert format_number(None) == "—"

    def test_small_number(self):
        assert format_number(42) == "42"

    def test_thousands(self):
        assert format_number(12345) == "1.23万"

    def test_millions(self):
        assert format_number(1000000) == "100.00万"

    def test_hundred_million(self):
        assert format_number(200000000) == "2.00亿"

    def test_float(self):
        assert format_number(3.14) == "3.14"

    def test_string_input(self):
        assert format_number("abc") == "abc"

    def test_int_as_float(self):
        assert format_number(100.0) == "100"


class TestExtractOverviewStats:
    def test_with_data(self):
        data = {"exposure": 10000, "read": 5000, "like": 100, "comment": 20}
        stats = extract_overview_stats(data)
        assert len(stats) == 4
        names = [s["name"] for s in stats]
        assert "曝光量" in names
        assert "阅读量" in names

    def test_empty_data(self):
        assert extract_overview_stats({}) == []

    def test_none_data(self):
        assert extract_overview_stats(None) == []

    def test_non_dict(self):
        assert extract_overview_stats([1, 2]) == []


class TestExtractFansPortrait:
    def test_full_data(self):
        data = {
            "creator_type": "美妆博主",
            "interests": [{"name": "护肤", "value": 30}, {"name": "穿搭", "value": 20}],
            "age_dist": [{"range": "18-24", "percent": 40}],
            "gender_dist": [{"gender": "女", "percent": 80}],
        }
        result = extract_fans_portrait(data)
        assert result["creator_type"] == "美妆博主"
        assert len(result["interests"]) == 2
        assert result["interests"][0]["name"] == "护肤"
        assert len(result["age_dist"]) == 1
        assert len(result["gender_dist"]) == 1

    def test_empty_data(self):
        result = extract_fans_portrait({})
        assert result["creator_type"] == "—"
        assert result["interests"] == []

    def test_none_data(self):
        result = extract_fans_portrait(None)
        assert result["creator_type"] == "—"

    def test_alternative_keys(self):
        data = {"tags": [{"tag": "健身", "count": 10}]}
        result = extract_fans_portrait(data)
        assert len(result["interests"]) == 1
        assert result["interests"][0]["name"] == "健身"


class TestGenerateMarkdownReport:
    def test_empty_data(self):
        report = generate_markdown_report({})
        assert "流量数据报告" in report
        assert "采集状态" in report

    def test_with_overview(self):
        traffic_data = {
            "overview": {"success": True, "data": {"exposure": 10000, "read": 5000}},
        }
        report = generate_markdown_report(traffic_data)
        assert "流量概览" in report
        assert "1.00万" in report

    def test_with_fans_interest(self):
        traffic_data = {
            "fans_interest": {
                "success": True,
                "data": {"interests": [{"name": "护肤", "value": 30}]},
            },
        }
        report = generate_markdown_report(traffic_data)
        assert "用户偏好" in report
        assert "护肤" in report

    def test_with_fans_portrait(self):
        traffic_data = {
            "fans_portrait": {
                "success": True,
                "data": {"creator_type": "美食博主", "age_dist": [{"range": "25-34", "percent": 50}]},
            },
        }
        report = generate_markdown_report(traffic_data)
        assert "创作者类型" in report
        assert "美食博主" in report
        assert "年龄分布" in report

    def test_with_note_stats(self):
        traffic_data = {
            "note_stats": {
                "success": True,
                "data": [{"title": "测试笔记", "exposure": 1000, "read": 500, "like": 10, "comment": 2}],
            },
        }
        report = generate_markdown_report(traffic_data)
        assert "笔记数据" in report
        assert "测试笔记" in report

    def test_failed_endpoints_in_status(self):
        traffic_data = {
            "overview": {"success": False, "error": "网络错误"},
        }
        report = generate_markdown_report(traffic_data)
        assert "❌ 失败" in report
        assert "网络错误" in report

    def test_custom_generated_at(self):
        report = generate_markdown_report({}, generated_at="2026-01-01 00:00:00")
        assert "2026-01-01 00:00:00" in report

    def test_full_report_all_sections(self):
        traffic_data = {
            "overview": {"success": True, "data": {"exposure": 100}},
            "note_stats": {"success": True, "data": []},
            "fans_portrait": {"success": True, "data": {"creator_type": "科技"}},
            "fans_interest": {"success": True, "data": {"interests": [{"name": "数码", "value": 50}]}},
        }
        report = generate_markdown_report(traffic_data)
        assert "流量概览" in report
        assert "用户偏好" in report
        assert "创作者类型" in report


class TestLoadAndSave:
    def test_load_valid(self, tmp_path):
        data = {"key": "value"}
        f = tmp_path / "data.json"
        f.write_text(json.dumps(data), encoding="utf-8")
        loaded = load_traffic_data(str(f))
        assert loaded == data

    def test_load_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_traffic_data("/nonexistent/file.json")

    def test_save_creates_dir(self, tmp_path):
        path = str(tmp_path / "sub" / "report.md")
        save_report("# Test", path)
        assert os.path.exists(path)

    def test_save_bare_filename_no_crash(self, tmp_path):
        """output_path 为裸文件名（无目录前缀）时不崩溃"""
        os.chdir(str(tmp_path))
        save_report("# Test", "report.md")
        assert os.path.exists("report.md")

    def test_save_content(self, tmp_path):
        path = str(tmp_path / "report.md")
        save_report("# Test Report", path)
        with open(path, "r", encoding="utf-8") as f:
            assert f.read() == "# Test Report"
