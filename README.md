# 小红书运营助手 · 双 Skill 自动化工作流

> 本项目是一组**通用 AI Skill**（2 个）：组合实现「搜索热点选题 → 获取配图 → 自动发布小红书图文笔记 → 管理评论」的完整内容运营流程。
>
> - Skill ① `hot_topic_search` —— 热点话题搜索与图片素材
> - Skill ② `xiaohongshu_workflow` —— 小红书发布与评论管理
>
> 两个 Skill 均遵循标准 `SKILL.md` 结构（frontmatter 声明 `name` / `description` 触发意图），可部署到任何支持 Skill 机制的 Agent 框架，或由具备网页抓取、代码执行等能力的通用 Agent 直接使用。
>
> License：MIT，见根目录 [LICENSE](LICENSE)。

---

> ⚠️ **`scripts/` 目录仅作流程存档，勿直接执行**
>
> `xiaohongshu_workflow/scripts/archive/` 下的脚本是历史自动化流程的**存档参考**，用于记录操作步骤与技术方案，**不保证可维护性，也不应直接在任何环境运行**。
> 其中部分脚本需要真实账号凭据（手机号等）通过环境变量（如 `XHS_PHONE`）注入，请勿将任何真实凭据写入代码或提交到仓库。
> 如需复现相关流程，请先阅读脚本内容，理解其行为与风险，再在**隔离测试环境**中小心验证。

---

## ⚠️ 风险与安全边界（使用前必读）

### 自动发布的合规风险

- 本项目通过浏览器自动化向**真实小红书账号**发布内容。自动化发布可能违反平台用户协议，存在**限流、笔记降权、封号**等风险。
- **强烈建议先用测试账号验证全流程**，确认无误后再用于正式账号。
- 发布频率请保持人工节奏，勿高频批量发布。

### Chrome `--remote-debugging-port=9222` 安全边界

- 以 `--remote-debugging-port=9222` 启动的 Chrome，其**已登录会话（含 Cookie）对本机任意进程完全可读可控**（任何本机程序都能通过 `http://127.0.0.1:9222` 接管浏览器）。
- **仅限隔离测试环境/专用虚拟机使用**，切勿在共享主机、办公电脑或生产环境开启该端口。
- 使用完毕后请立即关闭该 Chrome 实例；调试端口不具备跨机访问防护，不要将其暴露到网络。
- 在该 Chrome 中登录账号时，建议使用测试账号，避免暴露主力账号登录态。

---

## 快速开始（从零克隆，命令可直接复制）

以下命令在 Ubuntu 20.04+ / Linux 环境验证编写；Windows 用户请见下文「Windows 平台说明」。

### 0. ⚠️ 前置条件：以远程调试模式启动 Chrome（新手第一步）

发布脚本通过 CDP 连接浏览器的 `9222` 远程调试端口。**Chrome 必须带调试端口启动**，否则所有 CDP 流程第一步就卡在连不上 `127.0.0.1:9222`（这是最常见的新手卡点，请先确认，不要误判成项目本身跑不通）。

**已验证版本区间：Chrome / Chromium 115+（开发与回归验证基线 120.x，CDP 协议跨版本稳定）。**

在**隔离测试环境**（见「风险与安全边界」）中启动：

```bash
# 确认浏览器版本（应 ≥ 115）
google-chrome --version
# Windows: chrome.exe --version；或使用发行版源自带 chromium（chromium --version）

# 带远程调试端口启动（此实例仅用于本项目测试，用完即关）
google-chrome --remote-debugging-port=9222 --no-first-run --no-default-browser-check &
# Windows 上把 google-chrome 换成绝对路径，如：
#   "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222

# 自检：应返回 JSON 格式的标签页列表（失败则先排查端口/防火墙）
curl -s http://127.0.0.1:9222/json | head -20
```

启动后在弹出的 Chrome 中手动登录 `https://creator.xiaohongshu.com`（建议用测试账号），并保持该标签页不关闭（脚本复用该登录会话，不做登录）。

