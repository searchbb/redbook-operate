# xiaohongshu_workflow · 小红书发布与评论管理技能

> **AI Agent 开发实践中心** · 把 AI Agent 从论文搬进真实业务的开源实践社区
>
> 全部项目与实践入口见 **组织门户** → [gitcode.com/agent-best-practices](https://gitcode.com/agent-best-practices)

通过 Chrome DevTools Protocol (CDP) + Python websockets（Linux 环境）自动发布小红书图文笔记并管理评论。发布前自动调用 `hot_topic_search` 技能搜索热点话题供用户选择，并使用网络公开的热点相关图片作为配图。

## 目录结构

```
xiaohongshu_workflow/
├── SKILL.md                  # 核心指令：元数据 + 运行规则（模板八段式骨架）
├── README.md                 # 本文件：使用说明
├── references/
│   └── runbook.md            # 执行走查表（逐步命令照抄 + 排查速查）
├── scripts/
│   ├── run.py                # 统一入口：环境自检 + 参数化发布（内置全部防风控能力）
│   ├── anti_risk.py          # 防风控模块：随机延迟 / 会话上限 / 风控熔断 / 指纹伪装 / 原生点击
│   ├── reply_comments.py     # 回复评论完整脚本
│   ├── check_publish.py      # 发布结果检查与重试
│   ├── send_code.py / send_sms.py / send_sms_v2.py   # 验证码辅助
│   └── archive/              # 13 个历史迭代脚本归档（不推荐使用）
├── tests/                    # 单元测试（pytest）
├── constraints.json          # 防风控参数配置（上限/jitter/风控关键词）
├── evolution/                # 演进经验（constraints/instructions/troubleshooting/workflow）
├── evolutions.json           # 演进条目（结构化）
└── SKILL 引用外部技能 hot_topic_search/（发布前选材配图）
```

## 快速开始

```bash
pip install -r requirements.txt
# 1. 启动调试 Chrome（仅限隔离测试环境，9222 安全边界见 SKILL.md §一）
google-chrome --remote-debugging-port=9222 &
# 2. 环境自检（Windows 用 python，Linux/macOS 可用 python3）
python scripts/run.py check
# 3. 发布图文笔记（--topics 逗号分隔，2-4 个）
python scripts/run.py publish \
    --photos "~/image/hot_photo_1.jpg" "~/image/hot_photo_2.jpg" \
    --title "热点标题（≤20字）" --body "正文内容（不含 # 话题）" \
    --topics "话题1,话题2,话题3"
# 4. 单元测试
python -m pytest xiaohongshu_workflow/tests/
```

## 技能入口

- **场景 A：发布图文笔记** —— 用户说「发笔记/发布小红书」时触发：
  1. 第 0 步（必做）：调用 `hot_topic_search` 搜索百度/微博热搜 Top 20 → 用户选题 → 下载 4 张热点相关公开图片到 `~/image/`（环境变量 `XHS_IMG_DIR` 可覆盖）
  2. 第 1-7 步：CDP 连接发布页 → 上传图文 → 填标题（**≤20 字**）→ 写正文 → `#` 弹窗加话题 → 发布 → 验证
- **场景 B：查看与回复评论** —— 用户说「回复小红书评论/查看小红书评论」时触发：导航通知中心 → 切「评论和@」→ 提取评论 → 筛选新评论 → 逐条回复（只回复未处理过的评论）

## 防风控五项能力（必须启用）

| 能力 | 说明 |
|------|------|
| ±30% 随机延迟 | 打乱时序模式，`random_delay(base, 0.3)` |
| 会话操作上限 | 发布 ≤3 篇/会话、回复 ≤10 条/会话（`constraints.json` 可调） |
| 风控实时熔断 | DOM 检测滑块/风控提示，命中 `RISK_DETECTED` 暂停（**不破解滑块**） |
| 指纹伪装 | 覆写 UA / platform / `navigator.webdriver` 等 |
| 原生输入事件 | `Input.dispatchMouseEvent` 点击，JS `.click()` 仅作 fallback |

## 演进协议

- 产生新经验 → 在 `evolution/constraints.md` / `instructions.md` / `troubleshooting.md` / `workflow.md` 追加对应分类段落；
- 同时向 `evolutions.json` 的 `entries` 追加结构化条目（`source` 取 `user_intent`/`runtime_failure`/`self_reflection`，含 `context` + `change` + `summary`）；
- 版本同步：行为变更时提升 `SKILL.md` 的 `version` 并同步 `evolutions.json`。

## License

MIT（在 `metadata.license` 声明）。