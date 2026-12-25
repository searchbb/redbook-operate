#!/usr/bin/env python3
"""
小红书创作者后台流量数据运行报告生成脚本

读取采集的 JSON 数据，格式化为 Markdown 运行报告，
包含用户偏好、创作者类型等维度的流量数据。

用法：
    python3 generate_traffic_report.py <data.json> [--output report.md]
"""
import json
import sys
import os
from datetime import datetime


def load_traffic_data(data_path):
    """加载采集的流量数据 JSON

    Args:
        data_path: JSON 文件路径

    Returns:
        dict: 流量数据

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: JSON 解析失败
    """
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"数据文件不存在: {data_path}")
    with open(data_path, "r", encoding="utf-8") as f:
        return json.load(f)


def format_number(value):
    """格式化数字显示（万/亿单位）

    Args:
        value: 数值或字符串

    Returns:
        str: 格式化后的字符串
    """
    if value is None:
        return "—"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if num >= 1e8:
        return f"{num / 1e8:.2f}亿"
    if num >= 1e4:
        return f"{num / 1e4:.2f}万"
    if num == int(num):
        return str(int(num))
    return f"{num:.2f}"


def extract_overview_stats(data):
    """从概览数据中提取统计指标

    Args:
        data: 概览接口返回数据

    Returns:
        list[dict]: 指标列表，每项含 name/value/unit
    """
    if not data or not isinstance(data, dict):
        return []
    stats = []
    field_map = {
        "exposure": ("曝光量", "次"),
        "impression": ("曝光量", "次"),
        "click": ("点击量", "次"),
        "read": ("阅读量", "次"),
        "like": ("点赞数", "个"),
        "collect": ("收藏数", "个"),
        "comment": ("评论数", "条"),
        "share": ("分享数", "次"),
        "follow": ("新增粉丝", "人"),
        "fans": ("粉丝总数", "人"),
        "follower": ("粉丝总数", "人"),
    }
    for key, (name, unit) in field_map.items():
        if key in data:
            stats.append({"name": name, "value": format_number(data[key]), "unit": unit})
    return stats


def extract_fans_portrait(data):
    """从粉丝画像数据中提取用户偏好/兴趣分布

    Args:
        data: 粉丝画像接口返回数据

    Returns:
        dict: {"interests": [...], "creator_type": str, "age_dist": [...], "gender_dist": [...]}
    """
    result = {"interests": [], "creator_type": "—", "age_dist": [], "gender_dist": []}
    if not data or not isinstance(data, dict):
        return result

    interests = data.get("interests") or data.get("tags") or data.get("preferences")
    if isinstance(interests, list):
        result["interests"] = [
            {"name": item.get("name", item.get("tag", "未知")), "value": format_number(item.get("value", item.get("count", 0)))}
            for item in interests if isinstance(item, dict)
        ]

    creator_type = data.get("creator_type") or data.get("account_type") or data.get("type_label")
    if creator_type:
        result["creator_type"] = str(creator_type)

    age_dist = data.get("age_dist") or data.get("age_distribution")
    if isinstance(age_dist, list):
        result["age_dist"] = [
            {"range": item.get("range", item.get("age", "未知")), "percent": item.get("percent", item.get("ratio", 0))}
            for item in age_dist if isinstance(item, dict)
        ]

    gender_dist = data.get("gender_dist") or data.get("gender_distribution")
    if isinstance(gender_dist, list):
        result["gender_dist"] = [
            {"gender": item.get("gender", item.get("label", "未知")), "percent": item.get("percent", item.get("ratio", 0))}
            for item in gender_dist if isinstance(item, dict)
        ]

    return result