```bash
# 1. 克隆仓库
git clone https://gitcode.com/agent-best-practices/redbook-operate.git
cd redbook-operate

# 2. 安装 Python 依赖（Python 3.8+）
pip install websocket-client websockets Pillow

# 3. 安装 Chrome（已安装可跳过；Ubuntu 默认源无 google-chrome-stable，需先配置 Google apt 源）
wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" \
  | sudo tee /etc/apt/sources.list.d/google-chrome.list
sudo apt-get update && sudo apt-get install -y google-chrome-stable
# 备选：直接使用发行版源自带的 chromium（启动命令相应改为 chromium/chromium-browser）

# 4. 已跳过：按上文「0. 前置条件」启动带调试端口的 Chrome 并登录创作者中心

# 5. 环境自检（依赖 / 9222 端口 / 登录态提示）
# 注意：Windows 无 python3 命令，统一用 python；Linux/macOS 可用 python3
python xiaohongshu_workflow/scripts/run.py check

# 6. 搜索热点并下载配图（示例：下载 4 张热点相关图片到 ~/image/）
python hot_topic_search/scripts/search_images_fast.py "热点话题关键词" --count 4

# 7. 发布图文笔记（图片路径、标题、正文、话题按实际替换）
python xiaohongshu_workflow/scripts/run.py publish \
  --photos "~/image/*.jpg" \
  --title "不超过20字的标题" \
  --body "正文内容（不含 # 话题标签）" \
  --topics "话题1,话题2,话题3"
```

发布成功会输出 `🎉 笔记发布成功！`；若环境自检失败，按 `run.py check` 的提示修复后重试。

### Windows 平台说明

- 主入口 `run.py` 为跨平台 Python 脚本，Windows 下将 `google-chrome` 换成 `chrome.exe` 路径即可（如 `"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222`）。
- 图片目录与手机号通过环境变量跨平台解析（见下节）。
- `xiaohongshu_workflow/scripts/archive/` 下的 `publish_note.ps1` / `publish_note_v2.ps1` / `publish_note_v3.ps1` 为历史 PowerShell 迭代版本，**仅适用于 Windows**，已归档不推荐使用。

### 环境变量

复制根目录 `.env.example` 为 `.env` 并按需填写（仓库脚本直接读取系统环境变量，不强制依赖 dotenv 加载器；bash 可用 `set -a; source .env; set +a` 载入）：

| 变量 | 用途 | 默认值 |
|------|------|--------|
| `XHS_IMG_DIR` | 配图下载目录（脚本自动创建） | `~/image`（用户主目录下） |
| `XHS_PHONE` | 发送登录验证码所需的手机号；缺失时相关脚本报错退出 | 无（必填，缺失即报错） |
| `XHS_PASSWORD` | 密码登录脚本（`try_login.py` / `publish_with_login.py`）使用的密码 | 无（缺失时脚本跳过密码并告警） |
| `XHS_COOKIE_FILE` | Cookie JSON 文件路径（`cookie_auth.py` / `set_cookies_and_publish.py` 读取） | `xiaohongshu_workflow/scripts/cookies.json` |

> ⚠️ 密码、Cookie、手机号等真实凭据一律通过环境变量或本地文件注入，**切勿把真实 Cookie/凭据硬编码进源码或提交进仓库**（`.gitignore` 已忽略 `.env` 与 `cookies*.json`）。Cookie 文件格式参考 `xiaohongshu_workflow/scripts/cookies.example.json`。

---

## 运行环境

| 依赖 | 说明 | 安装 |
|------|------|------|
| Linux 环境 | 推荐 Ubuntu 20.04+（Windows 见上文平台说明） | — |
| Python 3.8+ | 运行 CDP 自动化脚本 | — |
| `websocket-client` | 同步 CDP 通信（`create_connection`，run.py 及多数脚本使用） | `pip install websocket-client` |
| `websockets` | 异步 CDP 通信（`reply_comments.py` 等使用） | `pip install websockets` |
| `Pillow` | 图片下载后分辨率验证 | `pip install Pillow` |
| Chrome 浏览器 | 远程调试模式：`google-chrome --remote-debugging-port=9222`（⚠️ 安全边界见上文）。已验证版本区间：Chrome / Chromium 115+（开发回归基线 120.x） | 需配置 Google apt 源（见快速开始），或使用发行源自带 `chromium` |
| 小红书创作者账号 | 需已在 Chrome 中登录 `creator.xiaohongshu.com`（建议测试账号） | — |

