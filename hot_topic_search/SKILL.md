---
name: hot_topic_search
version: 1.0.0
description: |
  搜索今日热点话题（百度热搜、微博热搜、头条热榜等），从中选择适合内容创作的选题，
  并搜索热点相关公开图片下载到本地。作为 xiaohongshu_workflow 等发布技能的前置选材步骤。
  Use when：用户需要找内容创作的选题，或为指定热点准备公开图片配图；
  触发词：热点、热搜、热榜、最近热门、今天有什么热点、找选题、发点什么好、有什么热门话题；
  入口场景：入口1 —— 主动调用/批量调用（作为 xiaohongshu_workflow 第 0 步前置步骤）。
tags: [hot-topic, image-search, content-creation, xiaohongshu]
tools:
  - fetch_webpage
  - code
  - bash
metadata:
  license: MIT
  keywords: [热点话题, 热搜榜, 图片素材, 选题]
---

# 热点话题搜索与图片素材技能（v1.0.0）

> 一句话定位：搜索互联网热门话题、筛选适合内容创作的选题，并为选中话题搜索下载公开图片素材。
> 本技能是 `xiaohongshu_workflow` 等发布技能的前置选材步骤。

---

## 一、安全硬约束（必须遵守）

1. **工具边界**：只使用 frontmatter `tools` 中声明的工具（`fetch_webpage`、`code`、`bash`）；未声明工具 → 明确拒绝并说明原因。
2. **图片来源与版权**：本技能从网络公开渠道（Bing/百度图片、新闻网站配图）下载图片。下载的图片可能受版权保护，用于商业发布前需确认授权；优先选择新闻报道配图、官方图片。
3. **下游发布合规风险**：本技能是 `xiaohongshu_workflow` 自动发布的前置步骤。自动发布到真实小红书账号可能违反平台用户协议，存在限流、降权、封号风险，建议先用测试账号验证（详见 `xiaohongshu_workflow/SKILL.md` 的风险说明，含 CDP `--remote-debugging-port=9222` 安全边界：该端口会使已登录浏览器对本机任意进程完全暴露，仅限隔离测试环境使用）。
4. **请求频率**：搜索请求请保持合理频率，避免对搜索引擎/新闻站点造成异常流量。
5. **不编造数据**：搜索不到的图片/话题不得凭空编造；未知项在产出中显式标注「待确认」。

## 二、前置检查门（自愈 → 重试 → STOP）

| # | 检查项 | 判定方式 | 通过标准 | 失败动作 |
|---|--------|---------|---------|---------|
| 1 | 环境就绪 | `python -c "from PIL import Image"`（Windows 用 `python`，Linux/macOS 可用 `python3`） | Pillow 已安装 | **自愈**：`pip install Pillow` → 复验一次；仍失败 → 报告「前置检查未通过」并结束 |
| 2 | 任务上下文 | 读取用户请求/当前会话 | 明确是「找题选材」还是「指定话题配图」 | 缺失 → 询问用户 |
| 3 | 输入材料 | 检查关键词来源（用户给出/搜索可得） | 存在且可构造搜索词 | 缺失 → 询问用户，不凭空生成 |
| 4 | 瞬时失败（网络/限流/403） | — | — | **重试** ≤3 次（退避 1s/2s/4s）后仍未果 → 按 §4.5 故障决策表处理 |

## 三、技能定义与场景路由

### 3.1 职责边界

| 行为 | 态度 |
|------|------|
| 搜索热点话题并呈现 Top 列表 | ✅ 可以做 |
| 筛选评估选题（热度/相关性/时效性/延展性） | ✅ 可以做 |
| 搜索热点相关公开图片并下载验证 | ✅ 可以做 |
| 将图片保存到共享目录供下游发布使用 | ✅ 可以做 |
| 实际发布笔记（xiaohongshu_workflow 职责） | ❌ 不做，交付给下游 |
| 用 AI 生图替代网络公开图片（用户明确要求网络图） | ❌ 禁止 |
| 绕过白名单调用未授权工具 | ❌ 禁止 |

### 3.2 场景路由

