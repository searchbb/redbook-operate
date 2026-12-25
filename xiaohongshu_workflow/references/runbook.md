# 执行走查表（runbook）

> 目的：把每个步骤「要做什么 + 用哪条确切命令」固化下来，Agent **照着执行、不现场查 `--help`**，减少歧义。

## Step 0 · 上下文与就绪检查（任何入口都做）

```bash
# 1. 环境自检（依赖 + Chrome 调试端口 9222 + 登录态提示）
# 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
python scripts/run.py check --port 9222
# 失败时自愈
pip install -r requirements.txt

# 2. 确认调试 Chrome 在线（隔离测试环境）
curl http://127.0.0.1:9222/json
#   无响应 → google-chrome --remote-debugging-port=9222 重启后复验一次

# 3. 查看已下载配图（场景 A 第 0 步成果）
ls "$HOME/image" 2>/dev/null | head
```

## 场景 A · 发布图文笔记

### 第 0 步（必做）· 选材与配图 → 调 hot_topic_search

- Agent 先触发 `hot_topic_search` 技能：搜百度热搜 `https://top.baidu.com/board?tab=realtime` → 呈现 Top 20 → 用户选题 → 下载 4 张热点相关公开图片到 `~/image/`（`XHS_IMG_DIR` 可覆盖）。
- 已选好话题且配图齐全 → 直接进入第 1 步。

### 第 1-7 步 · 参数化发布（推荐：统一入口）

```bash
python scripts/run.py publish \
  --photos "~/image/hot_photo_1.jpg" "~/image/hot_photo_2.jpg" "~/image/hot_photo_3.jpg" "~/image/hot_photo_4.jpg" \
  --title "标题（len(title)<=20，超限截断后再传）" \
  --body "正文（不要写 #话题名 纯文本，话题由 --topics 走弹窗）" \
  --topics "话题1,话题2,话题3" \
  --port 9222
```

`run.py` 已内置指纹伪装 / 步骤随机延迟 / 发布上限校验 / 风控熔断 / 原生点击。命中风控返回退出码 `4`。

### 手动分步（脚本不满足时，照抄 SKILL.md 对应节）

| 步骤 | SKILL.md 节 | 要点 |
|------|-------------|------|
| 连接发布页 | §一·第1步 | 找 `publish` 标签页 → websocket → 必要时 `Page.navigate` 到发布页 |
| 切「上传图文」 | §一·第2步 | 遍历 DOM 点文本为「上传图文」的最内层元素 |
| 上传照片 | §一·第3步 | `DOM.setFileInputFiles` + `objectId` 方式；绝对路径；等 3-4s |
| 填标题 | §一·第4步 | 原生 value setter + input/change 事件；**≤20 字** |
| 写正文 | §一·第5步 | `execCommand('insertText')`；`json.dumps(ensure_ascii=False)`；不含 `#` 纯文本 |
| 加话题 | §一·第5.5步 | 末尾输 ` #`+关键词 → 等弹窗 2.5s → 评分点建议项；2-4 个，空格分隔 |
| 发布 | §一·第6步 | `<xhs-publish-btn>` 调 `_onPublish()`；备用按钮文本「发布」 |
| 验证 | §一·第7步 | URL 含 `success`/`note-manager` 即成功 |

## 场景 B · 查看与回复评论

```bash
# 登录态下导航到通知中心（CDP），切「评论和@」标签 → 提取 → 筛选 → 逐条回复
# 完整脚本：scripts/reply_comments.py
python scripts/reply_comments.py
```

### 手动分步要点（照抄 SKILL.md §二）

| 步骤 | SKILL.md 节 | 要点 |
|------|-------------|------|
| 导航通知中心 | §二·第1步 | `Page.navigate` → `https://www.xiaohongshu.com/notification`，等 7-8s |
| 切「评论和@」 | §二·第2步 | `.tab-item` 文本含「评论」→ 点击（默认是「赞和收藏」，必须切换） |
| 提取评论 | §二·第3步 | 遍历 container 取评论内容/昵称/回复状态 |
| 筛选 | §二·第4步 | 排除已回复的对话，只留未回复评论 |
| 回复 | §二·第5步 | 按 container 索引精确定位 → 点「回复」→ 输入 → 点「发送/提交」（不要误点列表中的「回复」按钮） |

## 错误排查速查

| 症状 | 动作 |
|------|------|
| `run.py check` 报依赖缺失 | `pip install -r requirements.txt` |
| Chrome 9222 无响应 | 重启调试 Chrome（隔离测试环境）→ 复验 |
| 提示风控/滑块（`RISK_DETECTED`、退出码 4） | **停止**，不绕行、不破解；等冷却后重试 |
| 标题超 20 字 | 截断/改写后再发布，否则发布失败 |
| 正文输入后没反应 | 检查是否用了 JS f-string 直接嵌文本 → 改用 `json.dumps(..., ensure_ascii=False)` |
| `#话题` 未变可跳转标签 | 别写纯文本；走 A5.5 弹窗交互 |
| 找不到发布按钮 | 先确认标题字数合规；`_onPublish()` 失败再用「发布」文本兜底 |
| 评论列表是「赞和收藏」 | 切到「评论和@」标签 |
| 评论找错/回错人 | 按 container 索引定位 + 发送按钮只匹配「发送/提交」 |
| WebSocket 超时 / CDP 无响应（`WebSocketTimeoutException`） | 标签页可能挂起：`run.py` 已内置健康探测自动切换可用标签页 + 3 次退避重试；仍失败 → 在 Chrome 手动刷新小红书标签页后重试 |
| 命令 `python3` 不存在（Windows） | Windows 无 `python3`，统一用 `python`；脚本已做 UTF-8 输出兼容 |
| 标签页 CDP 探测全部失败 | Chrome 异常或标签页集体挂起 → 重启调试 Chrome（隔离测试环境）→ 复验 |