> 依赖清单与代码实际 `import` 一致（`websocket-client` / `websockets` / `Pillow`），一键安装：
> `pip install websocket-client websockets Pillow`

---

## 子技能依赖清单说明

> ⚠️ **前置依赖 PR #422**（#793）：本节关于根清单及 `xiaohongshu_workflow` 引用关系的约定，以 PR #422 先合入为前提。该 PR 新增根 `requirements.txt`，并将 `xiaohongshu_workflow/requirements.txt` 改为 `-r ../requirements.txt`。在 #422 合入前，仓库根 `requirements.txt` 尚不存在，`pip install -r requirements.txt` 不可用；本 PR 仅补充子技能清单关系说明，不重复主实现。

- 根目录 `requirements.txt`（由 PR #422 引入）为仓库统一运行依赖清单（`websocket-client` / `websockets` / `Pillow`），通过 `pip install -r requirements.txt` 安装。
- `xiaohongshu_workflow/requirements.txt` 在 PR #422 合入后与根清单共用同一真源（通过 `-r ../requirements.txt` 引用根清单，仅额外声明测试依赖 `pytest`），避免两处版本区间重复或冲突。
- `hot_topic_search/requirements.txt` 保留为配图子技能的独立清单，仅声明 `Pillow>=10.0.0`：其图片下载后分辨率校验依赖的 Pillow 下限高于根清单的 `Pillow>=9`。仅运行热点配图脚本时可在仓库根执行 `pip install -r hot_topic_search/requirements.txt`；与根清单同时使用时无冲突，以更严格的下限 `Pillow>=10.0.0` 为准。
- Python 版本口径：PR #422（#793）为 Python 3.10+，在途 PR #536（#1023）为 Python 3.11+；二者须与本依赖清单在合并收口时二选一统一（3.10+ 或 3.11+），并同步 README「运行环境」、`requirements.txt`、`run.py check` 与 `preflight_check.py`，避免 README / requirements / 自检再次分叉。
- 本仓库采用本机 Chrome CDP（`9222` 远程调试端口）方案，不依赖 Playwright，无需安装 Playwright 浏览器。

---

## 目录结构

```
redbook-operate/
 ├── README.md                                          # 本文件，项目说明与目录导览
 ├── LICENSE
 ├── tests/
 │   ├── test_run_entry.py                              #   run.py 统一入口的单元/冒烟测试
 │   └── test_paths.py                                  #   跨平台图片路径动态解析测试
 │
 ├── hot_topic_search/                                  # ① 热点话题搜索与图片素材技能
 │   ├── SKILL.md                                       #   Skill 定义（搜索热搜 → 筛选选题 → 搜索图片）
 │   ├── evolutions.json                                #   进化记录索引
 │   ├── evolution/
 │   │   └── instructions.md                            #   进化经验：垂直新闻网站图片兜底方案
 │   ├── images/                                        #   示例配图（热点搜索结果样例）
 │   └── scripts/
 │       ├── search_images_fast.py                      #   图片搜索+下载+验证一步到位脚本
 │       └── test_search_images_fast.py                 #   图片搜索脚本的单元测试
 │
 └── xiaohongshu_workflow/                              # ② 小红书发布与评论管理技能
     ├── SKILL.md                                       #   Skill 定义（CDP 自动发布 + 评论管理 + 防风控）
     ├── evolutions.json                                #   进化记录索引
     ├── constraints.json                               #   防风控配置：会话操作上限/风控检测关键词
     ├── evolution/
     │   ├── constraints.md / instructions.md
     │   └── troubleshooting.md / workflow.md
     ├── scripts/
     │   ├── run.py                                     #   ⭐ 统一入口：环境自检 + 参数化发布（内置防风控）
     │   ├── anti_risk.py                               #   防风控模块（随机延迟/会话上限/熔断/指纹/原生点击）
     │   ├── check_publish.py                           #   发布结果检查与重试
     │   ├── reply_comments.py                          #   评论回复（定位评论、输入回复、发送）
     │   ├── compliance_check.py                        #   内容合规检查（敏感词库）
     │   ├── collect_traffic_data.py                    #   笔记流量/互动数据采集
     │   ├── generate_traffic_report.py                 #   流量分析报告生成
     │   ├── cookie_auth.py / cookies.example.json      #   Cookie 读取/注入辅助（敏感）
     │   ├── send_code.py / send_sms_v2.py / send_sms.py#   验证码发送辅助（手机号读 XHS_PHONE）
     │   ├── sensitive_words.csv                        #   合规检查敏感词库
     │   └── archive/                                   #   历史迭代脚本归档（10 个 Python + 3 个 Windows .ps1）
     │       ├── README.md                              #     归档说明
     │       └── publish_note.py / final_publish.py / deep_publish.py / ...
     └── tests/
         ├── test_anti_risk.py                          #   防风控模块测试
         ├── test_send_phone_env.py                     #   手机号环境变量 + 全仓敏感串扫描测试
         ├── test_collect_traffic_data.py / test_cookie_auth.py
         └── test_generate_traffic_report.py
```

