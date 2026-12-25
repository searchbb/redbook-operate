#!/usr/bin/env python3
"""
小红书创作者后台 Cookie 认证模块

复用 set_cookies_and_publish.py 的 Cookie 结构，
提供 Cookie 头构建、配置加载、失效检测等功能。
"""
import json
import os

# Cookie 文件路径：优先环境变量 XHS_COOKIE_FILE，否则默认 scripts/cookies.json
COOKIE_FILE = os.environ.get(
    "XHS_COOKIE_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookies.json"),
)

REQUIRED_COOKIE_FIELDS = [
    "access-token-creator.xiaohongshu.com",
    "web_session",
    "x-user-id-creator.xiaohongshu.com",
]


class CookieExpiredError(Exception):
    """Cookie 已失效"""


class CookieConfigError(Exception):
    """Cookie 配置缺失或格式错误"""


def load_cookies(cookie_file=None):
    """从 JSON 文件加载 Cookie 列表

    Args:
        cookie_file: Cookie 配置文件路径，默认为 scripts/cookies.json

    Returns:
        list[dict]: Cookie 列表，每项含 name/value/domain/path

    Raises:
        CookieConfigError: 文件不存在或格式错误
    """
    path = cookie_file or COOKIE_FILE
    if not os.path.exists(path):
        raise CookieConfigError(
            f"Cookie 配置文件不存在: {path}\n"
            "请先在小红书创作者后台手动登录，"
            "将 Cookie 导出为 JSON 文件（格式参考 set_cookies_and_publish.py 中的 COOKIES 列表）"
        )
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list) or len(data) == 0:
        raise CookieConfigError(
            f"Cookie 配置格式错误: 期望非空列表，实际 {type(data).__name__}"
        )
    for item in data:
        if not isinstance(item, dict):
            raise CookieConfigError(
                f"Cookie 项格式错误: 期望字典，实际 {type(item).__name__}"
            )
        if "name" not in item or "value" not in item:
            raise CookieConfigError(
                "Cookie 项缺少必需字段 name/value"
            )
    return data


def build_cookie_header(cookies):
    """将 Cookie 列表转为 HTTP Cookie 头字符串

    Args:
        cookies: list[dict]，每项含 name/value

    Returns:
        str: 格式 "name1=value1; name2=value2; ..."
    """
    return "; ".join(f"{c['name']}={c['value']}" for c in cookies)


def validate_required_cookies(cookies):
    """检查必需的 Cookie 字段是否齐全

    Args:
        cookies: list[dict]

    Returns:
        list[str]: 缺失的字段名列表（空列表表示全部齐全）
    """
    existing_names = {c["name"] for c in cookies}
    return [f for f in REQUIRED_COOKIE_FIELDS if f not in existing_names]


def check_cookie_valid(response_status, response_body=None):
    """根据 API 响应判断 Cookie 是否失效

    Args:
        response_status: HTTP 状态码
        response_body: 响应体（可选，用于进一步判断）

    Raises:
        CookieExpiredError: Cookie 已失效（401/403 或响应体含未登录标记）
    """
    if response_status in (401, 403):
        raise CookieExpiredError(
            f"Cookie 已失效（HTTP {response_status}），请重新登录小红书创作者后台获取新 Cookie"
        )
    if response_body:
        try:
            body_str = response_body if isinstance(response_body, str) else response_body.decode("utf-8")
            body_json = json.loads(body_str)
            code = body_json.get("code")
            if code in (-1, 401, 403):
                raise CookieExpiredError(
                    f"Cookie 已失效（响应码 {code}），请重新登录小红书创作者后台获取新 Cookie"
                )
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
