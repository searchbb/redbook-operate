#!/usr/bin/env python3
"""cookie_auth 模块测试"""
import json
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
from cookie_auth import (
    load_cookies,
    build_cookie_header,
    validate_required_cookies,
    check_cookie_valid,
    CookieExpiredError,
    CookieConfigError,
    REQUIRED_COOKIE_FIELDS,
)


def _make_valid_cookies():
    return [
        {"name": "access-token-creator.xiaohongshu.com", "value": "AT-xxx", "domain": ".xiaohongshu.com", "path": "/"},
        {"name": "web_session", "value": "sess-xxx", "domain": ".xiaohongshu.com", "path": "/"},
        {"name": "x-user-id-creator.xiaohongshu.com", "value": "uid-xxx", "domain": ".xiaohongshu.com", "path": "/"},
        {"name": "a1", "value": "a1-xxx", "domain": ".xiaohongshu.com", "path": "/"},
    ]


class TestBuildCookieHeader:
    def test_single_cookie(self):
        cookies = [{"name": "a1", "value": "v1"}]
        assert build_cookie_header(cookies) == "a1=v1"

    def test_multiple_cookies(self):
        cookies = [{"name": "a1", "value": "v1"}, {"name": "b2", "value": "v2"}]
        assert build_cookie_header(cookies) == "a1=v1; b2=v2"

    def test_empty_list(self):
        assert build_cookie_header([]) == ""


class TestValidateRequiredCookies:
    def test_all_present(self):
        missing = validate_required_cookies(_make_valid_cookies())
        assert missing == []

    def test_missing_access_token(self):
        cookies = _make_valid_cookies()
        cookies = [c for c in cookies if c["name"] != "access-token-creator.xiaohongshu.com"]
        missing = validate_required_cookies(cookies)
        assert "access-token-creator.xiaohongshu.com" in missing

    def test_missing_multiple(self):
        cookies = [{"name": "a1", "value": "v1"}]
        missing = validate_required_cookies(cookies)
        assert len(missing) == len(REQUIRED_COOKIE_FIELDS)


class TestCheckCookieValid:
    def test_401_raises(self):
        with pytest.raises(CookieExpiredError, match="Cookie 已失效"):
            check_cookie_valid(401)

    def test_403_raises(self):
        with pytest.raises(CookieExpiredError, match="Cookie 已失效"):
            check_cookie_valid(403)

    def test_200_ok(self):
        check_cookie_valid(200)

    def test_body_with_login_msg_raises(self):
        body = json.dumps({"code": 401, "msg": "请重新登录"}).encode("utf-8")
        with pytest.raises(CookieExpiredError):
            check_cookie_valid(200, body)

    def test_body_without_login_msg_ok(self):
        body = json.dumps({"code": 0, "msg": "success"}).encode("utf-8")
        check_cookie_valid(200, body)

    def test_body_code_401_without_login_msg_raises(self):
        """code 为 401 但 msg 不含'登录'时也应抛出 CookieExpiredError"""
        body = json.dumps({"code": 401, "msg": "unauthorized access"}).encode("utf-8")
        with pytest.raises(CookieExpiredError):
            check_cookie_valid(200, body)

    def test_body_code_neg1_without_login_msg_raises(self):
        """code 为 -1 但 msg 不含'登录'时也应抛出 CookieExpiredError"""
        body = json.dumps({"code": -1, "msg": "token invalid"}).encode("utf-8")
        with pytest.raises(CookieExpiredError):
            check_cookie_valid(200, body)

    def test_body_code_0_ok(self):
        body = json.dumps({"code": 0, "msg": "success"}).encode("utf-8")
        check_cookie_valid(200, body)

    def test_non_json_body_ok(self):
        check_cookie_valid(200, b"not json")

    def test_none_body_ok(self):
        check_cookie_valid(200, None)


class TestLoadCookies:
    def test_valid_file(self, tmp_path):
        cookies = _make_valid_cookies()
        f = tmp_path / "cookies.json"
        f.write_text(json.dumps(cookies), encoding="utf-8")
        loaded = load_cookies(str(f))
        assert loaded == cookies

    def test_file_not_exist(self):
        with pytest.raises(CookieConfigError, match="Cookie 配置文件不存在"):
            load_cookies("/nonexistent/path/cookies.json")

    def test_empty_list_raises(self, tmp_path):
        f = tmp_path / "cookies.json"
        f.write_text("[]", encoding="utf-8")
        with pytest.raises(CookieConfigError, match="格式错误"):
            load_cookies(str(f))

    def test_missing_name_field_raises(self, tmp_path):
        f = tmp_path / "cookies.json"
        f.write_text(json.dumps([{"value": "v1"}]), encoding="utf-8")
        with pytest.raises(CookieConfigError, match="缺少必需字段"):
            load_cookies(str(f))

    def test_non_list_raises(self, tmp_path):
        f = tmp_path / "cookies.json"
        f.write_text('{"key": "value"}', encoding="utf-8")
        with pytest.raises(CookieConfigError, match="格式错误"):
            load_cookies(str(f))
