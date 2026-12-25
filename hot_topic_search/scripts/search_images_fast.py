#!/usr/bin/env python3
"""
热点图片快速搜索与下载脚本（优化版）

核心优化：
1. HTML实体解码修复 — Bing图片搜索HTML中 " 被编码为 &quot;，必须先解码再正则提取
2. 并行搜索 — 多组关键词用 ThreadPoolExecutor 并行请求，而非串行
3. 并行下载 — 多张图片同时下载，而非逐张串行
4. 提前终止 — 收集到足够URL后立即停止后续搜索
5. 精简关键词 — 2-3组精准关键词替代6组宽泛关键词
6. 一步到位 — 搜索+下载+验证在单次调用中完成

用法：
    python search_images_fast.py "热点话题关键词" [--output-dir /path/to/images] [--count 4]
    （Windows 无 python3 时统一用 python 替代 python3；Linux/macOS 亦可用 python3）

示例：
    python search_images_fast.py "拉布拉多 落水 礼让"
    python search_images_fast.py "iPhone 16 发布" --count 6
"""

import argparse
import concurrent.futures
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

# Windows GBK 控制台兼容：统一 UTF-8 输出，避免中文/emoji 乱码或 stdout 为空
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

# ===== 全局配置 =====
# 默认安全上下文：校验主机名与证书链（不降级 TLS）
SSL_CTX = ssl.create_default_context()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.bing.com/",
}

# 默认图片保存目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台）
DEFAULT_IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
DEFAULT_IMG_DIR.mkdir(parents=True, exist_ok=True)

# 跳过这些URL关键词（UI元素/图标等）
SKIP_KEYWORDS = [
    "icon", "logo", "avatar", "favicon", "pixel", "blank", "loading",
    "placeholder", "ad_", "banner", "sprite", "qrcode", "topbar", "button",
    "arrow", "close", "share", "comment", "like", "follow", "default", "emoji",
    "css", "js", "svg", "data:image", ".gif", "bing.com/th", "mm.bing.net/th",
    "facebook_sharing",
]

# 图片质量门槛
MIN_FILE_SIZE = 15000       # 15KB
MIN_WIDTH = 400
MIN_HEIGHT = 300
MAX_CANDIDATE_URLS = 30     # 最多收集30个候选URL
SEARCH_TIMEOUT = 15         # 搜索超时秒数
DOWNLOAD_TIMEOUT = 10       # 下载超时秒数


def generate_search_queries(topic: str) -> list:
    """
    根据热点话题生成2-3组精准搜索关键词。
    精简策略：原版用6组宽泛词，优化版用2-3组精准词，配合并行搜索足够覆盖。
    """
    queries = [topic]

    # 提取核心实体（取前2-3个有意义的词）
    words = topic.replace("，", " ").replace(",", " ").split()
    if len(words) >= 2:
        # 核心词组合
        core = " ".join(words[:3])
        if core != topic:
            queries.append(core)

    # 加一个英文变体（对国际话题有效，对纯中文话题也无害）
    # 只在话题含英文/数字时添加
    if any(c.isascii() and c.isalpha() for c in topic):
        queries.append(topic + " news photo")

    # 去重，最多3组
    return list(dict.fromkeys(queries))[:3]


def search_bing_images(query: str) -> list:
    """
    搜索单组关键词的Bing图片，返回候选图片URL列表。

    ⚠️ 关键修复：Bing图片搜索HTML中 " 被编码为 &quot;，
    必须先做HTML实体解码，再用正则提取 murl 字段。
    """
    try:
        encoded_q = urllib.parse.quote(query)
        url = f"https://www.bing.com/images/search?q={encoded_q}&form=HDRSC2&first=1"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=SEARCH_TIMEOUT, context=SSL_CTX) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        # ★ 核心修复：先解码HTML实体，再正则提取
        html_decoded = html.replace("&quot;", '"').replace("&amp;", "&").replace("&#39;", "'")

        # 提取 murl 字段中的原图URL
        murl_pattern = r'"murl":"(https?://[^"]+)"'
        raw_urls = re.findall(murl_pattern, html_decoded)

        # 过滤UI元素/图标
        valid_urls = []
        for img_url in raw_urls:
            img_url = img_url.replace("\\u002f", "/").replace("\\/", "/")
            img_url_lower = img_url.lower()
            if any(skip in img_url_lower for skip in SKIP_KEYWORDS):
                continue
            valid_urls.append(img_url)

        return valid_urls

    except Exception as e:
        print(f"  [搜索异常] '{query}': {e}", file=sys.stderr)
        return []