| 触发 | 场景 | 路径 |
|------|------|------|
| 用户要求「找热点/选题/有什么热门话题」 | **场景 A：热点搜索与选题** | A1 → A2 → A3 → 收尾 |
| 用户选定话题后要求配图，或 xiaohongshu_workflow 前置调用 | **场景 B：图片素材搜索** | B1 → B2 → B3 → 收尾 |

> 场景分流规则：场景 A 与场景 B 可串联（先选话题再配图），也可独立使用；配图已完成时直接交付目录，不做重复搜索。

## 四、执行规范

### 4.1 流程骨架（统一）

- 场景 A：⓪ 上下文 → A1 搜索热点 → A2 呈现与筛选 → A3 选题评估 → 收尾（§六）
- 场景 B：⓪ 上下文 → B1 生成关键词 → B2 策略A/策略B 搜图 → B3 策略C 兜底 + 验证 → 收尾（§六）
- ⚠️ **启动即读 `references/runbook.md`**——每步具体命令照抄执行，不现场查 `--help`。

### 4.2 搜索热点话题

**方式一：百度热搜榜（推荐，最全）**

用 `fetch_webpage` 抓取 `https://top.baidu.com/board?tab=realtime`。

百度热搜榜会返回实时热搜列表，每个条目包含：
- **排名**（1-50）
- **标题**（热点关键词/事件）
- **热度**（搜索指数，如 "500万"）
- **摘要**（简短介绍）
- **分类标签**（如「社会」「体育」「娱乐」）

> **上次成功实践**：该 URL 返回 JSON 格式的热搜数据，直接从结构化数据提取标题和热度。

**方式二：tophub.today（多平台聚合）**

用 `fetch_webpage` 抓取 `https://tophub.today/`。聚合了百度、微博、知乎、头条等多个平台的热榜，适合跨平台对比同一话题的热度。

**方式三：微博热搜**

用 `fetch_webpage` 抓取 `https://weibo.com/ajax/side/hotSearch`。返回微博实时热搜的 JSON 数据，包含话题名、热度值等。

> **防重复**：呈现前先检查是否已向用户展示过同一批热搜，重复触发场景时只追加说明。

### 4.3 呈现与筛选

**展示格式**：

```
📊 百度实时热搜 Top 20

排名 | 热度 | 标题
─────┼──────┼─────────────────────────
  1  │  🔥  │ [标题]（热度值）
  2  │  🔥  │ [标题]（热度值）
...
```

**筛选建议**：优先推荐以下类别：
- **体育赛事**（大型比赛、冠军、破纪录）
- **娱乐八卦**（明星、综艺、影视热播）
- **生活趣事**（宠物、美食、旅行）
- **科技数码**（新品发布、黑科技）
- **社会正能量**（感人故事、英雄事迹）

**排除**：政治敏感、争议话题、不适合内容创作的负面消息。

**选题评估四维度**：

1. **话题热度**：排名靠前、热度值高 → 流量大
2. **话题相关性**：是否适合平台调性（如小红书适合生活、时尚、美食）
3. **话题时效性**：新鲜热度 vs. 老话题
4. **话题延展性**：能否写出有信息增量的内容

### 4.4 搜索热点相关图片

> **用户优先要求**：发布小红书时，图片优先使用**网络上公开搜索到的与热点相关图片**，而非自己生成的图片。
>
> **核心策略**：新闻文章配图 > Bing 图片搜索 > 行业垂直网站兜底。新闻文章配图与热点相关性最高，应作为主要图片来源；Bing 图片搜索作为补充。

**图片保存目录**：

```
用户主目录下 `image/`（即 `~/image`；可用环境变量 `XHS_IMG_DIR` 覆盖，Windows/macOS/Linux 通用，目录不存在时自动创建）
```

**⚡ 快速搜索流程（推荐，一步到位）**

> **优化脚本**：`scripts/search_images_fast.py`
>
> 用 `code` 工具或 `bash` 直接运行，搜索+下载+验证一步完成，无需手动分步执行：
>
> ```bash
> python scripts/search_images_fast.py "热点话题关键词" --count 4
> # 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
> ```
>
> **核心优化点**（相比串行流程提速 3-5 倍）：

