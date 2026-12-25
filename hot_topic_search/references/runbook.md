# 执行走查表（runbook）

> 目的：把每个步骤「要做什么 + 用哪条确切命令/脚本」固化下来，Agent **照着执行、不要现场查 `--help`**，减少歧义。

## Step 0 · 任务上下文与就绪（任何入口都做）

```bash
# 环境就绪：Pillow 可用（图片验证依赖）
# 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
python -c "from PIL import Image; print('PIL OK')" || pip install Pillow
# 确认图片保存目录（不存在会自动创建）
python -c "import os; from pathlib import Path; d=Path(os.environ.get('XHS_IMG_DIR', str(Path.home()/'image'))); d.mkdir(parents=True, exist_ok=True); print(d)"
# 查看历史/存量记录（该话题是否已搜索过/已下载过图片），防重复
ls "$(python -c "import os; from pathlib import Path; print(os.environ.get('XHS_IMG_DIR', str(Path.home()/'image')))")" 2>/dev/null | head
```

## 场景 A · 热点话题搜索与选题

### A1 · 抓取百度实时热搜（主源）

```
# 工具：fetch_webpage
fetch_webpage("https://top.baidu.com/board?tab=realtime")
# 输出：JSON 格式热搜列表（排名/标题/热度/摘要/分类）
```

### A2 · 主源失败时切换备选

```
# 备选1：tophub.today（多平台聚合）
fetch_webpage("https://tophub.today/")
# 备选2：微博热搜（JSON）
fetch_webpage("https://weibo.com/ajax/side/hotSearch")
```

### A3 · 呈现与筛选

- 按 SKILL.md §4.3 表格格式呈现 Top 20（排名 | 热度 | 标题）。
- 优先推荐：体育赛事/娱乐八卦/生活趣事/科技数码/社会正能量。
- 排除：政治敏感、争议话题、负面消息。
- 四维度评估：热度 / 相关性 / 时效性 / 延展性。

## 场景 B · 热点相关图片搜索（策略 A/B 优先，C 兜底）

### B1 · 快速通道（推荐）

```bash
python scripts/search_images_fast.py "热点话题关键词" --count 4
# 若需指定保存目录：加 --output-dir /path/to/images
# 搜索+下载+验证一步完成，内置 HTML 实体解码修复与并行加速
```

### B2 · 手动分步（脚本不满足时）

```python
# 1. 生成 2-3 个关键词变体；2. 搜索 Bing 提取 murl（须先 HTML 实体解码）
# 3. 并行下载（8线程，够4张即停）；4. 过滤 UI 元素 + 大小≥15KB
# 完整代码见 SKILL.md §4.4 策略B；策略A（新闻文章配图）与策略C（垂直网站兜底）见同节
```

### B3 · 验证与清理

```python
# PIL 校验：分辨率≥400×300 且 大小≥15KB，不合格/损坏文件删除
# 完整验证代码见 SKILL.md §4.4「验证与清理」
```

### B4 · 交付

- 输出图片绝对路径清单（默认 `~/image/photo*.jpg`，`XHS_IMG_DIR` 可覆盖）。
- 标注每张图片来源（哪个搜索源/哪个新闻站）。

## 错误排查速查

| 症状 | 动作 |
|------|------|
| 百度热搜返回空 | 页面结构变化 → 切 tophub.today / 微博热搜 |
| Bing 图片返回 0 个 URL | HTML 实体未解码 → 先 `html.replace("&quot;",'"').replace("&amp;","&").replace("&#39;","'")` 再正则提取 `"murl":` |
| 图片搜索整体太慢 | 用 `scripts/search_images_fast.py`（并行搜索+并行下载+提前终止） |
| 新闻文章 fetch 403/404 | 跳过该篇换下一篇；或 `code` 工具带 UA 请求；连续失败 → STOP 报障 |
| 百度图片被验证码拦截 | 放弃百度图片，改策略 A + 策略 B，不绕行 |
| 图片下载失败 | 防盗链/URL 过期 → 更换来源 / 带 Referer header |
| 图片是 UI 元素/过小 | 加强 URL 关键词过滤；验证大小≥15KB、分辨率≥400×300 |
| 没有合适公开图片 | 话题太新/太冷门 → 策略 C 行业垂直网站兜底；或建议换题 |