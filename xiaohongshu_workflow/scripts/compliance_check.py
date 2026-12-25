#!/usr/bin/env python3
"""
合规自检模块（Issue #65）

在发布脚本研究填页之前对标题+正文做违禁词/敏感词扫描：
- 词表加载：内置 sensitive_words.csv + 外部自定义 CSV 合并去重（自定义优先）
- 扫描定位：返回命中词、所在字段、位置、上下文
- 高亮：命中词标记为 【⚠命中词⚠】
- 润色：按词表 replacement 列（| 分隔多候选）一键替换输出合规终稿
- 报告：reports/compliance_report_<timestamp>.json / .md 留痕

纯 Python 标准库实现（csv / re / json / datetime / argparse / os / sys）。

CLI:
    python3 compliance_check.py --selftest                     # 一次性自检后退出
    python3 compliance_check.py --title "..." --body "..."    # 单次检查
    python3 compliance_check.py --title "..." --body "..." --custom-csv my.csv
"""
import csv
import json
import os
import re
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILTIN_CSV = os.path.join(BASE_DIR, "sensitive_words.csv")
DEFAULT_REPORT_DIR = os.path.join(os.path.dirname(BASE_DIR), "reports")

HIGHLIGHT_LEFT = "【⚠"
HIGHLIGHT_RIGHT = "⚠】"

_CSV_COLUMNS = ("word", "category", "replacement", "whitelist")


# ---------------------------------------------------------------- 词表

def load_wordlist(custom_csv=None):
    """加载内置词表并与自定义 CSV 合并去重（自定义条目优先覆盖内置同名词）。

    返回 {word: {"category": str, "replacement": [str, ...], "whitelist": bool}}
    """
    merged = {}

    def _read(path):
        entries = {}
        if not path or not os.path.isfile(path):
            return entries
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                word = (row.get("word") or "").strip()
                if not word:
                    continue
                replacements = [
                    r.strip() for r in (row.get("replacement") or "").split("|") if r.strip()
                ]
                entries[word] = {
                    "category": (row.get("category") or "").strip(),
                    "replacement": replacements,
                    "whitelist": (row.get("whitelist") or "").strip() in ("1", "true", "True"),
                }
        return entries

    merged.update(_read(BUILTIN_CSV))
    for word, entry in _read(custom_csv).items():
        merged[word] = entry  # 自定义优先
    return merged


def active_words(wordlist):
    """返回生效（非白名单）词表项，按词长降序（长词优先匹配，避免短词截断长词）。"""
    return [
        (w, meta) for w, meta in sorted(wordlist.items(), key=lambda kv: -len(kv[0]))
        if not meta["whitelist"]
    ]


# ---------------------------------------------------------------- 扫描

def scan_text(text, wordlist, field):
    """扫描单段文本，返回命中列表。"""
    hits = []
    if not text:
        return hits
    for word, meta in active_words(wordlist):
        for m in re.finditer(re.escape(word), text, flags=re.IGNORECASE):
            start, end = m.span()
            hits.append({
                "word": word,
                "matched": text[start:end],
                "category": meta["category"],
                "field": field,
                "start": start,
                "end": end,
                "context": text[max(0, start - 10):end + 10],
            })
    hits.sort(key=lambda h: (h["field"], h["start"]))
    return hits


def scan(title, body, wordlist):
    """扫描标题+正文，返回全部命中（含位置与上下文）。"""
    return scan_text(title, wordlist, "title") + scan_text(body, wordlist, "body")


def highlight(text, hits, field=None):
    """在文本中用 【⚠命中词⚠】 标记命中位置（field 为空标记全部字段命中）。"""
    field_hits = [h for h in hits if field is None or h["field"] == field]
    if not text or not field_hits:
        return text or ""
    parts = []
    last = 0
    for h in sorted(field_hits, key=lambda x: x["start"]):
        if h["start"] < last:  # 重叠命中跳过
            continue
        parts.append(text[last:h["start"]])
        parts.append(HIGHLIGHT_LEFT + text[h["start"]:h["end"]] + HIGHLIGHT_RIGHT)
        last = h["end"]
    parts.append(text[last:])
    return "".join(parts)