| 优化项 | 原流程 | 优化后 | 预估节省 |
|--------|--------|--------|----------|
| **HTML实体解码** | 正则直接匹配，Bing的 `"` 编码导致返回0结果 | 先 `html.replace('"', '"')` 解码再正则提取 | 避免3-5次失败重试 |
| **并行搜索** | 6组关键词串行请求，每组0.5s间隔 | 2-3组关键词用 `ThreadPoolExecutor` 并行请求 | 节省50-70%搜索时间 |
| **并行下载** | 逐张串行下载验证 | 8线程并行下载验证 | 节省60-80%下载时间 |
| **提前终止** | 搜索所有关键词后才下载 | 收集到足够URL立即停止，下载够数即终止 | 避免冗余请求 |
| **精简关键词** | 6组宽泛关键词 | 2-3组精准关键词 | 减少HTTP请求 |

#### B1：生成搜索关键词变体

根据用户选中的热点话题标题，生成 **2-3 个** 搜索关键词变体（精简策略，配合并行搜索足够覆盖）：

- 原始话题关键词（必选）
- 话题核心实体组合（取前2-3个有意义的词）
- 话题关键词的英文变体（仅当话题含英文/数字时添加）

> ⚠️ **关键修复**：Bing 图片搜索的 HTML 中，`"` 被编码为 `"`。提取 `murl` 字段前**必须先做 HTML 实体解码**，否则正则 `"murl":"(https?://[^"]+)"` 会匹配 0 个结果。这是原流程中最常见的失败原因。

#### B2-策略A：新闻文章配图提取（主要来源，最相关）

**原理**：热点话题通常有多篇新闻报道，报道正文中的配图与话题相关性最高。

1. **搜索新闻文章 URL**：用 `code` 工具执行 Python，通过 Bing 搜索找到新闻文章链接
   - 搜索 URL：`https://www.bing.com/search?q={URL编码的话题关键词}&count=10`
   - 从搜索结果 HTML 中提取新闻网站的文章 URL
   - 优先选择以下新闻域名：`autohome.com.cn`, `qq.com`, `163.com`, `sohu.com`, `sina.com.cn`, `ifeng.com`, `toutiao.com`, `gasgoo.com`, `thepaper.cn`, `36kr.com`, `huxiu.com`, `eastmoney.com` 等

2. **抓取文章并提取配图**：逐篇 fetch 文章 HTML，从中提取 `<img>` 标签的 `src`、`data-src`、`srcset` 属性中的图片 URL
   - **过滤 UI 元素**：排除含 `icon|logo|avatar|favicon|pixel|blank|loading|placeholder|ad_|banner|sprite|qrcode|topbar|button|arrow|close|share|comment|like|follow|default` 的 URL
   - **保留内容图片**：URL 中含 `.jpg|.jpeg|.png|.webp|/image|/upload|/pic|/photo` 的图片

3. **下载并验证**：下载图片到本地，验证文件大小 ≥ 15KB（排除小图标），用 PIL 检查分辨率 ≥ 400×300

#### B2-策略B：Bing 图片搜索（补充来源）

用 `code` 工具执行 Python，对每个关键词变体搜索 Bing 图片并下载。

> **⚠️ 关键修复（2026-07-29 验证）**：Bing 图片搜索返回的 HTML 中，JSON 字段的 `"` 被编码为 `"`。**必须先解码 HTML 实体，再用正则提取 `murl`**，否则会返回 0 个结果。这是原流程中最严重的 bug。

