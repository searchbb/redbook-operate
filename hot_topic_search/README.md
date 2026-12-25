# hot_topic_search · 热点话题搜索与图片素材技能

> **AI Agent 开发实践中心** · 把 AI Agent 从论文搬进真实业务的开源实践社区
>
> 全部项目与实践入口见 **组织门户** → [gitcode.com/agent-best-practices](https://gitcode.com/agent-best-practices)

搜索互联网热门话题、筛选适合内容创作的选题，并为选中话题搜索下载公开图片素材。作为 `xiaohongshu_workflow` 等发布技能的前置选材步骤。

## 目录结构

```
hot_topic_search/
├── SKILL.md                  # 核心指令：元数据 + 运行规则（前文中八段式骨架）
├── README.md                 # 本文件：使用说明
├── references/
│   └── runbook.md            # 执行走查表（逐步命令照抄 + 排查速查）
├── scripts/
│   ├── search_images_fast.py # 一步完成搜索+下载+验证的优化脚本（内置 HTML 实体解码修复）
│   └── test_search_images_fast.py
├── images/                   # 图片素材本地缓存（可选）
├── evolution/
│   ├── constraints.md        # 演进约束存稿（叙述式）
│   └── instructions.md       # 演进经验详情（策略 C 兜底流程）
├── evolutions.json           # 演进条目（结构化）
└── requirements.txt          # 依赖锁定
```

## 快速开始

```bash
pip install -r requirements.txt
python scripts/search_images_fast.py "热点话题关键词" --count 4
# 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
```

## 技能入口

- **场景 A：热点搜索与选题** —— 用户问「今天有什么热点」「找选题」时触发：
  1. `fetch_webpage` 抓取百度热搜 `https://top.baidu.com/board?tab=realtime`
  2. 按 SKILL.md §4.3 表格呈现 Top 20，标注排名/热度/标题/分类
  3. 按四维度评估选题，排除不适合类别
- **场景 B：图片素材搜索** —— 选定话题后搜索配图：
  1. 生成 2-3 个关键词变体
  2. 策略 A 新闻文章配图 → 策略 B Bing 图片搜索 → 策略 C 行业垂直网站兜底
  3. 验证（≥400×300、≥15KB）后保存到 `~/image/`（环境变量 `XHS_IMG_DIR` 可覆盖）

## 演进协议

- 产生新经验 → 在 `evolution/constraints.md` 追加一段（日期/场景/约束）；
- 同时向 `evolutions.json` 的 `entries` 追加结构化条目（`source` 取 `user_intent`/`runtime_failure`/`self_reflection`，含 `context` + `change` + `summary`）。
- 版本同步：行为变更时提升 `SKILL.md` 的 `version` 并同步 `evolutions.json`。

## License

MIT（在 `metadata.license` 声明）。