# ---------------------------------------------------------------- 建议与润色

def get_suggestions(hits, wordlist):
    """对每个命中词给出建议替换词列表。"""
    suggestions = {}
    for h in hits:
        meta = wordlist.get(h["word"], {})
        reps = meta.get("replacement") or []
        if h["word"] not in suggestions:
            suggestions[h["word"]] = reps
    return suggestions


def polish_text(text, wordlist):
    """按替换映射一键润色单段文本；返回 (润色后文本, 未处理命中列表)。"""
    unresolved = []
    if not text:
        return text, unresolved
    result = text
    for word, meta in active_words(wordlist):
        reps = meta["replacement"]
        pattern = re.compile(re.escape(word), flags=re.IGNORECASE)
        if pattern.search(result):
            if reps:
                result = pattern.sub(reps[0], result)
            else:
                for m in pattern.finditer(result):
                    unresolved.append({
                        "word": word,
                        "matched": m.group(0),
                        "category": meta["category"],
                        "start": m.start(),
                        "end": m.end(),
                    })
    return result, unresolved


def polish(title, body, wordlist):
    """一键润色标题+正文，返回 (新标题, 新正文, 未处理命中列表)。"""
    new_title, u1 = polish_text(title, wordlist)
    new_body, u2 = polish_text(body, wordlist)
    for h in u1:
        h["field"] = "title"
    for h in u2:
        h["field"] = "body"
    return new_title, new_body, u1 + u2


# ---------------------------------------------------------------- 报告

def generate_report(title, body, hits, polished_title, polished_body,
                    unresolved, report_dir=None, wordlist=None):
    """生成 JSON + Markdown 自检报告，返回 (json_path, md_path)。"""
    report_dir = report_dir or DEFAULT_REPORT_DIR
    os.makedirs(report_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if wordlist is None:
        wordlist = load_wordlist()
    suggestions = get_suggestions(hits, wordlist=wordlist)
    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "total_hits": len(hits),
        "hits": [
            {
                "word": h["word"],
                "category": h["category"],
                "field": h["field"],
                "position": [h["start"], h["end"]],
                "context": h["context"],
                "suggestions": suggestions.get(h["word"], []),
            }
            for h in hits
        ],
        "unresolved": [h["word"] for h in unresolved],
        "before": {"title": title, "body": body},
        "after": {"title": polished_title, "body": polished_body},
    }
    json_path = os.path.join(report_dir, f"compliance_report_{ts}.json")
    md_path = os.path.join(report_dir, f"compliance_report_{ts}.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    lines = [
        "# 合规自检报告",
        "",
        f"- 时间：{report['timestamp']}",
        f"- 命中总数：{report['total_hits']}",
        f"- 未处理命中：{len(report['unresolved'])} "
        f"({', '.join(report['unresolved']) if report['unresolved'] else '无'})",
        "",
        "## 命中明细",
        "",
        "| 命中词 | 分类 | 字段 | 位置 | 建议 |",
        "|---|---|---|---|---|",
    ]
    for h in report["hits"]:
        sug = " / ".join(h["suggestions"]) if h["suggestions"] else "（无替换建议，请人工改写）"
        lines.append(
            f"| {h['word']} | {h['category'] or '-'} | {h['field']} "
            f"| {h['position'][0]}-{h['position'][1]} | {sug} |"
        )
    lines += ["", "## 标题对照", "",
              f"- 原始：{highlight(title, hits, 'title') if title else '（空）'}",
              f"- 润色：{polished_title or '（空）'}",
              "", "## 正文对照", "",
              "- 原始（高亮）：", "", highlight(body, hits, "body") or "（空）", "",
              "- 润色后：", "", polished_body or "（空）", ""]
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return json_path, md_path


# ---------------------------------------------------------------- 发布链路入口

