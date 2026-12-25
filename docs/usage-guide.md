# 小红书运营助手 · 分步使用指南

> 本文档面向第一次接触本项目的新用户，目标：**从零开始，完成一次完整的图文笔记自动发布**。
> 全流程：环境准备 → Skill 配置 → 热点选题 → 图文发布 → 评论查看 → FAQ。
>
> - 文档基于 2026-10 的小红书创作者中心（creator.xiaohongshu.com）页面结构撰写，若平台 UI 变更，请结合 FAQ 的排查思路调整。
> - 本文覆盖完整发布链路与评论查看/回复流程；评论逐条回复的实现细节见 SKILL.md「回复评论」章节。

---

## 目录

1. [环境准备](#一环境准备)
2. [Skill 配置](#二skill-配置)
3. [热点选题](#三热点选题)
4. [图文发布](#四图文发布)
5. [评论查看与管理入口](#五评论查看与管理入口)
6. [常见问题 FAQ](#六常见问题-faq)

---

## 一、环境准备

### 1.1 系统与软件要求

| 依赖 | 要求 | 说明 |
|------|------|------|
| 操作系统 | Ubuntu 20.04+（推荐 Linux 环境） | 历史脚本均在 Linux 验证；Windows 可参考 PowerShell 版脚本 |
| Python | 3.8+ | 运行 CDP 自动化脚本 |
| Python 库 | `websocket-client` + `websockets` | CDP 通信必需（同步脚本用前者，异步脚本用后者） |
| 图片处理库 | `PIL / Pillow` | 配图下载后的分辨率校验 |
| Chrome 浏览器 | Chrome / Chromium 115+（已验证，回归基线 120.x） | 必须以远程调试模式启动 |
| Agent 平台 | 任意支持 Skill 机制的 Agent 框架 | 本项目为通用 Skill，不绑定特定平台 |
| 小红书账号 | 已实名认证的创作者账号 | 需能登录 creator.xiaohongshu.com |

### 1.2 安装依赖

```bash
# Python 依赖
pip install websocket-client websockets
pip install Pillow   # 图片分辨率校验用（可选但推荐）
```

### 1.3 启动 Chrome 远程调试模式

自动化脚本通过 Chrome DevTools Protocol（CDP）控制浏览器，Chrome 必须开启 `9222` 远程调试端口：

```bash
# Linux
google-chrome --remote-debugging-port=9222 &
# Windows（PowerShell）
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
```

验证端口已就绪（应返回 JSON 格式的标签页列表）：

```bash
curl -s http://127.0.0.1:9222/json | head -20
```

### 1.4 登录小红书创作者中心

1. 在刚启动的 Chrome 中打开 `https://creator.xiaohongshu.com`
2. 扫码或手机号 + 验证码完成登录
3. 保持该标签页不关闭（自动化脚本会复用此会话）

> ⚠️ 登录态是全流程的前提：脚本不做登录，直接使用当前浏览器会话。若长时间未操作导致登录过期，请重新手动登录后再执行发布。

### 1.5 环境自检清单

- [ ] `python3 --version` ≥ 3.8
- [ ] `python3 -c "import websocket, websockets"` 无报错
- [ ] `curl http://127.0.0.1:9222/json` 返回标签页 JSON
- [ ] Chrome 中已登录 creator.xiaohongshu.com
- [ ] （可选）`python3 xiaohongshu_workflow/scripts/run.py check` 环境自检通过

全部通过后，进入下一步。

### 1.6 环境变量（可选配置）

| 变量 | 默认值 | 作用 |
|------|--------|------|
| `XHS_IMG_DIR` | `~/image` | 配图下载/读取目录（Skill 与脚本自动创建） |
| `XHS_PHONE` | 无 | 登录手机号（发送验证码脚本读取，缺失即报错） |
| `XHS_PASSWORD` | 无 | 登录密码（可选，部分历史脚本使用） |
| `XHS_COOKIE_FILE` | `~/cookies.json` | Cookie 文件路径（Cookie 注入脚本读取，格式见 `scripts/cookies.example.json`） |

> ⚠️ 凭据类变量（手机号/密码/Cookie）不要写进代码或提交到仓库，通过环境变量或 `.env` 提供。

---

## 二、Skill 配置

本项目包含 2 个 Skill，是通用 Skill（不绑定特定 Agent 平台），放入你所用 Agent 框架的 Skills 目录即可：

| 目录 | Skill | 职责 | 触发词示例 |
|------|-------|------|-----------|
| `hot_topic_search/` | 热点话题搜索与图片素材 | 搜热搜 → 筛选选题 → 搜索并下载 4 张配图 | 「热点」「热搜」「找选题」「发点什么好」 |
| `xiaohongshu_workflow/` | 小红书发布与评论管理 | CDP 自动发布图文笔记、查看/回复评论 | 「小红书」「发笔记」「发布小红书」「查看小红书评论」 |

### 2.1 获取并部署 Skill

```bash
git clone https://gitcode.com/agent-best-practices/redbook-operate.git
cd redbook-operate
# 将两个 Skill 目录部署到你所用 Agent 框架的 Skills 目录
#（路径因框架而异，例如 ~/.agent/skills/，以你的框架文档为准）
cp -r hot_topic_search/     <你的 Skills 目录>/
cp -r xiaohongshu_workflow/ <你的 Skills 目录>/
```

### 2.2 配图下载目录

Skill 默认将 4 张配图下载到 `~/image`（跨平台，目录不存在会自动创建），发布步骤从同一目录读取图片。如需自定义，设置环境变量 `XHS_IMG_DIR` 指向你的目录即可（见 1.6）。4 张图约占用 2-10MB，可忽略空间问题：

```bash
# 默认即可，无需手动建目录；如需自定义：
export XHS_IMG_DIR=/path/to/your/image
```

### 2.3 验证 Skill 生效

对 Agent 说：

```
今天有什么热点？
```

若 `hot_topic_search` 正常触发并返回热搜列表，说明配置成功。

---

## 三、热点选题

由 `hot_topic_search` Skill 完成，这一步是发布的**前置必做步骤**：确定写什么 + 准备 4 张配图。

### 3.1 搜索热搜

对 Agent 说「今天有什么热点」或「帮我发一篇小红书」，Skill 会抓取：

- **百度实时热搜**（推荐，最全）：`https://top.baidu.com/board?tab=realtime`
- **微博热搜**：`https://weibo.com/ajax/side/hotSearch`
- **tophub.today**（多平台聚合，适合跨平台对比）

### 3.2 选题筛选

Skill 会以表格展示 Top 20（排名 / 热度 / 标题），并按以下标准推荐：

- 优先：体育赛事、娱乐八卦、生活趣事、科技数码、社会正能量
- 排除：政治敏感、争议性、负面消息
- 评估维度：热度（流量）、平台调性匹配（小红书偏生活/时尚/美食）、时效性、内容延展性

**你需要做的是：从列表中选定 1 个话题**（例如「阿根廷世界杯决赛」）。

### 3.3 搜索并下载配图

选定话题后，Skill 按三级策略搜索图片（新闻文章配图 > Bing 图片 > 垂直新闻站兜底），并自动校验质量（分辨率 ≥ 400×300、文件 ≥ 15KB、排除 icon/logo/头像），最终下载 4 张合格配图。

快速一步到位（也可手动执行脚本）：

```bash
cd <仓库路径>/hot_topic_search
python scripts/search_images_fast.py "热点话题关键词" --count 4
# 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
```

搜索词构造技巧：

| 话题类型 | 搜索词示例 |
|---------|-----------|
| 体育赛事 | `梅西 决赛 阿根廷`（比赛名 + 运动员 + 关键瞬间） |
| 娱乐 | `周杰伦 演唱会 现场`（明星 + 事件名） |
| 社会话题 | `地震 救援 现场`（事件关键词 + 现场） |
| 数码科技 | `iPhone 16 实拍`（产品名 + 上手） |

### 3.4 本步产出检查

- [ ] 已确定 1 个热点选题（用于标题与正文）
- [ ] 本地目录中已有 **4 张**合格配图（如 `~/image/photo_1.jpg` ~ `photo_4.jpg`）

---

## 四、图文发布

由 `xiaohongshu_workflow` Skill 通过 CDP 控制已登录的 Chrome 完成。前置条件：**9222 端口的 Chrome 已启动且已登录创作者中心**、**4 张配图已就绪**。

### 4.1 触发发布

对 Agent 说「帮我发一篇小红书」。若未做过热点选题，Skill 会先回到第三章流程。

### 4.2 自动发布流程（7 步）

Skill 自动依次执行：

```
第 1 步：连接 Chrome（CDP）并定位发布页
        → 打开 https://creator.xiaohongshu.com/publish/publish
第 2 步：切换「上传图文」模式
第 3 步：上传 4 张图片（DOM.setFileInputFiles，等待预览加载）
第 4 步：填写标题（≤20 字，含标点和 emoji）
第 5 步：填写正文 + 通过 # 弹窗添加 2-4 个话题标签
第 6 步：点击发布（xhs-publish-btn 组件的 _onPublish()）
第 7 步：验证发布结果（跳转到 success / note-manager 页面即成功）
```

### 4.3 快捷方式：run.py 一键发布（推荐）

无需（或不方便）通过 Agent 对话时，可直接用仓库内置的统一入口脚本完成发布，已内置全部防风控能力：

```bash
# 环境自检（依赖 / 9222 端口 / 登录态）
python3 xiaohongshu_workflow/scripts/run.py check

# 参数化发布（照片、标题、正文、话题）
python3 xiaohongshu_workflow/scripts/run.py publish \
  --photos "~/image/photo_*.jpg" \
  --title "梅西两助攻！阿根廷又绝杀挺进决赛" \
  --body "正文内容（不含 #话题 纯文本）" \
  --topics "世界杯" "梅西" "足球"
```

> 说明：`run.py` 内部按本章 4.2 的 7 步流程执行并内置防风控（指纹伪装 / 随机延迟 / 会话上限 / 风控熔断 / 原生点击），命中风控返回退出码 4 并暂停。图片目录默认 `~/image`，可用 `XHS_IMG_DIR` 覆盖。

### 4.4 标题要求（重要）

- 标题**总字符数 ≤ 20**（含中文、英文、标点、空格、emoji）
- 合规示例：「梅西两助攻！阿根廷又绝杀挺进决赛🔥」（17 字）
- 超限示例（会导致发布失败）：「梅西两助攻+劳塔罗绝杀！🇦🇷阿根廷又双叒绝杀挺进决赛🔥」（30 字）

### 4.5 正文与话题标签要求

- 正文只写内容，**不要在正文里直接写 `#话题名` 纯文本**——纯文本无法跳转，不是正式话题标签
- 话题标签必须通过正文中输入 ` #关键词` → 弹窗选择的方式添加，插入为可跳转的 `tiptap-topic` 标签
- 建议添加 2-4 个话题，话题间用空格分隔，不要换行

### 4.6 发布结果验证

发布后约 5 秒，脚本检查页面 URL：

- 含 `success` 或 `note-manager` → ✅ 发布成功
- 否则 → 参考下方 FAQ 排查（标题超限 / 图片不合格 / 端口未启动是最常见原因）

可手动复核：打开创作者中心「笔记管理」页面查看新笔记状态（审核中/已发布）。

### 4.7 一次完整发布的验收

按本文从零走完以上步骤并看到「🎉 笔记发布成功！」，即达成了项目的验收目标：**新用户可按文档从零完成一次图文笔记自动发布**。

> 进阶：`xiaohongshu_workflow/scripts/` 下的 `run.py` 已内置防风控（指纹伪装 / 随机延迟 / 会话上限 / 风控熔断 / 原生点击），`python3 xiaohongshu_workflow/scripts/run.py publish --photos "~/image/*.jpg" --title "标题" --body "正文" --topics "话题1" "话题2"` 可直接参数化发布；另有 10+ 个历史实践脚本（含登录、Cookie、验证码、PowerShell 版本等）可参考，详见仓库 README 的脚本清单。

---

## 五、评论查看与管理入口

发布后如需查看笔记收到的评论，同样由 `xiaohongshu_workflow` Skill 完成。

### 5.1 触发

对 Agent 说：

- 「查看小红书评论」
- 「小红书评论管理」
- 「回复小红书最新评论」

### 5.2 自动流程（5 步）

```
第 1 步：导航到通知中心 https://www.xiaohongshu.com/notification
第 2 步：切换到「评论和@」标签（⚠️ 默认显示「赞和收藏」，必须切换）
第 3 步：提取评论列表（用户名 / 时间 / 评论内容）
第 4 步：筛选新评论（"刚刚""X分钟前"=近期未回复；"回复了你的评论"=已回复，跳过）
第 5 步：逐条回复（点击「回复」→ textarea 输入 → 点「发送」）
```

### 5.3 参考脚本

单独运行或学习实现细节可参考 `xiaohongshu_workflow/scripts/reply_comments.py`（评论查看与回复的完整实践脚本）。

> 评论逐条回复的实现细节（定位评论容器、textarea 原生 setter、发送按钮匹配）与「按评论类型的回复策略建议」见 `xiaohongshu_workflow/SKILL.md`「第5步：回复评论」章节；流量数据采集与报告生成见 `scripts/collect_traffic_data.py`、`scripts/generate_traffic_report.py`。

---

## 六、常见问题 FAQ

### Q1：发布失败，标题输入了但内容是空的/被截断？

**最常见原因：标题超过 20 字。** 小红书标题输入框右侧有 `x/20` 计数器，超限（如 `30/20`）会导致发布按钮无法提交。请把标题控制在 ≤20 字符（含标点、空格、emoji），发布前可用代码统计字符数。

### Q2：图片上传后发布失败或被拒？

图片必须满足质量门槛：**分辨率 ≥ 400×300、文件大小 ≥ 15KB**。Skill 会自动过滤不合格图片；若手动准备图片，请自行校验。另外避免水印过重、二维码、低质量截图、UI 图标/Logo/头像类图片。

### Q3：脚本连不上 Chrome（"无法连接 Chrome"）？

按顺序检查：

1. Chrome 是否以远程调试模式启动：`google-chrome --remote-debugging-port=9222`
2. 端口是否就绪：`curl -s http://127.0.0.1:9222/json` 应返回标签页 JSON
3. 是否已登录 creator.xiaohongshu.com（登录过期请重新手动登录）

### Q4：点击「发布」按钮没反应？

发布按钮 `<xhs-publish-btn>` 是 Vue 空占位组件（无内联 DOM、无子节点、无 shadowRoot），普通 DOM 点击无法触发。Skill 通过组件实例的 `_onPublish()` 方法发布，并备有「找文本为"发布"的按钮直接点击」的兜底方案。若自行写脚本，请参考 SKILL.md 第 6 步的实现。

### Q5：话题标签发布后不能跳转？

正文中直接写的 `#话题名` 纯文本不是正式话题标签。必须通过「正文末尾输入 ` #关键词` → 等待弹窗 → 选择话题建议项」的方式添加，插入的才是可跳转的 `tiptap-topic` 标签。

### Q6：Bing 图片搜索返回 0 结果？

Bing 图片搜索返回的 HTML 中 `"` 被编码为 `&quot;`，必须先做 HTML 实体解码再用正则提取 `murl` 字段（Skill 脚本已内置该修复）。若仍受限，Skill 会按行业类别切换到垂直新闻网站（懂球帝/新浪娱乐/36氪/澎湃等）兜底获取文章配图。

### Q7：通知页看不到评论？

通知中心默认显示「赞和收藏」标签，必须切换到「评论和@」标签才能看到评论列表（Skill 已自动处理该切换）。

### Q8：文档步骤与实际页面不一致怎么办？

小红书页面结构可能随时间调整（本文基于 2026-10 页面）。排查思路：用 Chrome 开发者工具核对元素选择器（标题 input 的 placeholder、contenteditable 正文区、xhs-publish-btn 发布按钮），对照 `xiaohongshu_workflow/SKILL.md` 与 `scripts/` 下的实践脚本调整定位逻辑，并欢迎提 Issue 反馈。

---

## 附录：相关资源

- 项目总览：[README.md](../README.md)
- Skill ① 定义：[hot_topic_search/SKILL.md](../hot_topic_search/SKILL.md)
- Skill ② 定义：[xiaohongshu_workflow/SKILL.md](../xiaohongshu_workflow/SKILL.md)
- 快速配图脚本：[hot_topic_search/scripts/search_images_fast.py](../hot_topic_search/scripts/search_images_fast.py)
- 评论回复脚本：[xiaohongshu_workflow/scripts/reply_comments.py](../xiaohongshu_workflow/scripts/reply_comments.py)
- 统一发布入口：[xiaohongshu_workflow/scripts/run.py](../xiaohongshu_workflow/scripts/run.py)