> 注：根 `tests/` 为仓库级测试，`xiaohongshu_workflow/tests/` 为 Skill ② 附带测试，运行方式见「测试」章节。

---

## 脚本说明

> 覆盖仓库内**全部 27 个脚本**（`xiaohongshu_workflow/scripts/` 12 个 Python + `archive/` 归档 10 个 Python 与 3 个 PowerShell + `hot_topic_search/scripts/` 2 个 Python），按用途分组。大小为 main 分支实测（`wc -c`），随迭代演进，**以 main 分支为准**。

**① 发布主流程（`xiaohongshu_workflow/scripts/`，CDP 自动化）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `run.py` | 19.6 KB | ⭐ 统一入口：`check` 环境自检（依赖/9222 端口/登录态提示）；`publish` 参数化发布图文笔记（上传图片→填标题→填正文→弹窗加话题→发布→验证）。内置防风控（`AntiRiskGuard`） |
| `check_publish.py` | 3.8 KB | 检查当前页面发布状态，失败时尝试重新发布 |
| `reply_comments.py` | 8.7 KB | 评论自动回复：通知中心 → 评论和@ → 逐条关键词匹配回复 |

**② 防风控（`xiaohongshu_workflow/scripts/`，Issue #24）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `anti_risk.py` | 10.9 KB | 账号防风控五项能力：操作间 ±30% 随机延迟、会话操作上限、滑块验证码/风控提示实时熔断、浏览器指纹伪装（UA/navigator/viewport）、CDP 原生输入事件点击 |
| `constraints.json` | — | 防风控配置：每会话发布 ≤3 篇、评论回复 ≤10 条、jitter 比例、风控检测选择器与关键词 |
| `tests/test_anti_risk.py` | 7.7 KB | 防风控模块单元测试（`SessionLimiter` / `RiskDetector` / 指纹伪装 / 原生点击） |

> 统一入口 `run.py` 已内置防风控：连接即设指纹、步骤间随机延迟、达会话上限自动停止、命中风控返回退出码 4（`RISK_DETECTED`）。手动执行其他脚本前，请先阅读 `anti_risk.py` 说明并遵守相同约束。

**③ 登录与 Cookie（⚠️ 敏感，含归档脚本）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `send_code.py` | 4.6 KB | 填写手机号并发送验证码（手机号读 `XHS_PHONE`，缺失报错退出） |
| `send_sms_v2.py` | 6.8 KB | 精准填写手机号并发送验证码（登录辅助 v2） |
| `send_sms.py` | 6.5 KB | 短信验证码发送旧版（建议改用 `send_sms_v2.py`，同一环境变量模式） |
| `cookie_auth.py` | 3.7 KB | Cookie 读取/注入登录态辅助（凭据经本地文件注入） |
| `archive/publish_with_login.py` | 17.6 KB | 含完整登录流程（手机号 + 验证码）的历史发布脚本 |
| `archive/set_cookies_and_publish.py` | 13.7 KB | 通过设置 Cookie 绕过登录的历史发布脚本 |
| `archive/try_login.py` | 12.8 KB | 登录流程调试脚本（切换密码登录模式） |

