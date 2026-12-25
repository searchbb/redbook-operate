#!/usr/bin/env python3
"""collect_traffic_data 模块测试"""
import json
import os
import sys
import pytest
from io import BytesIO
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
from collect_traffic_data import (
    make_api_request,
    parse_api_response,
    collect_traffic_data,
    collect_note_stats_with_pagination,
    save_collected_data,
    TRAFFIC_ENDPOINTS,
)
from cookie_auth import CookieExpiredError


class TestParseApiResponse:
    def test_success_response(self):
        body = json.dumps({"code": 0, "data": {"exposure": 1000}, "msg": "ok"}).encode("utf-8")
        result = parse_api_response(body)
        assert result["success"] is True
        assert result["data"]["exposure"] == 1000

    def test_error_response(self):
        body = json.dumps({"code": -1, "data": None, "msg": "error"}).encode("utf-8")
        result = parse_api_response(body)
        assert result["success"] is False
        assert result["msg"] == "error"

    def test_string_body(self):
        body = json.dumps({"code": 0, "data": {"key": "val"}})
        result = parse_api_response(body)
        assert result["success"] is True

    def test_non_json_body(self):
        result = parse_api_response(b"not json at all")
        assert result["success"] is False
        assert result["code"] == -999

    def test_non_dict_json(self):
        result = parse_api_response(b'[1, 2, 3]')
        assert result["success"] is False
        assert result["code"] == -998


class TestMakeApiRequest:
    def _mock_response(self, status, body):
        resp = MagicMock()
        resp.status = status
        resp.read.return_value = body
        resp.__enter__ = MagicMock(return_value=resp)
        resp.__exit__ = MagicMock(return_value=False)
        return resp

    @patch("collect_traffic_data.urllib.request.urlopen")
    def test_successful_request(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_response(200, b'{"code": 0, "data": {}}')
        status, body = make_api_request("http://example.com/api", "cookie=val")
        assert status == 200
        assert json.loads(body)["code"] == 0

    @patch("collect_traffic_data.urllib.request.urlopen")
    def test_401_raises_expired(self, mock_urlopen):
        import urllib.error
        mock_urlopen.side_effect = urllib.error.HTTPError(
            "http://example.com", 401, "Unauthorized", {}, BytesIO(b'{"code": 401}')
        )
        with pytest.raises(CookieExpiredError):
            make_api_request("http://example.com/api", "cookie=val")

    @patch("collect_traffic_data.urllib.request.urlopen")
    def test_sets_cookie_header(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_response(200, b'{"code": 0}')
        make_api_request("http://example.com/api", "a1=v1; b2=v2")
        call_args = mock_urlopen.call_args[0][0]
        assert call_args.get_header("Cookie") == "a1=v1; b2=v2"


class TestCollectTrafficData:
    def _make_cookies(self):
        return [
            {"name": "access-token-creator.xiaohongshu.com", "value": "AT"},
            {"name": "web_session", "value": "sess"},
        ]

    @patch("collect_traffic_data.make_api_request")
    def test_all_success(self, mock_request):
        mock_request.side_effect = [
            (200, b'{"code": 0, "data": {"exposure": 100}}'),
            (200, b'{"code": 0, "data": []}'),
            (200, '{"code": 0, "data": {"creator_type": "meizhuang"}}'.encode("utf-8")),
            (200, b'{"code": 0, "data": {"interests": []}}'),
        ]
        results = collect_traffic_data(self._make_cookies())
        assert len(results) == len(TRAFFIC_ENDPOINTS)
        for r in results.values():
            assert r["success"] is True

    @patch("collect_traffic_data.make_api_request")
    def test_partial_failure(self, mock_request):
        mock_request.side_effect = [
            (200, b'{"code": 0, "data": {}}'),
            Exception("network error"),
            (200, b'{"code": -1, "msg": "fail"}'),
            (200, b'{"code": 0, "data": {}}'),
        ]
        results = collect_traffic_data(self._make_cookies())
        keys = list(results.keys())
        assert results[keys[0]]["success"] is True
        assert results[keys[1]]["success"] is False
        assert "network error" in results[keys[1]]["error"]
        assert results[keys[2]]["success"] is False

    @patch("collect_traffic_data.make_api_request")
    def test_cookie_expired_propagates(self, mock_request):
        mock_request.side_effect = CookieExpiredError("expired")
        with pytest.raises(CookieExpiredError):
            collect_traffic_data(self._make_cookies())


class TestSaveCollectedData:
    def test_save_and_read(self, tmp_path):
        data = {"overview": {"success": True, "data": {"exposure": 100}}}
        path = str(tmp_path / "data.json")
        save_collected_data(data, path)
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        assert loaded == data

    def test_creates_directory(self, tmp_path):
        path = str(tmp_path / "subdir" / "data.json")
        save_collected_data({}, path)
        assert os.path.exists(path)

    def test_save_bare_filename_no_crash(self, tmp_path):
        """output_path 为裸文件名（无目录前缀）时不崩溃"""
        os.chdir(str(tmp_path))
        data = {"overview": {"success": True}}
        save_collected_data(data, "data.json")
        assert os.path.exists("data.json")


class TestNoteStatsPagination:
    @patch("collect_traffic_data.make_api_request")
    def test_single_page(self, mock_request):
        mock_request.return_value = (200, b'{"code": 0, "data": [{"title": "note1"}]}')
        result = collect_note_stats_with_pagination("cookie=val", "http://example.com/api/note/list")
        assert result["success"] is True
        assert len(result["data"]) == 1
        assert result["total_pages"] == 1

    @patch("collect_traffic_data.make_api_request")
    def test_multi_page(self, mock_request):
        mock_request.side_effect = [
            (200, json.dumps({"code": 0, "data": [{"title": f"note{i}"} for i in range(20)]}).encode("utf-8")),
            (200, json.dumps({"code": 0, "data": [{"title": f"note{i}"} for i in range(5)]}).encode("utf-8")),
        ]
        result = collect_note_stats_with_pagination("cookie=val", "http://example.com/api/note/list", page_size=20)
        assert result["success"] is True
        assert len(result["data"]) == 25
        assert result["total_pages"] == 2

    @patch("collect_traffic_data.make_api_request")
    def test_max_pages_limit(self, mock_request):
        mock_request.return_value = (200, json.dumps({"code": 0, "data": [{"title": "n"}] * 20}).encode("utf-8"))
        result = collect_note_stats_with_pagination("cookie=val", "http://example.com/api/note/list", page_size=20, max_pages=3)
        assert result["success"] is True
        assert result["total_pages"] == 3

    @patch("collect_traffic_data.make_api_request")
    def test_api_error(self, mock_request):
        mock_request.return_value = (200, b'{"code": -1, "msg": "fail"}')
        result = collect_note_stats_with_pagination("cookie=val", "http://example.com/api/note/list")
        assert result["success"] is False
        assert "fail" in result["error"]

    @patch("collect_traffic_data.make_api_request")
    def test_cookie_expired_propagates(self, mock_request):
        mock_request.side_effect = CookieExpiredError("expired")
        with pytest.raises(CookieExpiredError):
            collect_note_stats_with_pagination("cookie=val", "http://example.com/api/note/list")
