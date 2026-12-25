#!/usr/bin/env python3
"""
小红书创作者后台流量数据采集脚本

复用 Cookie 认证机制（cookie_auth.py），直接调用创作者后台数据 API，
获取流量数据（含用户偏好、创作者类型等维度），保存为 JSON 供报告生成。

用法：
    python3 collect_traffic_data.py [--cookie-file cookies.json] [--output data.json]

配置：
    将创作者后台 Cookie 导出为 scripts/cookies.json（格式参考 set_cookies_and_publish.py）
"""
import json
import sys
import os
import time
import urllib.request
import urllib.error
from datetime import datetime

from cookie_auth import (
    load_cookies,
    build_cookie_header,
    validate_required_cookies,
    check_cookie_valid,
    CookieExpiredError,
    CookieConfigError,
)

CREATOR_API_BASE = "https://creator.xiaohongshu.com"

TRAFFIC_ENDPOINTS = {
    "overview": "/api/growth/overview",
    "note_stats": "/api/note/list",
    "fans_portrait": "/api/fans/portrait",
    "fans_interest": "/api/fans/interest",
}

NOTE_PAGE_SIZE = 20
NOTE_MAX_PAGES = 50

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://creator.xiaohongshu.com/statistics/overview",
    "Origin": "https://creator.xiaohongshu.com",
}


def make_api_request(url, cookie_header, extra_headers=None):
    """发送 API 请求并返回响应

    Args:
        url: 完整 API URL
        cookie_header: Cookie 头字符串
        extra_headers: 额外请求头

    Returns:
        tuple: (status_code, response_body_bytes)

    Raises:
        CookieExpiredError: Cookie 失效
        urllib.error.URLError: 网络错误
    """
    headers = dict(DEFAULT_HEADERS)
    headers["Cookie"] = cookie_header
    if extra_headers:
        headers.update(extra_headers)

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read()
            check_cookie_valid(resp.status, body)
            return resp.status, body
    except urllib.error.HTTPError as e:
        check_cookie_valid(e.code, e.read())
        raise


def parse_api_response(body):
    """解析创作者后台 API 响应

    Args:
        body: 响应体 bytes 或 str

    Returns:
        dict: 解析后的数据，含 success/data/code 字段
    """
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return {"success": False, "data": None, "code": -999, "msg": "响应非 JSON 格式"}
    if isinstance(data, dict):
        code = data.get("code", 0)
        api_data = data.get("data")
        return {
            "success": code == 0,
            "data": api_data,
            "code": code,
            "msg": data.get("msg", ""),
        }
    return {"success": False, "data": data, "code": -998, "msg": "响应格式异常"}


def collect_note_stats_with_pagination(cookie_header, base_url, page_size=NOTE_PAGE_SIZE, max_pages=NOTE_MAX_PAGES):
    """分页采集笔记列表数据

    当笔记数量超过单页时，自动翻页采集全部笔记。

    Args:
        cookie_header: Cookie 头字符串
        base_url: 笔记列表 API 基础 URL
        page_size: 每页条数
        max_pages: 最大翻页数（防无限循环）

    Returns:
        dict: {"success": bool, "data": list, "error": str or None, "total_pages": int}
    """
    all_notes = []
    page = 1
    total_pages = 0

    while page <= max_pages:
        separator = "&" if "?" in base_url else "?"
        url = f"{base_url}{separator}page={page}&page_size={page_size}"
        try:
            status, body = make_api_request(url, cookie_header)
        except CookieExpiredError:
            raise
        except urllib.error.URLError as e:
            return {"success": False, "data": None, "error": f"网络错误: {e.reason}", "total_pages": total_pages}
        except Exception as e:
            return {"success": False, "data": None, "error": str(e), "total_pages": total_pages}

        parsed = parse_api_response(body)
        if not parsed["success"]:
            return {
                "success": False,
                "data": None,
                "error": parsed.get("msg", "未知错误"),
                "total_pages": total_pages,
            }

        page_data = parsed["data"]
        if isinstance(page_data, list):
            all_notes.extend(page_data)
            total_pages = page
            if len(page_data) < page_size:
                break
            page += 1
            time.sleep(0.5)
        else:
            all_notes = page_data
            total_pages = 1
            break

    if page > max_pages:
        print(f"     ⚠️ 笔记数量较多，已达最大翻页上限({max_pages}页)，仅采集前 {len(all_notes) if isinstance(all_notes, list) else '部分'} 条")

    return {"success": True, "data": all_notes, "error": None, "total_pages": total_pages}