def run_pre_publish_check(title, body, custom_csv=None, auto_polish=True,
                          strict=False, report_dir=None, verbose=True):
    """发布脚本填页前调用的统一入口。

    返回 dict:
        title/body        合规终稿（auto_polish=True 时为润色后文本）
        hits              全部命中列表
        unresolved        未处理命中（无替换建议的词）
        blocked           strict 模式且存在未处理命中时为 True
        report            (json_path, md_path) 或 None
    """
    wordlist = load_wordlist(custom_csv)
    hits = scan(title, body, wordlist)
    unresolved = []
    polished_title, polished_body = title, body
    if hits:
        if auto_polish:
            polished_title, polished_body, unresolved = polish(title, body, wordlist)
        else:
            unresolved = hits  # 未启用润色视为全部未处理
    blocked = bool(strict and unresolved)

    report = None
    if hits:
        report = generate_report(title, body, hits, polished_title, polished_body,
                                 unresolved, report_dir=report_dir, wordlist=wordlist)

    if verbose:
        _print_summary(title, body, hits, polished_title, polished_body,
                       unresolved, report, blocked)
    return {
        "title": polished_title,
        "body": polished_body,
        "hits": hits,
        "unresolved": unresolved,
        "blocked": blocked,
        "report": report,
    }


def _print_summary(title, body, hits, polished_title, polished_body,
                   unresolved, report, blocked):
    print("=" * 60)
    print("🛡️  发布前合规自检")
    print("=" * 60)
    if not hits:
        print("✅ 未命中违禁词，文案合规，可继续发布。")
        return
    print(f"⚠️  命中 {len(hits)} 处违禁/敏感词：")
    for h in hits:
        print(f"   - [{h['field']}] {h['word']}（{h['category'] or '未分类'}）"
              f" 位置 {h['start']}-{h['end']} 上下文: …{h['context']}…")
    print("\n🖍️  标题高亮：")
    print("   " + highlight(title, hits, "title"))
    print("\n🖍️  正文高亮：")
    print(highlight(body, hits, "body"))
    if polished_title != title or polished_body != body:
        print("\n✨ 一键润色后的合规终稿：")
        print(f"   标题: {polished_title}")
        print(f"   正文:\n{polished_body}")
    if unresolved:
        print(f"\n❗ 仍有 {len(unresolved)} 处命中未处理（无替换建议）："
              f"{', '.join(sorted({h['word'] for h in unresolved}))}")
        print("   请人工改写，或在自定义词表 CSV 的 replacement 列补充替换建议。")
    if report:
        print(f"\n📄 自检报告已留痕: {report[0]} / {report[1]}")
    if blocked:
        print("\n🚫 COMPLIANCE_STRICT=1：存在未处理命中，已阻断本次发布。")
    print("=" * 60)


# ---------------------------------------------------------------- CLI / selftest

def pre_publish_from_env(title, body):
    """发布脚本便捷入口：按环境变量读取配置执行自检。

    COMPLIANCE_CUSTOM_CSV  自定义词表 CSV 路径
    COMPLIANCE_NO_POLISH=1 关闭自动润色（命中全部视为未处理）
    COMPLIANCE_STRICT=1    存在未处理命中时阻断发布（返回 blocked=True）
    """
    return run_pre_publish_check(
        title, body,
        custom_csv=os.environ.get("COMPLIANCE_CUSTOM_CSV") or None,
        auto_polish=os.environ.get("COMPLIANCE_NO_POLISH") != "1",
        strict=os.environ.get("COMPLIANCE_STRICT") == "1",
    )