> ⚠️ **账号风险提示**：`cookie_auth`、`set_cookies_and_publish`、`try_login`、`send_sms*`、`send_code` 等登录/Cookie/验证码自动化脚本**仅供本地实验与技术学习**。自动化登录、Cookie 注入与短信验证码操作违反平台用户协议，存在账号限流、降权、封禁等风险，请勿用于生产环境或他人账号。手机号一律经 `XHS_PHONE` 环境变量注入，缺失即报错退出。

**④ 内容合规（`xiaohongshu_workflow/scripts/`）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `compliance_check.py` | 17.9 KB | 发布前内容合规检查（敏感词库 `sensitive_words.csv`） |
| `test_compliance_check.py` | 6.8 KB | 合规检查的单元测试 |

**⑤ 流量数据（`xiaohongshu_workflow/scripts/`）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `collect_traffic_data.py` | 9.5 KB | 采集笔记流量/互动数据 |
| `generate_traffic_report.py` | 10.3 KB | 生成流量分析报告 |

**⑥ 调试与重试（`xiaohongshu_workflow/scripts/archive/`，历史归档）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `archive/publish_note.py` | 15.8 KB | 完整发布流程历史版本：连接 Chrome → 切换图文模式 → 上传图片 → 填标题正文 → 发布 |
| `archive/final_publish.py` | 11.4 KB | 优化版：先切回上传图文，再找 Shadow DOM 中的发布按钮 |
| `archive/deep_publish.py` | 7.2 KB | 深度调试版：分析发布按钮 DOM 并尝试多种发布方式 |
| `archive/click_publish.py` | 4.3 KB | 用鼠标事件方式点击发布 |
| `archive/retry_publish.py` | 4.2 KB | 直接点击发布按钮重试发布 |

**⑦ 专题发布（`xiaohongshu_workflow/scripts/archive/`，历史归档）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `archive/publish_argentina.py` | 11.6 KB | 阿根廷世界杯专题发布实践（严格按 SKILL.md 七步流程） |
| `archive/publish_worldcup.py` | 7.1 KB | 世界杯专题发布实践 |

**⑧ PowerShell 版（`xiaohongshu_workflow/scripts/archive/`，仅 Windows，历史归档）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `archive/publish_note.ps1` | 6.3 KB | Windows 入口：参数化发布（`-PhotoPaths`/`-Title`/`-Body`） |
| `archive/publish_note_v2.ps1` | 7.3 KB | 更稳健的 Windows 发布版本 |
| `archive/publish_note_v3.ps1` | 5.7 KB | Windows 发布版本 v3（参数化 CDP 直连） |

> 💡 **Windows 用户**：仓库内 3 个 `.ps1` 是 Windows 平台的发布入口（通过 CDP 直连以远程调试模式启动的 Edge/Chrome），用法示例：
> `powershell -File archive/publish_note_v2.ps1 -PhotoPaths '["C:\imgs\1.jpg"]' -Title "标题" -Body "正文 #话题"`
> 历史归档脚本详情见 [archive/README.md](xiaohongshu_workflow/scripts/archive/README.md)。

**⑨ 图片搜索与测试（`hot_topic_search/scripts/`）**

| 脚本 | 大小 | 说明 |
|------|------|------|
| `search_images_fast.py` | 10.6 KB | 并行搜索 Bing 图片（精准关键词 + 质量门槛过滤 + 并发下载 + 分辨率验证），下载到 `~/image`（可用 `XHS_IMG_DIR` 覆盖） |
| `test_search_images_fast.py` | 2.7 KB | 图片搜索脚本的单元测试 |

---

## 文件说明

### Skills（2 个 Skill 行为定义）

| 目录 | 对应 Skill | SKILL.md 大小 | 核心职责 | 触发词 |
|------|-----------|--------------|---------|--------|
| `hot_topic_search/` | 热点话题搜索与图片素材 | 15.1 KB（约 350 行） | 搜索百度/微博热搜 Top 20，筛选适合创作的选题，搜索并下载热点相关公开图片 | 「热点」「热搜」「找选题」「发点什么好」 |
| `xiaohongshu_workflow/` | 小红书发布与评论管理 | 54.4 KB（约 1,290 行） | 通过 CDP 自动发布图文笔记（上传图片→填标题→写正文→发布），查看/回复评论，内置防风控 | 「小红书」「发笔记」「发布小红书」「回复小红书评论」 |