def collect_traffic_data(cookies, endpoints=None):
    """采集流量数据

    Args:
        cookies: Cookie 列表
        endpoints: 要采集的端点字典，默认使用 TRAFFIC_ENDPOINTS

    Returns:
        dict: 采集结果，每个端点一个 key，值为 {"success", "data", "error"}
    """
    cookie_header = build_cookie_header(cookies)
    targets = endpoints or TRAFFIC_ENDPOINTS
    results = {}

    for name, path in targets.items():
        url = f"{CREATOR_API_BASE}{path}"
        print(f"  📡 采集 {name}: {path}")
        try:
            if name == "note_stats":
                note_result = collect_note_stats_with_pagination(cookie_header, url)
                results[name] = {
                    "success": note_result["success"],
                    "data": note_result["data"],
                    "error": note_result["error"],
                }
                if note_result["success"]:
                    count = len(note_result["data"]) if isinstance(note_result["data"], list) else "N/A"
                    print(f"     ✅ 成功（{count} 条笔记，{note_result['total_pages']} 页）")
                else:
                    print(f"     ⚠️ 接口返回失败: {note_result['error']}")
                time.sleep(0.5)
                continue

            status, body = make_api_request(url, cookie_header)
            parsed = parse_api_response(body)
            results[name] = {
                "success": parsed["success"],
                "data": parsed["data"],
                "error": None if parsed["success"] else parsed.get("msg", "未知错误"),
            }
            if parsed["success"]:
                print(f"     ✅ 成功")
            else:
                print(f"     ⚠️ 接口返回失败: {parsed.get('msg', '')}")
        except CookieExpiredError:
            raise
        except urllib.error.URLError as e:
            results[name] = {"success": False, "data": None, "error": f"网络错误: {e.reason}"}
            print(f"     ❌ 网络错误: {e.reason}")
        except Exception as e:
            results[name] = {"success": False, "data": None, "error": str(e)}
            print(f"     ❌ 异常: {e}")
        time.sleep(0.5)

    return results


def save_collected_data(data, output_path):
    """保存采集数据为 JSON 文件

    Args:
        data: 采集结果字典
        output_path: 输出文件路径
    """
    dirname = os.path.dirname(output_path)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  💾 数据已保存: {output_path}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="小红书创作者后台流量数据采集")
    parser.add_argument("--cookie-file", default=None, help="Cookie 配置文件路径")
    parser.add_argument("--output", default=None, help="采集数据输出路径")
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    default_output = os.path.join(
        os.path.dirname(script_dir), "reports", f"traffic_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    output_path = args.output or default_output

    print("🚀 小红书创作者后台流量数据采集\n")

    try:
        cookies = load_cookies(args.cookie_file)
        print(f"✅ Cookie 加载成功（{len(cookies)} 个）")
    except CookieConfigError as e:
        print(f"❌ Cookie 配置错误: {e}")
        sys.exit(1)

    missing = validate_required_cookies(cookies)
    if missing:
        print(f"⚠️ 缺少必需 Cookie 字段: {', '.join(missing)}")
        print("  这些字段是创作者后台认证的关键，缺少可能导致接口调用失败")

    print("\n📊 开始采集流量数据...")
    try:
        results = collect_traffic_data(cookies)
    except CookieExpiredError as e:
        print(f"\n❌ {e}")
        sys.exit(2)

    save_collected_data(results, output_path)

    success_count = sum(1 for r in results.values() if r["success"])
    print(f"\n📋 采集完成: {success_count}/{len(results)} 个接口成功")
    print(f"📄 数据文件: {output_path}")
    print(f"\n💡 生成报告: python3 generate_traffic_report.py {output_path}")


if __name__ == "__main__":
    main()