```python
import urllib.parse, urllib.request, re, os, ssl
from concurrent.futures import ThreadPoolExecutor, as_completed

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.bing.com/',
}

# 1. 搜索 Bing 图片，提取 murl（原图 URL）
encoded_q = urllib.parse.quote(query)
url = f"https://www.bing.com/images/search?q={encoded_q}&form=HDRSC2&first=1"
req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

# ★ 关键修复：先解码 HTML 实体，再正则提取 murl
html_decoded = html.replace('"', '"').replace('&', '&').replace(''', "'")
murl_pattern = r'"murl":"(https?://[^"]+)"'
image_urls = re.findall(murl_pattern, html_decoded)

# 2. 并行下载图片（跳过 icon/logo/avatar 等 UI 元素）
def download_one(img_url, save_path):
    if any(skip in img_url.lower() for skip in ['icon','logo','avatar','favicon','pixel','blank','gif']):
        return None
    try:
        req = urllib.request.Request(img_url, headers={**headers, 'Accept': 'image/*,*/*'})
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data = resp.read()
        if len(data) < 15000:  # 跳过小于 15KB 的图片
            return None
        with open(save_path, 'wb') as f:
            f.write(data)
        return save_path
    except:
        return None

# 并行下载（8线程），够 4 张即停止
downloaded = []
with ThreadPoolExecutor(max_workers=8) as executor:
    futures = {executor.submit(download_one, u, f'{IMG_DIR}/photo_{i+1}.jpg'): u
               for i, u in enumerate(image_urls[:20])}
    for f in as_completed(futures):
        result = f.result()
        if result:
            downloaded.append(result)
            if len(downloaded) >= 4:
                break
```

#### B3-策略C：行业垂直网站兜底

当策略 A 和 B 返回的图片不足或相关性差时，根据热点所属行业类别，直接访问垂直新闻网站搜索文章配图。详见演进经验 `evolution/instructions.md#ev_a67d2d93`。

#### B3-验证与清理

```python
from PIL import Image

# 验证所有下载的图片
for f in os.listdir(img_dir):
    filepath = os.path.join(img_dir, f)
    try:
        img = Image.open(filepath)
        w, h = img.size
        size_kb = os.path.getsize(filepath) // 1024
        # 保留：宽度≥400 且 高度≥300 且 大小≥15KB
        if w < 400 or h < 300 or size_kb < 15:
            os.remove(filepath)  # 删除不合格图片
    except:
        os.remove(filepath)  # 删除损坏文件
```

**图片筛选标准**：

- **清晰度**：分辨率不低于 400×300，文件大小不低于 15KB
- **相关性**：优先新闻文章正文配图 > 搜索引擎图片
- **版权友好**：优先选择新闻报道配图、官方图片
- **多样性**：4-8 张图片覆盖不同角度/场景
- **避免**：水印过重、二维码、低质量截图、UI 图标/Logo/头像

### 4.6 与 xiaohongshu_workflow 配合

当 `xiaohongshu_workflow` 触发时，**应当优先执行本技能**作为前置步骤：

**完整流程**：

```
第 0 步：话题选择（本技能）
  ├── 搜索百度热搜/多平台热点
  ├── 展示 Top 20 给用户
  ├── 用户选择一个热点话题
  └── 搜索该热点相关的公开图片并下载

第 1-7 步：发布（xiaohongshu_workflow）
  使用选定的话题和图片，按照发布流程完成发布
```

**图片传递**：

搜索到的图片应保存在共享目录，供发布步骤使用：

```
~/image/photo1.jpg
~/image/photo2.jpg
...
```

**内容创作要点**：

根据搜索到的话题和图片，撰写笔记内容：
- **标题**：结合热点关键词，吸引眼球（注意 ≤20 字硬约束，见 xiaohongshu_workflow）
- **正文**：分享对热点的解读/观点/评论，加上相关话题标签
- **图片**：4 张热点相关公开图片，形成视觉叙事

### 4.5 故障决策表