def generate_markdown_report(traffic_data, generated_at=None):
    """生成 Markdown 运行报告

    Args:
        traffic_data: 采集结果字典（collect_traffic_data 输出格式）
        generated_at: 报告生成时间，默认当前时间

    Returns:
        str: Markdown 格式报告
    """
    if generated_at is None:
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = []
    lines.append(f"# 小红书创作者后台流量数据报告")
    lines.append("")
    lines.append(f"> 生成时间：{generated_at}")
    lines.append(f"> 数据来源：小红书创作者后台（creator.xiaohongshu.com）")
    lines.append("")
    lines.append("---")
    lines.append("")

    overview = traffic_data.get("overview", {})
    if isinstance(overview, dict) and overview.get("success"):
        stats = extract_overview_stats(overview.get("data"))
        if stats:
            lines.append("## 📊 流量概览")
            lines.append("")
            lines.append("| 指标 | 数值 | 单位 |")
            lines.append("|------|------|------|")
            for s in stats:
                lines.append(f"| {s['name']} | {s['value']} | {s['unit']} |")
            lines.append("")

    fans_interest = traffic_data.get("fans_interest", {})
    if isinstance(fans_interest, dict) and fans_interest.get("success"):
        portrait = extract_fans_portrait(fans_interest.get("data"))
        if portrait["interests"]:
            lines.append("## 👥 用户偏好")
            lines.append("")
            lines.append("| 兴趣标签 | 占比/数量 |")
            lines.append("|---------|-----------|")
            for item in portrait["interests"]:
                lines.append(f"| {item['name']} | {item['value']} |")
            lines.append("")

    fans_portrait = traffic_data.get("fans_portrait", {})
    if isinstance(fans_portrait, dict) and fans_portrait.get("success"):
        portrait = extract_fans_portrait(fans_portrait.get("data"))
        lines.append("## 🏷️ 创作者类型")
        lines.append("")
        lines.append(f"**账号类型**：{portrait['creator_type']}")
        lines.append("")
        if portrait["age_dist"]:
            lines.append("### 年龄分布")
            lines.append("")
            lines.append("| 年龄段 | 占比 |")
            lines.append("|--------|------|")
            for item in portrait["age_dist"]:
                lines.append(f"| {item['range']} | {item['percent']}% |")
            lines.append("")
        if portrait["gender_dist"]:
            lines.append("### 性别分布")
            lines.append("")
            lines.append("| 性别 | 占比 |")
            lines.append("|------|------|")
            for item in portrait["gender_dist"]:
                lines.append(f"| {item['gender']} | {item['percent']}% |")
            lines.append("")

    note_stats = traffic_data.get("note_stats", {})
    if isinstance(note_stats, dict) and note_stats.get("success"):
        notes = note_stats.get("data")
        if isinstance(notes, list) and len(notes) > 0:
            lines.append("## 📝 笔记数据")
            lines.append("")
            lines.append("| 标题 | 展现 | 阅读 | 点赞 | 评论 |")
            lines.append("|------|------|------|------|------|")
            for note in notes[:10]:
                title = note.get("title", note.get("name", "—"))
                if len(title) > 20:
                    title = title[:20] + "..."
                lines.append(
                    f"| {title} | {format_number(note.get('exposure', note.get('impression', 0)))} "
                    f"| {format_number(note.get('read', 0))} "
                    f"| {format_number(note.get('like', 0))} "
                    f"| {format_number(note.get('comment', 0))} |"
                )
            lines.append("")

    lines.append("## ⚠️ 采集状态")
    lines.append("")
    lines.append("| 接口 | 状态 | 说明 |")
    lines.append("|------|------|------|")
    endpoint_names = {
        "overview": "流量概览",
        "note_stats": "笔记数据",
        "fans_portrait": "粉丝画像",
        "fans_interest": "用户偏好",
    }
    for key, name in endpoint_names.items():
        result = traffic_data.get(key, {})
        if isinstance(result, dict):
            status = "✅ 成功" if result.get("success") else "❌ 失败"
            error = result.get("error", "") or ""
            lines.append(f"| {name} | {status} | {error} |")
        else:
            lines.append(f"| {name} | ⬜ 未采集 | — |")
    lines.append("")
    lines.append("---")
    lines.append(f"*报告由 collect_traffic_data + generate_traffic_report 自动生成*")

    return "\n".join(lines)


def save_report(report_content, output_path):
    """保存报告到文件

    Args:
        report_content: Markdown 报告内容
        output_path: 输出路径
    """
    dirname = os.path.dirname(output_path)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report_content)
    print(f"📄 报告已保存: {output_path}")


def main():
    if len(sys.argv) < 2:
        print("用法: python3 generate_traffic_report.py <data.json> [--output report.md]")
        sys.exit(1)

    data_path = sys.argv[1]
    output_path = None
    if "--output" in sys.argv:
        idx = sys.argv.index("--output")
        if idx + 1 < len(sys.argv):
            output_path = sys.argv[idx + 1]

    if output_path is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        script_dir = os.path.dirname(os.path.abspath(__file__))
        output_path = os.path.join(
            os.path.dirname(script_dir), "reports", f"traffic_report_{timestamp}.md"
        )

    print("📝 生成流量数据运行报告...\n")

    try:
        traffic_data = load_traffic_data(data_path)
    except FileNotFoundError as e:
        print(f"❌ {e}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}")
        sys.exit(1)

    report = generate_markdown_report(traffic_data)
    save_report(report, output_path)
    print(f"\n✅ 报告生成完成！")


if __name__ == "__main__":
    main()