> ⚠️ 上表大小为 main 分支实测值（`wc -c` / 行数），Skill 定义会随迭代演进，**以 main 分支为准**；该体积直接决定 Agent 载入 Skill 的上下文开销，估算 token 预算时请实测核对。

### 进化经验（Evolutions）

| Skill | 类型 | 经验摘要 |
|-------|------|---------|
| `hot_topic_search` | Instructions | 当 Bing/百度图片搜索返回不相关结果或受限时，根据热点行业类别确定目标垂直新闻网站，从该网站直接获取配图作为兜底方案 |
| `xiaohongshu_workflow` | Constraints | 标题字数（含标点和 emoji）必须 ≤20 字，否则超限导致发布失败 |
| `xiaohongshu_workflow` | Anti-Risk | 所有 CDP 自动化操作必须启用防风控：随机延迟 / 会话上限 / 风控熔断 / 指纹伪装 / 原生点击（`anti_risk.py`，`constraints.json` 可配置） |

---

## 系统架构

```
热点话题搜索 (前置) — Skill: hot_topic_search
  ├── 搜索百度热搜 / 微博热搜 / tophub.today
  ├── 展示 Top 20 给用户选择
  ├── 搜索热点相关公开图片（Bing / 百度 / 垂直新闻网站）
  └── 下载 4 张高质量图片到本地（~/image）

小红书发布 (主流程) — Skill: xiaohongshu_workflow（内置防风控 AntiRiskGuard）
  ├── 第 0 步：CDP 连接即设指纹伪装（UA/navigator/viewport）
  ├── 第 1 步：连接 Chrome (CDP) 并定位发布页（步骤间 ±30% 随机延迟）
  ├── 第 2 步：切换到「上传图文」模式，实时风控检测（命中即熔断）
  ├── 第 3 步：上传 4 张图片
  ├── 第 4 步：填写标题（≤20 字）
  ├── 第 5 步：填写正文 + 话题标签（# 弹窗添加）
  ├── 第 6 步：点击发布（原生输入事件；会话发布 ≤3 篇上限）
  └── 第 7 步：验证发布结果
```

**完整流程**：搜索热点 → 选择话题 → 搜索配图 → 防风控自动发布图文笔记 → 查看/回复评论

---

## 测试

运行全部单元测试（无真实 Chrome 环境即可执行）：

```bash
python -m pytest tests/ xiaohongshu_workflow/tests/
```

覆盖范围：

| 测试文件 | 覆盖内容 |
|---------|---------|
| `tests/test_run_entry.py` | 统一入口 `run.py` 参数解析、输入校验（标题 ≤20 字、图片存在性）、环境自检失败处理与发布流程编排（mock CDP） |
| `tests/test_paths.py` | 跨平台图片路径动态解析：`XHS_IMG_DIR` 环境变量覆盖与 `~/image` 默认目录自动创建、发布脚本 `PHOTOS` 动态拼接、全仓无硬编码绝对路径 |
| `xiaohongshu_workflow/tests/test_anti_risk.py` | 防风控模块：会话上限、风控熔断、指纹伪装、原生点击 |
| `xiaohongshu_workflow/tests/test_send_phone_env.py` | `XHS_PHONE` 缺失报错退出 + 全 `scripts/`（含 archive）无真实手机号敏感串残留 |
| `xiaohongshu_workflow/tests/` 其余 | `collect_traffic_data` / `cookie_auth` / `generate_traffic_report` 单元测试 |

---

## 相关链接

- 本项目所属组织：https://gitcode.com/agent-best-practices
- 详细使用文档：[docs/usage-guide.md](docs/usage-guide.md)（环境准备 → Skill 配置 → 热点选题 → 图文发布 → 评论查看 → FAQ）

---

> 小红书运营助手 · 双 Skill 自动化工作流 | 2026-10-20