| 故障 | 分类 | 动作 |
|------|------|------|
| 百度热搜返回空 | Optional | 页面结构变化 → 尝试 `tophub.today` 或微博热搜作为备选 |
| Bing 图片搜索返回不相关 | Optional | 关键词太宽泛 → 生成更具体的关键词变体；优先使用策略 A（新闻文章配图） |
| 新闻文章 fetch 403/404 | Optional | 反爬或 URL 过期 → 跳过该文章尝试下一篇；或用 `code` 工具带 UA 请求；连续失败按 §二-4 重试后 STOP 报障 |
| 百度图片搜索被验证码拦截 | Required | 反爬限制 → 放弃百度图片搜索，改用策略 A + 策略 B，不绕行 |
| 图片下载失败 | Optional | URL 过期或防盗链 → 更换来源；下载时带 Referer header |
| 下载的图片是 UI 元素 | Optional | 过滤不充分 → 加强 URL 关键词过滤（icon/logo/qrcode 等），验证文件大小 ≥15KB |
| 没有合适的公开图片 | Optional | 话题太新/太冷门 → 使用策略 C（行业垂直网站兜底）；或告知用户建议换题 |
| Bing图片搜索返回0个URL | Optional | HTML 实体编码 → **先做 HTML 实体解码再正则提取**；或直接用 `scripts/search_images_fast.py` 脚本（已内置修复） |
| 图片搜索整体太慢 | Optional | 串行搜索+串行下载 → 用 `scripts/search_images_fast.py`（并行搜索+并行下载+提前终止），提速3-5倍 |
| 页面结构/接口变化 | Required | 停止硬试同一方式 → 按 runbook 排查 / 换数据源 / 报告「待确认」 |

**Bing 实体解码修复代码**（与 `scripts/search_images_fast.py` 内置修复一致）：

```python
html_decoded = html.replace("&quot;", '"').replace("&amp;", "&").replace("&#39;", "'")
```

解码后再用正则 `"murl":"(https?://[^"]+)"` 提取原图 URL。

## 五、输出格式（固定产物）

1. **热点话题列表**：按 §4.3 表格格式呈现 Top 20，标注排名/热度/标题/分类。
2. **图片素材目录**：交付下载验证后的图片路径清单（默认 `~/image/`，可用 `XHS_IMG_DIR` 覆盖），标注每张图片来源。
3. **未确认项**：缺失或无法验证的信息显式标注「待确认」，不编造。
4. **任务完成**：结构化字段必填（见 §六）。

## 六、任务收尾（必做）

业务动作完成后：输出人类可读摘要 → 提交结构化完成记录：

```json
{
  "result_text": "<一句话总结：如「已搜索热点 Top 20，用户选中「xxx」，已下载 4 张配图到 ~/image」>",
  "actions": ["搜索百度热搜", "呈现 Top 20", "搜索并下载图片"],
  "conclusion": "<结论：如「选题与配图就绪，可交付 xiaohongshu_workflow 发布」>",
  "artifacts": ["~/image/photo1.jpg", "~/image/photo2.jpg", "~/image/photo3.jpg", "~/image/photo4.jpg"],
  "topic": "<用户选中的热点话题>"
}
```

**立即结束，不继续思考或等待输入。**

## 七、参考文件清单

| 文件 | 用途 | 先读 |
|------|------|------|
| `references/runbook.md` | **执行走查表：A/B 流程逐步命令照抄 + 排查速查** | ⭐ 最先 |
| `scripts/search_images_fast.py` | 一步完成搜索+下载+验证的优化脚本（内置 HTML 实体解码修复） | B1/B2 步骤时 |
| `evolution/instructions.md#ev_a67d2d93` | 行业垂直新闻网站图片兜底流程（策略 C 详案） | B3 步骤时 |

## 八、Best Practices（演进区）

> 实践经验沉淀区。新增经验请同步更新 `evolution/constraints.md` 并追加 `evolutions.json` 条目（见 README 的演进协议）。

<!-- evolution-index-start -->
## Evolution Experiences

Use this section as an index of lessons learned from previous executions. Before applying this skill, check whether the current task matches any listed experience summary. If it matches, read the linked detail section first and use the guidance while planning and executing the task.

For narrative guidance, read the relevant `evolution/*.md#...` detail section. For reusable helper code, inspect the specific script source under `scripts/` before adapting or running it. Scripts are implementation aids, not mandatory steps.

This skill has accumulated **1** evolution experiences (1 body).

### Experience Index

| Summary | Type | Score | Detail |
|---------|------|-------|--------|
| 当Bing/百度图片搜索返回不相关结果或受限时，根据热点所属行业类别确定目标垂直新闻网站，从该网站直接获取配图作为兜底补充方案 | Instructions | 0.60 | [evolution/instructions.md#ev_a67d2d93](evolution/instructions.md#ev_a67d2d93) |

*Last updated: 2026-07-16T07:28:40+00:00*
<!-- evolution-index-end -->