def selftest():
    """一次性自检（--selftest），全部通过返回 0。"""
    failures = []

    def check(name, cond):
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
        if not cond:
            failures.append(name)

    print("== 合规自检模块 selftest ==")

    # 1. 词表加载
    wl = load_wordlist()
    check("内置词表加载且含广告法违禁词", "最" in wl and wl["最"]["category"] == "ad_law")
    check("内置词表含替换建议", wl["最"]["replacement"][0] in ("超", "非常"))

    # 2. CSV 合并去重 + 自定义优先
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                     encoding="utf-8") as tf:
        tf.write("word,category,replacement,whitelist\n")
        tf.write("最好用,ad_law,很好用,0\n")      # 新词
        tf.write("最,ad_law,特别,0\n")              # 覆盖内置替换建议
        tf.write("独家,limit,,1\n")                 # 白名单忽略
        custom_path = tf.name
    try:
        wl2 = load_wordlist(custom_path)
        check("自定义词表合并新增词条", "最好用" in wl2)
        check("自定义词条覆盖内置同名词替换建议", wl2["最"]["replacement"] == ["特别"])
        check("白名单词条生效（不再参与扫描）",
              all(w != "独家" for w, _ in active_words(wl2)))

        # 3. 扫描定位
        title = "全网第一的神器，限时免费领！"
        body = "这是最好的选择，加微信马上了解，独家渠道内部消息。"
        hits = scan(title, body, wl2)
        words = {h["word"] for h in hits}
        check("扫描命中标题词（第一/全网第一/限时免费）",
              "全网第一" in words and "第一" in words and "限时免费" in words)
        check("扫描命中正文词（最/加微信）", "最" in words and "加微信" in words)
        check("白名单词不命中", "独家" not in words)
        title_hits = [h for h in hits if h["field"] == "title" and h["word"] == "全网第一"]
        check("命中包含准确位置", title_hits and title_hits[0]["start"] == 0)
        check("命中包含上下文", all(h["context"] for h in hits))

        # 4. 高亮
        hl = highlight(title, hits, "title")
        check("高亮标记可见", hl.startswith(HIGHLIGHT_LEFT) and HIGHLIGHT_RIGHT in hl)

        # 5. 润色
        pt, pb, unresolved = polish(title, body, wl2)
        check("润色替换生效（标题限时免费→限时福利、正文最→特别）",
              "限时福利" in pt and "特别" in pb)
        check("无替换建议词进入未处理清单", "加微信" in {h["word"] for h in unresolved})

        # 6. 报告生成
        with tempfile.TemporaryDirectory() as rd:
            jp, mp = generate_report(title, body, hits, pt, pb, unresolved, rd,
                                     wordlist=wl2)
            check("JSON 报告落盘", os.path.isfile(jp))
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
            check("报告含命中词/位置/替换结果",
                  data["total_hits"] == len(hits) and data["after"]["title"] == pt
                  and all("position" in h for h in data["hits"]))
            check("Markdown 报告落盘且含高亮",
                  os.path.isfile(mp) and HIGHLIGHT_LEFT in open(mp, encoding="utf-8").read())

        # 7. 链路入口：命中未处理提示 + strict 阻断
        res = run_pre_publish_check(title, body, custom_csv=custom_path,
                                    auto_polish=True, strict=False, verbose=False)
        check("run_pre_publish_check 返回润色终稿", res["title"] == pt)
        check("命中未处理时有未处理清单", res["unresolved"])
        res_block = run_pre_publish_check(title, body, custom_csv=custom_path,
                                          auto_polish=True, strict=True, verbose=False)
        check("strict 模式未处理命中阻断发布", res_block["blocked"] is True)
        clean = run_pre_publish_check("普通标题", "普通正文", verbose=False)
        check("合规文案不产生报告且不阻断",
              not clean["hits"] and clean["report"] is None and not clean["blocked"])
    finally:
        os.unlink(custom_path)

    print(f"\n结果: {'全部通过 ✅' if not failures else '失败项: ' + ', '.join(failures)}")
    return 0 if not failures else 1


def main():
    import argparse
    parser = argparse.ArgumentParser(description="发布前合规自检")
    parser.add_argument("--selftest", action="store_true", help="运行一次性自检后退出")
    parser.add_argument("--title", help="待检查标题")
    parser.add_argument("--body", help="待检查正文")
    parser.add_argument("--custom-csv", default=None, help="自定义词表 CSV 路径")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(selftest())
    if args.title is None and args.body is None:
        parser.error("请提供 --title/--body，或使用 --selftest")
    result = run_pre_publish_check(
        args.title or "", args.body or "",
        custom_csv=args.custom_csv or os.environ.get("COMPLIANCE_CUSTOM_CSV") or None,
        strict=os.environ.get("COMPLIANCE_STRICT") == "1",
    )
    if result["blocked"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