def download_and_validate(img_url: str, save_path: str) -> tuple:
    """
    下载单张图片并验证质量。返回 (success, filepath, info)。
    在ThreadPoolExecutor中并行调用。
    """
    try:
        req = urllib.request.Request(
            img_url,
            headers={**HEADERS, "Accept": "image/*,*/*", "Referer": "https://www.bing.com/"},
        )
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT, context=SSL_CTX) as resp:
            data = resp.read()

        if len(data) < MIN_FILE_SIZE:
            return (False, None, f"太小 {len(data)}B")

        img = Image.open(io.BytesIO(data))
        w, h = img.size

        if w < MIN_WIDTH or h < MIN_HEIGHT:
            return (False, None, f"分辨率不足 {w}x{h}")

        # 统一转为JPEG
        if img.mode != "RGB":
            img = img.convert("RGB")

        img.save(save_path, "JPEG", quality=90)
        size_kb = os.path.getsize(save_path) // 1024
        return (True, save_path, f"{w}x{h} {size_kb}KB")

    except ssl.SSLCertVerificationError as e:
        print(f"  [SSL告警] 证书校验失败，跳过该URL: {img_url} ({e})", file=sys.stderr)
        return (False, None, f"SSL证书校验失败: {e}"[:80])
    except urllib.error.URLError as e:
        print(f"  [下载告警] 请求失败，跳过该URL: {img_url} ({e})", file=sys.stderr)
        return (False, None, f"请求失败: {e}"[:80])
    except Exception as e:
        return (False, None, str(e)[:50])


def fast_search_and_download(
    topic: str,
    output_dir: str = DEFAULT_IMG_DIR,
    target_count: int = 4,
) -> list:
    """
    高速搜索热点图片并下载。

    流程：
    1. 生成2-3组精准关键词
    2. 并行搜索Bing图片（ThreadPoolExecutor）
    3. 去重合并URL，截取前N个候选
    4. 并行下载+验证（ThreadPoolExecutor）
    5. 返回成功下载的文件路径列表

    返回：[filepath1, filepath2, ...]
    """
    os.makedirs(output_dir, exist_ok=True)
    start_time = time.time()

    # Step 1: 生成搜索关键词
    queries = generate_search_queries(topic)
    print(f"[1/4] 生成 {len(queries)} 组搜索关键词: {queries}")

    # Step 2: 并行搜索Bing图片
    print("[2/4] 并行搜索Bing图片...")
    all_urls = []
    seen = set()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(queries)) as executor:
        future_to_query = {executor.submit(search_bing_images, q): q for q in queries}
        for future in concurrent.futures.as_completed(future_to_query):
            query = future_to_query[future]
            try:
                urls = future.result()
                new_count = 0
                for u in urls:
                    if u not in seen:
                        seen.add(u)
                        all_urls.append(u)
                        new_count += 1
                print(f"  '{query}': 新增 {new_count} 个URL（累计 {len(all_urls)}）")
            except Exception as e:
                print(f"  '{query}' 失败: {e}")

    if not all_urls:
        print("[!] 未找到任何候选图片URL")
        return []

    # 截取候选URL（不需要全部尝试）
    candidates = all_urls[:MAX_CANDIDATE_URLS]
    print(f"  共 {len(all_urls)} 个URL，取前 {len(candidates)} 个尝试下载")

    # Step 3: 并行下载+验证
    print(f"[3/4] 并行下载并验证图片（目标 {target_count} 张）...")
    downloaded = []
    photo_idx = 0

    # 预先生成所有可能的保存路径
    save_paths = [
        os.path.join(output_dir, f"hot_photo_{i + 1}.jpg")
        for i in range(min(len(candidates), target_count * 3))  # 多准备一些路径
    ]

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        future_to_url = {
            executor.submit(download_and_validate, candidates[i], save_paths[i]): candidates[i]
            for i in range(min(len(candidates), len(save_paths)))
        }
        for future in concurrent.futures.as_completed(future_to_url):
            if len(downloaded) >= target_count:
                # 已够数，取消剩余任务
                for f in future_to_url:
                    f.cancel()
                break
            url = future_to_url[future]
            try:
                success, filepath, info = future.result()
                if success:
                    photo_idx += 1
                    downloaded.append(filepath)
                    print(f"  ✅ photo_{photo_idx}: {info}")
            except Exception:
                pass

    # Step 4: 汇总
    elapsed = time.time() - start_time
    print(f"[4/4] 完成！成功下载 {len(downloaded)}/{target_count} 张图片，耗时 {elapsed:.1f}s")

    # 清理多余文件：删除本次产生的但未入选的临时文件
    downloaded_set = set(os.path.abspath(p) for p in downloaded)
    for i in range(1, len(save_paths) + 1):
        extra = os.path.join(output_dir, f"hot_photo_{i}.jpg")
        if os.path.exists(extra) and os.path.abspath(extra) not in downloaded_set:
            os.remove(extra)

    return downloaded[:target_count]


# ===== 命令行入口 =====
def main():
    parser = argparse.ArgumentParser(description="热点图片快速搜索与下载")
    parser.add_argument("topic", help="热点话题关键词，如 '拉布拉多 落水 礼让'")
    parser.add_argument("--output-dir", default=DEFAULT_IMG_DIR, help="图片保存目录")
    parser.add_argument("--count", type=int, default=4, help="目标图片数量（默认4）")
    args = parser.parse_args()

    result = fast_search_and_download(args.topic, args.output_dir, args.count)

    if result:
        print("\n下载结果：")
        for path in result:
            size_kb = os.path.getsize(path) // 1024
            print(f"  {path} ({size_kb}KB)")
    else:
        print("\n未成功下载任何图片")
        sys.exit(1)


if __name__ == "__main__":
    main()
