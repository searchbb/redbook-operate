---
name: xiaohongshu_workflow
version: 1.0.0
description: |-
  通过 Chrome DevTools Protocol (CDP) + Python websockets（Linux 环境）
  自动发布小红书图文笔记并管理评论。支持：发布图文笔记、查看评论、回复评论。
  发布前自动调用 hot_topic_search 技能搜索热点话题供用户选择，
  并使用网络公开的热点相关图片作为配图。
  Use when：用户需要发布小红书图文笔记，或查看/回复小红书评论；
  触发词：小红书、发笔记、发布小红书、发帖到小红书、回复小红书评论、
  帮忙回复小红书评论、回复小红书最新评论、帮我回复小红书最新的评论、
  查看小红书评论、小红书评论管理。
tags: [xiaohongshu, cdp, publish, comment, browser-automation]
tools:
  - code
  - bash
metadata:
  license: MIT
  keywords: [小红书, CDP, 图文发布, 评论回复, 防风控]
---

# 小红书发布与评论管理技能

通过 Chrome DevTools Protocol (CDP) 操作小红书网页端，自动发布图文笔记和查看评论。

## 一、安全硬约束（必须遵守）

1. **工具边界**：只使用 frontmatter `tools` 中声明的工具（`code`、`bash`）；未声明工具 → 明确拒绝并说明原因。
2. **先读上下文再动手**：执行前读取任务上下文（当前会话 / 已选热点话题 / 图片目录），避免重复劳动。
3. **自动发布合规风险**：本技能通过浏览器自动化向真实小红书账号发布内容，可能违反平台用户协议，存在限流、笔记降权、封号风险。**必须先用测试账号验证全流程**，并保持人工节奏，勿高频批量发布。
4. **CDP 9222 安全边界**：以 `google-chrome --remote-debugging-port=9222` 启动的 Chrome，其已登录会话（含 Cookie）**对本机任意进程完全可读可控**。该模式**仅限隔离测试环境/专用虚拟机使用**，切勿在共享主机或生产环境开启；使用完毕立即关闭该 Chrome 实例，且不要将该端口暴露到网络。在调试模式 Chrome 中登录时，建议使用测试账号，避免暴露主力账号登录态。
5. **鉴权与停止**：403/401/风控拦截（`RISK_DETECTED`）→ 立即停止并如实说明，**不尝试绕过、不自动破解滑块**。
6. **不编造数据**：缺失信息不得脑补；标题字数、图片路径、评论内容等未知项在产出中显式标注「待确认」。

## 二、前置检查门（自愈 → 重试 → STOP）

| # | 检查项 | 判定方式 | 通过标准 | 失败动作 |
|---|--------|---------|---------|---------|
| 1 | 环境就绪 | `python scripts/run.py check`（Windows 用 `python`，Linux/macOS 可用 `python3`；含依赖探测）；Chrome 远程调试 `http://127.0.0.1:9222/json` 可访问 | 依赖齐全 + 调试端口在线 | **自愈**：`pip install -r requirements.txt`；调试 Chrome 按 runbook 重启 → 复验一次；仍失败 → 报告「前置检查未通过」并结束 |
| 2 | 任务上下文 | 读取用户请求/当前会话 | 明确是发笔记还是评论管理 | 缺失 → 询问用户 |
| 3 | 输入材料 | 发布：图片路径（`XHS_IMG_DIR`/`~/image`）+ 标题 + 正文；评论：通知页可访问 | 图片存在、标题 ≤20 字、正文非空 | 缺失 → **先执行「零、前置步骤」（调 hot_topic_search）补齐选材配图**，不凭空生成 |
| 4 | 风控基线 | 检查 constraints.json 上限与 risk 关键词 | 发布 ≤3 篇/会话、回复 ≤10 条/会话 | 达上限 → 停止并如实告知 |
| 5 | 瞬时失败（网络/限流） | — | — | **重试** ≤3 次（退避 1s/2s/4s） |

## 三、技能定义与场景路由

### 3.1 职责边界

| 行为 | 态度 |
|------|------|
| 热点搜索与配图（调用 hot_topic_search） | ✅ 发布流程必须最先（第 0 步） |
| 发布图文笔记（7 步流程） | ✅ 可以做 |
| 查看评论 / 回复评论 | ✅ 可以做 |
| 防风控五项能力（随机延迟/上限/熔断/指纹/原生点击） | ✅ 必须启用 |
| 话题标签通过 `#` 弹窗添加（不写纯文本） | ✅ 必须遵守 |
| 自动破解滑块验证码 / 绕过风控 | ❌ 禁止 |
| 修改他人账号 / 越权操作 | ❌ 不做 |
| 绕过白名单调用未授权工具 | ❌ 禁止 |

### 3.2 场景路由

| 触发 | 场景 | 路径 |
|------|------|------|
| 「发笔记」「发布小红书」「发帖到小红书」 | **场景 A：发布图文笔记** | 第 0 步 → 1 → 2 → 3 → 4 → 5 → 5.5 → 6 → 7 → 收尾 |
| 「回复小红书评论」「查看小红书评论」「小红书评论管理」 | **场景 B：查看与回复评论** | 1 → 2 → 3 → 4 → 5.1 → 5.2 → 5.3 → 收尾 |

> 场景分流规则：场景 A 必须先执行第 0 步（防自循环：已选话题+已配图则直接进入第 1 步）；两个场景均须启用防风控（§「防风控工具」）。

---

## 目录

0. [前置步骤：热点搜索与配图](#零前置步骤热点搜索与配图)
1. [通用 CDP 通信工具](#通用-cdp-通信工具)
2. [防风控工具（anti_risk.py）](#防风控工具anti_riskpy)
3. [发布图文笔记](#一发布图文笔记)
4. [查看与回复评论](#二查看与回复评论)
5. [常见问题处理](#三常见问题处理)

---

## 零、前置步骤：热点搜索与配图

**在启动小红书发布流程之前，必须先执行热点搜索与配图准备。** 这是 2025 年 7 月成功实践验证的标准流程。

> **相关技能**：`hot_topic_search`（位于 `skills/hot_topic_search/`）

### 流程概览

```
第 0 步（前置）：话题选择与配图准备
  ├── 调用 hot_topic_search 技能搜索百度热搜 / 微博热搜 Top 20
  ├── 展示给用户，让用户选择感兴趣的话题
  ├── 用户确认后，搜索该热点相关的公开图片
  └── 下载 4 张高质量图片到本地共享目录

第 1-7 步：发布（本技能）
  使用选定的话题和图片完成发布
```

### 配图原则

| 原则 | 说明 |
|------|------|
| **优先网络搜索** | 图片优先从网上公开搜索到的热点相关图片中获取，而非 AI 生图 |
| **数量** | 4 张标准配图 |
| **搜索源** | Bing 图片搜索、百度图片搜索、新闻报道配图 |
| **下载目录** | 图片统一下载到用户主目录下 `image/` 目录（即 `~/image`，可用环境变量 `XHS_IMG_DIR` 覆盖，跨平台），以供后续步骤使用 |

### 搜索词构造技巧

根据用户选中的热点，构造精准搜索词：
- **体育赛事**：`比赛名 + 运动员名 + 关键瞬间`（如 `梅西 决赛 阿根廷`）
- **娱乐**：`明星 + 事件名`（如 `周杰伦 演唱会 现场`）
- **社会话题**：`事件关键词 + 现场`（如 `地震 救援 现场`）
- **数码科技**：`产品名 + 上手`（如 `iPhone 16 实拍`）

---

## 通用 CDP 通信工具

### 获取 Chrome 标签页

```python
import json, urllib.request

def get_chrome_tab(port=9222):
    """获取 Chrome 中第一个小红书标签页"""
    url = f"http://127.0.0.1:{port}/json"
    with urllib.request.urlopen(url, timeout=5) as resp:
        tabs = json.loads(resp.read().decode())
    # 优先找小红书标签
    for tab in tabs:
        if tab.get("type") == "page" and "xiaohongshu" in tab.get("url", ""):
            return tab
    # 回退到第一个页面标签
    for tab in tabs:
        if tab.get("type") == "page":
            return tab
    return None
```

### CDP 命令发送

```python
import asyncio, json
import websockets

async def send_cdp(ws, msg_id, method, params=None):
    """发送 CDP 命令并等待响应"""
    cmd = {"id": msg_id, "method": method}
    if params:
        cmd["params"] = params
    await ws.send(json.dumps(cmd))
    await asyncio.sleep(1.0)
    for _ in range(5):
        try:
            resp = await asyncio.wait_for(ws.recv(), timeout=3.0)
            data = json.loads(resp)
            if data.get("id") == msg_id:
                return data
        except (asyncio.TimeoutError, json.JSONDecodeError):
            continue
    return {"id": msg_id, "result": {"result": {"value": None}}}

async def evaluate(ws, msg_id, js_code):
    """在页面执行 JavaScript 并返回值"""
    result = await send_cdp(ws, msg_id, "Runtime.evaluate", {
        "expression": js_code,
        "returnByValue": True
    })
    try:
        return result["result"]["result"]["value"]
    except (KeyError, TypeError):
        return None

async def dispatch_click(ws, x, y):
    """通过 CDP 鼠标事件点击坐标"""
    await send_cdp(ws, 99, "Input.dispatchMouseEvent", {
        "type": "mousePressed", "x": x, "y": y,
        "button": "left", "clickCount": 1
    })
    await asyncio.sleep(0.3)
    await send_cdp(ws, 100, "Input.dispatchMouseEvent", {
        "type": "mouseReleased", "x": x, "y": y,
        "button": "left", "clickCount": 1
    })
```

---

## 防风控工具（anti_risk.py）

> 模块位置：`scripts/anti_risk.py`；配置文件：`constraints.json`（发布上限/回复上限/jitter 比例/风控检测关键词均可配置，无需改代码）。统一入口 `scripts/run.py` 已内置全部五项能力（Issue #24）。

小红书对自动化行为有严格风控（设备指纹、活动比率监控、时序模式分析）。所有发布/评论操作**必须**配合以下五项防风控能力：

| 能力 | API | 说明 |
|------|-----|------|
| ±30% 随机延迟 | `await random_delay(base, 0.3)` / `random_delay_sync(base, 0.3)` | 每步 CDP 操作间等待 `base*(1±0.3)` 秒，打乱时序模式 |
| 会话操作上限 | `SessionLimiter` | 发布 ≤3 篇/会话、评论回复 ≤10 条/会话，`check_publish_limit()` / `check_reply_limit()` / `increment("publish"/"reply")` |
| 风控实时熔断 | `RiskDetector.check(evaluate)` / `check_sync(...)` | DOM 检测滑块验证码/风控提示（选择器 + 文本 + 可见性），命中返回 `RISK_DETECTED` 并暂停 |
| 指纹伪装 | `setup_fingerprint(send, msg_id)` / `setup_fingerprint_sync(...)` | CDP 连接后设置 UA / platform / viewport + 覆写 `navigator.webdriver/plugins/languages` |
| 原生输入事件 | `native_click(send, msg_id, x, y)` / `native_click_sync(...)` | 点击用 `Input.dispatchMouseEvent`（mousePressed + mouseReleased），JS `.click()` 仅作 fallback |

### 标准用法（异步脚本）

```python
from anti_risk import (
    RISK_DETECTED, RiskDetector, SessionLimiter,
    native_click, random_delay, setup_fingerprint,
)

# 1. CDP 连接后立即设置指纹
await setup_fingerprint(send_cdp_with_ws, 1)

# 2. 每步操作之间加入随机延迟
await random_delay(2.5)   # 实际等待 1.75~3.25 秒

# 3. 会话上限（发布前校验，成功后计数）
limiter = SessionLimiter()
allowed, remaining = limiter.check_publish_limit()
if not allowed:
    print(f"已达本会话发布上限 {limiter.max_publish} 篇，停止")
else:
    ...  # 发布成功后 limiter.increment("publish")

# 4. 风控实时熔断（导航/发布等关键节点前检测）
detector = RiskDetector()
async def evaluate_js(js):
    return await evaluate(ws, next_id(), js)
if await detector.check(evaluate_js) == RISK_DETECTED:
    print("检测到滑块验证码/风控拦截，暂停操作")
    return  # 由调用方决定重试或退出

# 5. 原生点击（先 JS 取元素中心坐标，再 dispatchMouseEvent）
pos = await evaluate(ws, next_id(), """
    (function() {
        var el = document.querySelector('.target');
        if (!el) return '';
        var r = el.getBoundingClientRect();
        return JSON.stringify({x: r.x + r.width / 2, y: r.y + r.height / 2});
    })()
""")
await native_click(send_cdp_with_ws, next_id(), pos["x"], pos["y"])
```

同步脚本（`websocket-client` 的 `send_cmd(ws, cmd_id, method, params)`）使用 `_sync` 后缀的对应函数。

### 集成示例

- **统一入口（推荐）**：`scripts/run.py` — `AntiRiskGuard`（连接即设指纹 / 步骤间随机延迟 / 发布前上限校验 / 关键节点熔断 / `switch_to_photo_mode` 原生点击），命中风控返回退出码 4
- **归档脚本（历史参考，已同步适配）**：`scripts/archive/publish_note.py`、`scripts/archive/set_cookies_and_publish.py`（import 指向上级 `scripts/` 目录）

### 集成要点

- **连接即设指纹**：`ws` 连接建立后第一件事调用 `setup_fingerprint` / `setup_fingerprint_sync`
- **操作间随机延迟**：所有 `asyncio.sleep` / `time.sleep` 的步骤间等待改为 `random_delay` / `random_delay_sync`
- **关键节点熔断检测**：进入发布页后、发布前、发布后各检测一次风控；命中 `RISK_DETECTED` 立即暂停并返回状态（**不做**滑块自动破解）
- **发布/回复计数**：发布成功后 `increment("publish")`；回复成功后 `increment("reply")`，达上限自动停止
- **点击优先原生事件**：坐标通过 `getBoundingClientRect` 计算元素中心；取不到坐标时回退 JS `.click()`
- **默认上限**：发布 3 篇/会话、回复 10 条/会话、jitter 0.3 —— 修改 `constraints.json` 即可调整

---

## 一、发布图文笔记

### 完整发布流程（前置步骤 + 7步）

#### 第0步（前置）：热点搜索与配图

**在执行第 1 步之前，先完成第 0 步——热点搜索与配图。**

如果是用户直接要求发小红书（而非指定内容），执行：
1. 调用 `hot_topic_search` 技能，搜索百度热搜/多平台热点 Top 20
2. 展示给用户选择话题
3. 用户确认话题后，搜索网络公开的热点相关图片
4. 下载 4 张图片到本地目录（建议路径：`~/image`，或环境变量 `XHS_IMG_DIR` 指定目录）

> ⚠️ **图片来源首选网络搜索**：当发布内容来源于热点话题时，优先使用 Bing/百度图片搜索该类话题的公开图片，而非自行生成 AI 图片。

#### 第1步：连接并定位发布页

```python
tab = get_chrome_tab()
if not tab:
    raise Exception("无法连接 Chrome，请检查远程调试端口 9222")

# 找到发布页标签页
tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
target = None
for tab in tabs:
    url = tab.get("url", "")
    if "publish" in url and "creator.xiaohongshu.com" in url:
        target = tab
        break
if not target:
    # 找任意小红书标签页，然后导航到发布页
    for tab in tabs:
        if "xiaohongshu" in tab.get("url", ""):
            target = tab
            break

ws_url = target["webSocketDebuggerUrl"]
async with websockets.connect(ws_url, max_size=2**20) as ws:
    # 如不在发布页，先导航过去
    await send_cdp(ws, 1, "Page.navigate",
        {"url": "https://creator.xiaohongshu.com/publish/publish"})
    await asyncio.sleep(7)
```

#### 第2步：切换到「上传图文」模式

发布页默认可能不是图文模式。需要先点击「上传图文」标签。

**成功经验**：遍历所有 DOM 元素，找到文本为"上传图文"的**最内层元素**（无子元素）并用 JS 原生 `.click()` 点击：

```javascript
(function() {
    var all = document.querySelectorAll('div, span, li, a, button');
    // 优先点击内层元素（children.length === 0）
    for (var i = 0; i < all.length; i++) {
        if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
            all[i].click();
            return 'CLICKED_INNER';
        }
    }
    // 备用：点击第一个匹配
    for (var i = 0; i < all.length; i++) {
        if (all[i].textContent.trim() === '上传图文') {
            all[i].click();
            return 'CLICKED_FALLBACK';
        }
    }
    return 'NOT_FOUND';
})()
```

切换后等待 2-3 秒。

#### 第3步：上传照片

**图片来源**：照片由前置步骤「热点搜索与配图」从网络搜索并下载到本地。图片路径应动态传入，示例如下：

```python
# 照片路径来自前置步骤的搜索结果（热点相关公开网络图片）
import os
from pathlib import Path

IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
PHOTO_PATHS = [
    str(IMG_DIR / "hot_photo_1.jpg"),
    str(IMG_DIR / "hot_photo_2.jpg"),
    str(IMG_DIR / "hot_photo_3.jpg"),
    str(IMG_DIR / "hot_photo_4.jpg")
]

# 3.1 找到文件输入元素并获取 objectId
result = await send_cdp(ws, cmd_id, "Runtime.evaluate", {
    "expression": "document.querySelector('input[type=file]')",
    "objectGroup": "upload"
})
object_id = result.get("result", {}).get("result", {}).get("objectId", "")
if not object_id:
    raise Exception("找不到文件输入元素")

# 3.2 上传文件（使用 DOM.setFileInputFiles）
cmd_id += 1
await send_cdp(ws, cmd_id, "DOM.setFileInputFiles", {
    "objectId": object_id,
    "files": PHOTO_PATHS
})
await asyncio.sleep(4)  # 等待预览加载
```

**关键点**：
- 使用 `objectId` 方式（`nodeId` 方式容易因 DOM 变更失效）
- 文件路径必须是**绝对路径**
- 设置 `objectGroup` 参数保持对象引用
- 上传后必须等待 3-4 秒让预览加载完成
- 图片优先使用热点相关公开网络图片（非 AI 生图）

#### 第4步：填写标题

> **⚠️ 硬约束：标题总字数（含标点、空格与 emoji，按字符计数）必须 ≤20 字。**
> 发布页标题输入框右侧有 `x/20` 字数计数器，超过 20 字的标题会显示为超限状态（如 `30/20`），发布按钮无法正常提交、笔记发布失败。因此**生成标题后，必须先用代码统计字符数（`len(title)`）确认 ≤20 再填入**，超限则截断或改写。本约束与 [evolution/constraints.md#ev_7fa609ae](evolution/constraints.md#ev_7fa609ae) 为同一真源。

标题是 Vue 受控的 `<input>` 组件，直接赋值 `.value` 不会触发响应式更新。必须使用**原生 value setter**：

```python
import json
title = "你的标题文本"
title_escaped = title.replace('"', '\\"')

cmd_id += 1
await send_cdp(ws, cmd_id, "Runtime.evaluate", {
    "expression": f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {{
            var p = inputs[i].placeholder || '';
            if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0 || p.indexOf('作品') >= 0) {{
                var ns = Object.getOwnPropertyDescriptor(
                    window.HTMLInputElement.prototype, 'value'
                ).set;
                ns.call(inputs[i], '{title_escaped}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'OK';
            }}
        }}
        return 'NOT_FOUND';
    }})()
    """
})
```

#### 第5步：填写正文

正文是 `[contenteditable=true]` 的 div，使用 `document.execCommand('insertText')`。

**⚠️ 重要：正文中不要包含 `#话题名` 纯文本。** 话题标签必须通过第 5.5 步的弹窗交互添加，纯文本的 `#话题名` 无法跳转，不是正式话题标签。

```python
body_text = """正文内容...（不含话题标签）"""
body_json = json.dumps(body_text, ensure_ascii=False)

cmd_id += 1
await send_cdp(ws, cmd_id, "Runtime.evaluate", {
    "expression": f"""
    (function() {{
        var bodyText = {body_json};
        var divs = document.querySelectorAll('[contenteditable=true]');
        for (var i = 0; i < divs.length; i++) {{
            var t = divs[i].textContent.trim();
            if (t.length === 0 || t.indexOf('说点什么') >= 0) {{
                divs[i].focus();
                var sel = window.getSelection();
                sel.selectAllChildren(divs[i]);
                document.execCommand('insertText', false, bodyText);
                return 'OK';
            }}
        }}
        // 强制写入第一个 div
        if (divs.length > 0) {{
            divs[0].focus();
            divs[0].innerHTML = '';
            var sel = window.getSelection();
            sel.selectAllChildren(divs[0]);
            document.execCommand('insertText', false, bodyText);
            return 'OK_FORCE';
        }}
        return 'NOT_FOUND';
    }})()
    """
})
```

**⚠️ 编码要点**：
- 用 `json.dumps(text, ensure_ascii=False)` 生成 JS 字符串字面量（自动处理换行、Emoji、中文）
- 不要在 f-string 中直接嵌入长文本——用变量 `body_json` 传递
- 正文只写内容，不写 `#话题名`；话题标签由第 5.5 步弹窗添加

#### 第5.5步：通过 # 弹窗添加话题标签

**⚠️ 关键步骤：话题标签必须通过弹窗选择添加，不能在正文中直接写 `#话题名` 纯文本。** 纯文本的 `#话题名` 无法跳转，只有通过弹窗选择的话题才会被插入为可跳转的 `<a class="tiptap-topic" data-topic="{id,link,name}">` 标签。

**操作流程**（对每个话题重复以下步骤）：

1. **在正文末尾输入 ` #` + 话题关键词**：将光标移到 contenteditable div 末尾，用 `execCommand('insertText')` 输入空格 + `#` + 关键词
2. **等待弹窗出现**：等待 2-2.5 秒，小红书会弹出话题建议列表
3. **点击匹配的话题建议项**：在弹窗中查找匹配的话题项并点击
4. **等待话题插入**：等待 2 秒，话题被插入为 `tiptap-topic` 标签

```python
topics = ["话题1", "话题2", "话题3"]  # 2-4 个话题

for topic in topics:
    topic_json = json.dumps(topic, ensure_ascii=False)

    # 1. 在正文末尾输入空格 + # + 话题关键词
    cmd_id += 1
    await send_cdp(ws, cmd_id, "Runtime.evaluate", {
        "expression": f"""
        (function() {{
            var divs = document.querySelectorAll('[contenteditable=true]');
            for (var i = 0; i < divs.length; i++) {{
                if (divs[i].textContent.trim().length > 0) {{
                    divs[i].focus();
                    var range = document.createRange();
                    range.selectNodeContents(divs[i]);
                    range.collapse(false);
                    var sel = window.getSelection();
                    sel.removeAllRanges();
                    sel.addRange(range);
                    document.execCommand('insertText', false, ' #');
                    document.execCommand('insertText', false, {topic_json});
                    return 'TYPED';
                }}
            }}
            return 'NO_DIV';
        }})()
        """
    })
    await asyncio.sleep(2.5)  # 2. 等待弹窗出现

    # 3. 在弹窗中查找并点击匹配的话题建议项
    cmd_id += 1
    await send_cdp(ws, cmd_id, "Runtime.evaluate", {
        "expression": f"""
        (function() {{
            var topicText = {topic_json};
            var allDivs = document.querySelectorAll('div');
            var candidates = [];
            for (var i = 0; i < allDivs.length; i++) {{
                var d = allDivs[i];
                var rect = d.getBoundingClientRect();
                var style = window.getComputedStyle(d);
                if (rect.width > 100 && rect.height > 30 && rect.height < 600 &&
                    (style.position === 'absolute' || style.position === 'fixed' ||
                     parseInt(style.zIndex) > 10)) {{
                    var children = d.querySelectorAll('div, span, li, a, p');
                    for (var j = 0; j < children.length; j++) {{
                        var c = children[j];
                        var cRect = c.getBoundingClientRect();
                        var cText = c.textContent.trim();
                        if (cRect.width > 50 && cRect.height > 15 &&
                            cRect.height < 80 && cText.length > 0 &&
                            cText.length < 50 && c.children.length <= 2) {{
                            var score = 0;
                            if (cText === topicText) score = 100;
                            else if (cText.indexOf(topicText) >= 0 && cText.indexOf('#') >= 0) score = 90;
                            else if (cText.indexOf(topicText) >= 0) score = 70;
                            else if (cText.indexOf('#') >= 0 && cText.length < 30) score = 40;
                            if (score > 0) candidates.push({{el: c, score: score, text: cText}});
                        }}
                    }}
                }}
            }}
            candidates.sort(function(a, b) {{ return b.score - a.score; }});
            if (candidates.length > 0) {{
                candidates[0].el.scrollIntoView({{block: 'center'}});
                candidates[0].el.click();
                return 'CLICKED: ' + candidates[0].text.substring(0, 30);
            }}
            return 'NO_MATCH';
        }})()
        """
    })
    await asyncio.sleep(2)  # 4. 等待话题插入
```

**话题选择要点**：
- 建议添加 **2-4 个话题**，选择与笔记内容相关且浏览量较高的话题
- 话题之间用**空格分隔**（` #` 前缀含空格），**不要换行**
- 弹窗中的话题项包含话题名和浏览量信息（如 `#BBA降价 50.2万浏览`），通过评分匹配最相关项
- 选中后话题被插入为 `<a class="tiptap-topic" data-topic="{id,link,name}" contenteditable="false">#话题名</a>` 格式
- 如果弹窗未出现，可尝试重新输入 ` #` + 关键词触发

#### 第6步：发布笔记

```javascript
(function() {
    var btn = document.querySelector('xhs-publish-btn');
    if (btn) {
        if (typeof btn._onPublish === 'function') {
            btn._onPublish();
            return 'PUBLISH_OK';
        }
        return 'BTN_NO_METHOD';
    }
    // 备用：找文本为「发布」的按钮
    var all = document.querySelectorAll('button, div, span');
    for (var i = 0; i < all.length; i++) {
        if (all[i].textContent.trim() === '发布') {
            all[i].click();
            return 'CLICKED_PUBLISH';
        }
    }
    return 'NO_BTN';
})()
```

**为什么用 `_onPublish()`**：`<xhs-publish-btn>` 是 Vue 空占位组件，没有内联 DOM、没有子节点、没有 shadowRoot。在其上 dispatchEvent 也无法触发 Vue 的事件系统。`_onPublish` 是 Vue 实例暴露的原始方法。

#### 第7步：验证发布结果

```python
await asyncio.sleep(5)
final_url = await evaluate(ws, cmd_id, "document.location.href")
if final_url and ("success" in final_url or "note-manager" in final_url):
    print("🎉 笔记发布成功！")
else:
    print(f"📌 当前URL: {final_url}")
```

---

## 二、查看与回复评论

### 第1步：导航到通知中心

```python
await send_cdp(ws, 1, "Page.navigate",
    {"url": "https://www.xiaohongshu.com/notification"})
await asyncio.sleep(7)  # 等待页面加载
```

### 第2步：切换到「评论和@」标签 ⚠️ 关键步骤

**通知页面默认显示的是「赞和收藏」标签，必须手动切换到「评论和@」才能看到评论列表。**

```javascript
(function() {
    var tabs = document.querySelectorAll('.tab-item');
    for (var i = 0; i < tabs.length; i++) {
        var t = tabs[i].textContent.trim();
        if (t.indexOf('评论') >= 0) {
            tabs[i].scrollIntoView({block: 'center'});
            tabs[i].click();
            return 'SWITCHED';
        }
    }
    // 备用：遍历所有元素
    var all = document.querySelectorAll('div, span, a');
    for (var i = 0; i < all.length; i++) {
        if (all[i].textContent.trim() === '评论和@') {
            all[i].click();
            return 'SWITCHED_FALLBACK';
        }
    }
    return 'NOT_FOUND';
})()
```

切换后等待 3-4 秒。

### 第3步：提取评论列表

通过 `.container` 元素提取评论：

```javascript
(function() {
    var cs = document.querySelectorAll('.container');
    var r = [];
    for (var i = 0; i < cs.length; i++) {
        var text = cs[i].textContent.trim();
        r.push({
            idx: i,
            text: text.substring(0, 300)
        });
    }
    return JSON.stringify(r);
})()
```

评论文本结构示例：
```
Jjjun你的好友评论了你的笔记23分钟前偷的图吧 回复
```

各段含义：
1. **用户名**（如 `Jjjun`）
2. **关系**（如 `你的好友`）
3. **类型+时间**（如 `评论了你的笔记23分钟前`）
4. **评论内容**（如 `偷的图吧`）
5. **`回复`** 按钮标记

也可以用 `document.createTreeWalker` 精确定位评论节点：

```javascript
(function() {
    var results = [];
    var tw = document.createTreeWalker(document.body, 4, null, false);
    var n;
    while (n = tw.nextNode()) {
        var text = n.textContent.trim();
        if (text.indexOf('评论了你的笔记') >= 0) {
            var parent = n.parentElement;
            for (var d = 0; d < 5 && parent; d++) {
                if (parent.textContent.trim().length > 30) {
                    results.push(parent.textContent.trim());
                    break;
                }
                parent = parent.parentElement;
            }
        }
    }
    return JSON.stringify(results);
})()
```

### 第4步：筛选新评论

- `"刚刚"`、`"X分钟前"` — 近期评论（未回复）
- `"X小时前"`、日期（如 `"06-30"`）— 较早评论
- 含 `"回复了你的评论"` — 已回复过的对话，跳过

### 第5步：回复评论 ⚠️ 关键步骤（2026-07-30 成功实践验证）

**查看到新评论后，可通过以下流程逐条回复。** 回复框是 Vue 受控的 `<textarea>` 组件，直接赋值 `.value` 不会触发响应式更新，必须使用**原生 value setter**。

#### 回复流程概览

```
对每条待回复评论：
  ├── 5.1 定位评论容器，点击「回复」按钮
  ├── 5.2 在弹出的 textarea 中输入回复内容（原生 value setter）
  └── 5.3 点击「发送」按钮提交回复
```

#### 5.1 点击「回复」按钮

通过评论内容关键词定位评论容器，在容器内找到「回复」按钮并点击：

```python
keyword_json = json.dumps(comment_keyword, ensure_ascii=False)  # 如 "挺好的"

cmd_id += 1
r = await evaluate(ws, cmd_id, f"""
    (function() {{
        var keyword = {keyword_json};
        var allDivs = document.querySelectorAll('div');
        for (var i = 0; i < allDivs.length; i++) {{
            var d = allDivs[i];
            var text = d.textContent.trim();
            // 找到包含评论关键词和「回复」按钮的容器
            if (text.indexOf(keyword) >= 0 && text.indexOf('回复') >= 0 && text.length < 200) {{
                var allChildren = d.querySelectorAll('div, span, a, button');
                for (var j = 0; j < allChildren.length; j++) {{
                    var c = allChildren[j];
                    if (c.textContent.trim() === '回复' && c.children.length === 0) {{
                        c.scrollIntoView({{block: 'center'}});
                        c.click();
                        return 'CLICKED_REPLY';
                    }}
                }}
            }}
        }}
        // 备用：遍历所有「回复」文本元素，向上找父容器匹配关键词
        var all = document.querySelectorAll('div, span, a, button');
        for (var i = 0; i < all.length; i++) {{
            if (all[i].textContent.trim() === '回复' && all[i].children.length === 0) {{
                var parent = all[i].parentElement;
                for (var d = 0; d < 3 && parent; d++) {{
                    if (parent.textContent.indexOf(keyword) >= 0) {{
                        all[i].scrollIntoView({{block: 'center'}});
                        all[i].click();
                        return 'CLICKED_REPLY_FALLBACK';
                    }}
                    parent = parent.parentElement;
                }}
            }}
        }}
        return 'REPLY_BTN_NOT_FOUND';
    }})()
""")
await asyncio.sleep(2)  # 等待回复框出现
```

**关键点**：
- 用评论内容的关键词（如 `"挺好的"`）定位评论容器
- 优先点击 `children.length === 0` 的最内层「回复」元素
- 容器文本长度限制 `< 200` 避免匹配到外层大容器
- 点击后等待 2 秒让回复框弹出

#### 5.2 输入回复内容

回复框是 Vue 受控的 `<textarea>`，必须使用**原生 value setter** + `dispatchEvent`：

```python
reply_json = json.dumps(reply_text, ensure_ascii=False)  # 如 "谢谢喜欢～"

cmd_id += 1
r = await evaluate(ws, cmd_id, f"""
    (function() {{
        var replyText = {reply_json};
        // 优先找 textarea
        var textareas = document.querySelectorAll('textarea');
        for (var i = 0; i < textareas.length; i++) {{
            var t = textareas[i];
            var rect = t.getBoundingClientRect();
            if (rect.width > 100 && rect.height > 20) {{
                t.focus();
                var ns = Object.getOwnPropertyDescriptor(
                    window.HTMLTextAreaElement.prototype, 'value'
                ).set;
                ns.call(t, replyText);
                t.dispatchEvent(new Event('input', {{bubbles: true}}));
                t.dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'TEXTAREA_OK';
            }}
        }}
        // 备用：找 contenteditable div
        var divs = document.querySelectorAll('[contenteditable=true]');
        for (var i = 0; i < divs.length; i++) {{
            var d = divs[i];
            var rect = d.getBoundingClientRect();
            if (rect.width > 100 && rect.height > 20) {{
                d.focus();
                var sel = window.getSelection();
                sel.selectAllChildren(d);
                document.execCommand('insertText', false, replyText);
                return 'CONTENTEDITABLE_OK';
            }}
        }}
        return 'INPUT_NOT_FOUND';
    }})()
""")
await asyncio.sleep(1.5)
```

**关键点**：
- 使用 `HTMLTextAreaElement.prototype` 的原生 value setter（非直接 `.value = ...`）
- 必须同时 dispatch `input` 和 `change` 事件触发 Vue 响应式更新
- 通过 `getBoundingClientRect()` 过滤可见的 textarea（`width > 100 && height > 20`）
- 备用方案：如果是 contenteditable div，用 `execCommand('insertText')`

#### 5.3 点击「发送」按钮

```python
cmd_id += 1
r = await evaluate(ws, cmd_id, """
    (function() {
        var all = document.querySelectorAll('div, span, button, a');
        var candidates = [];
        for (var i = 0; i < all.length; i++) {
            var el = all[i];
            var text = el.textContent.trim();
            if ((text === '发送' || text === '提交' || text === '回复') && el.children.length === 0) {
                var rect = el.getBoundingClientRect();
                if (rect.width > 20 && rect.height > 15) {
                    candidates.push(el);
                }
            }
        }
        if (candidates.length > 0) {
            candidates[candidates.length - 1].scrollIntoView({block: 'center'});
            candidates[candidates.length - 1].click();
            return 'SENT';
        }
        return 'SEND_BTN_NOT_FOUND';
    })()
""")
await asyncio.sleep(3)  # 等待回复提交完成
```

**关键点**：
- 发送按钮可能是「发送」「提交」或「回复」文本，需全部匹配
- 取最后一个匹配的候选按钮（`candidates[candidates.length - 1]`），避免误点评论列表中的「回复」
- 通过 `getBoundingClientRect()` 过滤可见按钮

#### 回复策略建议

| 评论类型 | 回复策略 | 示例 |
|----------|----------|------|
| 简单赞美（"挺好的""喜欢"） | 简短感谢 + 引导互动 | "谢谢喜欢～你也有类似回忆吗" |
| 观点讨论（"QQ功能更全"） | 认同/补充 + 延伸话题 | "确实！QQ空间、QQ秀都是回忆啊" |
| 情感共鸣（"一代人的青春"） | 认同 + 情感呼应 | "没错，一代人的青春" |
| 提问类（"怎么做到的"） | 直接回答 + 鼓励 | "主要是坚持，你也可以的！" |
| 负面/争议 | 理性回应或忽略 | 视情况而定，避免争论 |

---

## 三、常见问题处理

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| `objectId` 失效 | WebSocket 断开后重新连接 | 重新 `Runtime.evaluate` 获取新 objectId |
| 发布按钮点击无效 | `xhs-publish-btn` 是 Vue 空占位 | 调用 `_onPublish()` 而非 click |
| 标题输入无效 | Vue 受控组件 | 使用原生 value setter + dispatchEvent |
| 正文填不进去 | `execCommand` 未正确聚焦 | 先 `focus()` + `selectAllChildren()` |
| 正文出现 `\n` 字面文本 | JSON 转义问题 | 用 `json.dumps(text, ensure_ascii=False)` 传递 |
| 看不到评论列表 | 默认显示「赞和收藏」标签 | 必须先点击切换到「评论和@」标签 |
| 回复框填不了 | textarea 是 Vue 受控组件 | 用 `execCommand('insertText')` 而非 `.value = ...` |
| Chrome 连不上 | 远程调试端口未启动 | 启动 Chrome：`google-chrome --remote-debugging-port=9222` |
| 风控拦截/滑块验证码 | 自动化时序或指纹被识别 | RiskDetector 返回 `RISK_DETECTED` 后立即暂停，等待人工处理或换时段重试；检查每步是否加了 `random_delay` |
| 发布被拒/操作无响应 | 达到会话操作上限 | `SessionLimiter` 达上限（默认发布 3 篇、回复 10 条）自动停止，如需调整改 `constraints.json` |
| 图片未找到/上传失败 | 未执行热点搜索前置步骤或路径错误 | 先执行 `hot_topic_search` 搜索下载热点图片，确认路径正确 |
| 网络图片下载失败 | 防盗链/URL 过期/图片服务器限制 | 换用其他搜索引擎（Bing → 百度）或来源；或让用户确认换话题 |
| 热点图片数量不足 4 张 | 搜索结果不够或关键词不精确 | 换用不同的搜索源或更具体的关键词重新搜索 |
| 图片来自 AI 而非网络搜索 | 流程中未正确执行前置步骤 | 检查是否跳过了 Step 0，图片必须来自 Bing/百度图片搜索等公开来源 |
| 话题标签不可跳转 | 在正文中直接写了 `#话题名` 纯文本 | 通过第 5.5 步 `#` 弹窗交互添加话题，不写纯文本 |
| 话题弹窗未出现 | 输入 `#` 后等待时间不足或光标未正确定位 | 确保光标在 contenteditable div 末尾，等待 2.5 秒让弹窗加载 |
| 话题之间换行排列 | 输入时用了 `\n#` 换行符 | 用空格分隔：输入 ` #`（空格+井号）而非 `\n#` |
| 弹窗中找不到匹配话题 | 话题关键词太冷门或弹窗加载慢 | 换用更热门的关键词，或增加等待时间后重试 |
| 话题选择点击无效 | 点击的元素不是话题建议项 | 确认点击的是弹窗中含话题名+浏览量的 `.item` 元素 |
| 回复按钮找不到 | 评论容器定位不准或文本长度限制过严 | 放宽 `text.length < 200` 限制，或用备用的向上遍历父容器方案 |
| 回复框填不进去 | textarea 是 Vue 受控组件 | 用原生 value setter (`HTMLTextAreaElement.prototype`) + dispatchEvent `input` 和 `change` |
| 回复发送按钮点错 | 误点了评论列表中的「回复」而非发送框的「发送」 | 取最后一个匹配候选按钮 `candidates[candidates.length - 1]` |
| 回复后评论仍显示未回复 | 页面未刷新或回复提交中 | 发送后等待 3 秒，必要时刷新通知页重新检查 |
| 多条评论回复串扰 | 上一条回复的 textarea 未关闭 | 每条回复间等待 3 秒，确保回复框关闭后再处理下一条 |

---

## 脚本文件

| 文件 | 说明 |
|------|------|
| `scripts/run.py` | **统一入口**：`python run.py check` 环境自检（Windows 用 `python`，Linux/macOS 可用 `python3`）；`python run.py publish --photos ... --title ... --body ... --topics ...` 参数化发布图文笔记（已内置防风控：指纹/随机延迟/上限/熔断/原生点击；已内置标签页健康探测与 CDP 重试） |
| `scripts/anti_risk.py` | 防风控模块：随机延迟 / 会话上限 / 风控熔断 / 指纹伪装 / 原生点击 |
| `constraints.json` | 防风控参数配置（发布/回复上限、jitter、风控检测关键词） |
| `tests/test_anti_risk.py` | 防风控模块单元测试（`python3 -m pytest xiaohongshu_workflow/tests/test_anti_risk.py`） |
| `scripts/check_publish.py` | 发布结果检查与重试脚本 |
| `scripts/reply_comments.py` | 回复评论完整脚本（含定位评论、输入回复、发送） |
| `scripts/send_code.py` | 验证码处理辅助脚本 |
| `scripts/send_sms_v2.py` | 短信验证码发送辅助脚本（v2） |
| `scripts/archive/` | 13 个发布流程历史迭代脚本归档（含 3 个仅 Windows 的 .ps1），不推荐使用，详见 `scripts/archive/README.md` |

---

## 完整发布脚本模板（含热点搜索前置步骤）

```python
#!/usr/bin/env python3
"""
小红书发布笔记完整脚本（含热点搜索前置步骤）

注意：
- 第 0 步：先搜索热点话题 → 用户选材 → 搜索热点相关公开图片
- 第 1-7 步：使用选定的话题和图片，通过 CDP 发布
- 图片优先使用网络公开搜索到的热点相关图片（非 AI 生图）
"""
import json, time, urllib.request, os, re
from websocket import create_connection

# ===== 配置 =====
# 第 0 步完成后填充以下变量
PHOTOS = []          # 由热点图片搜索步骤填充（网络公开图片）
TITLE = ""           # 由用户选择的话题填充
BODY = ""            # 由用户选择的话题背景填充（不含 # 话题标签）
SELECTED_TOPIC = ""  # 用户选中的热点话题
TOPICS = []          # 话题标签列表（2-4 个，通过 # 弹窗添加，如 ["BBA降价", "汽车降价", "买车攻略"]）

# ===== CDP 工具 =====
def get_tabs():
    resp = urllib.request.urlopen("http://127.0.0.1:9222/json")
    return json.loads(resp.read().decode())

def send_cmd(ws, cmd_id, method, params=None):
    cmd = {"id": cmd_id, "method": method}
    if params: cmd["params"] = params
    ws.send(json.dumps(cmd))
    for _ in range(60):
        resp = ws.recv()
        data = json.loads(resp)
        if "id" in data and data["id"] == cmd_id:
            return data
    return {"error": "timeout"}

def main():
    # 1. 连接
    tabs = get_tabs()
    target = None
    for tab in tabs:
        if "publish" in tab.get("url", ""):
            target = tab; break
    if not target:
        for tab in tabs:
            if "creator.xiaohongshu.com" in tab.get("url", ""):
                target = tab; break
    ws_url = target["webSocketDebuggerUrl"]
    ws = create_connection(ws_url, timeout=30)
    cmd_id = 0

    # 2. 切换到上传图文
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function(){
            var all = document.querySelectorAll('div, span, li, a, button');
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='上传图文' && all[i].children.length===0){
                    all[i].click();return 'OK';
                }
            }
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='上传图文'){
                    all[i].click();return 'OK_F';
                }
            }
            return 'NO';
        })()
    """})
    time.sleep(3)

    # 3. 上传照片
    cmd_id += 1
    r = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload"
    })
    obj_id = r.get("result",{}).get("result",{}).get("objectId","")
    if obj_id:
        cmd_id += 1
        send_cmd(ws, cmd_id, "DOM.setFileInputFiles",
            {"objectId": obj_id, "files": PHOTOS})
        print("✅ 上传照片成功")
    time.sleep(4)

    # 4. 填写标题
    title_safe = TITLE.replace('"', '\\"')
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function(){{
            var inputs = document.querySelectorAll('input');
            for(var i=0;i<inputs.length;i++){{
                var p=inputs[i].placeholder||'';
                if(p.indexOf('标题')>=0){{
                    var ns=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
                    ns.call(inputs[i],'{title_safe}');
                    inputs[i].dispatchEvent(new Event('input',{{bubbles:true}}));
                    inputs[i].dispatchEvent(new Event('change',{{bubbles:true}}));
                    return 'OK';
                }}
            }}
            return 'NO';
        }})()
    """})
    time.sleep(1)

    # 5. 填写正文（不含话题标签，话题由 5.5 步弹窗添加）
    body_json = json.dumps(BODY, ensure_ascii=False)
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function(){{
            var t={body_json};
            var divs=document.querySelectorAll('[contenteditable=true]');
            for(var i=0;i<divs.length;i++){{
                if(divs[i].textContent.trim().length===0){{
                    divs[i].focus();
                    var sel=window.getSelection();
                    sel.selectAllChildren(divs[i]);
                    document.execCommand('insertText',false,t);
                    return 'OK';
                }}
            }}
            return 'NO';
        }})()
    """})
    time.sleep(2)

    # 5.5 通过 # 弹窗添加话题标签（2-4 个话题，空格分隔不换行）
    TOPICS = ["话题1", "话题2", "话题3"]  # 替换为实际话题
    for topic in TOPICS:
        topic_json = json.dumps(topic, ensure_ascii=False)
        # 输入 # + 话题关键词
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
            (function(){{
                var divs=document.querySelectorAll('[contenteditable=true]');
                for(var i=0;i<divs.length;i++){{
                    if(divs[i].textContent.trim().length>0){{
                        divs[i].focus();
                        var range=document.createRange();
                        range.selectNodeContents(divs[i]);
                        range.collapse(false);
                        var sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);
                        document.execCommand('insertText',false,' #');
                        document.execCommand('insertText',false,{topic_json});
                        return 'TYPED';
                    }}
                }}
                return 'NO_DIV';
            }})()
        """})
        time.sleep(2.5)  # 等待弹窗出现
        # 点击弹窗中匹配的话题建议项
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
            (function(){{
                var topicText={topic_json};
                var allDivs=document.querySelectorAll('div');
                var candidates=[];
                for(var i=0;i<allDivs.length;i++){{
                    var d=allDivs[i];var rect=d.getBoundingClientRect();var style=window.getComputedStyle(d);
                    if(rect.width>100&&rect.height>30&&rect.height<600&&(style.position==='absolute'||style.position==='fixed'||parseInt(style.zIndex)>10)){{
                        var children=d.querySelectorAll('div,span,li,a,p');
                        for(var j=0;j<children.length;j++){{
                            var c=children[j];var cRect=c.getBoundingClientRect();var cText=c.textContent.trim();
                            if(cRect.width>50&&cRect.height>15&&cRect.height<80&&cText.length>0&&cText.length<50&&c.children.length<=2){{
                                var score=0;
                                if(cText===topicText)score=100;
                                else if(cText.indexOf(topicText)>=0&&cText.indexOf('#')>=0)score=90;
                                else if(cText.indexOf(topicText)>=0)score=70;
                                else if(cText.indexOf('#')>=0&&cText.length<30)score=40;
                                if(score>0)candidates.push({{el:c,score:score,text:cText}});
                            }}
                        }}
                    }}
                }}
                candidates.sort(function(a,b){{return b.score-a.score;}});
                if(candidates.length>0){{candidates[0].el.scrollIntoView({{block:'center'}});candidates[0].el.click();return 'CLICKED';}}
                return 'NO_MATCH';
            }})()
        """})
        time.sleep(2)  # 等待话题插入

    # 6. 发布
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function(){
            var btn=document.querySelector('xhs-publish-btn');
            if(btn && typeof btn._onPublish==='function'){
                btn._onPublish();return 'OK';
            }
            var all=document.querySelectorAll('button,div,span');
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='发布'){all[i].click();return 'OK_F';}
            }
            return 'NO';
        })()
    """})
    time.sleep(5)

    # 7. 验证
    cmd_id += 1
    url = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.location.href",
        "returnByValue": True
    })
    final = url.get("result",{}).get("result",{}).get("value","")
    if "success" in final or "note-manager" in final:
        print("🎉 笔记发布成功！")
    else:
        print(f"📌 URL: {final}")
    ws.close()

if __name__ == "__main__":
    main()
```

---

## 完整评论回复脚本模板

```python
#!/usr/bin/env python3
"""
小红书评论回复完整脚本

流程：
1. 导航到通知中心
2. 切换到「评论和@」标签
3. 逐条评论：点击「回复」→ 输入回复内容 → 点击「发送」
"""
import asyncio, json, urllib.request
import websockets

# ===== 配置 =====
# 每条评论的回复映射：keyword 为评论内容关键词，reply 为回复文本
REPLIES = [
    {"keyword": "评论关键词1", "reply": "回复内容1"},
    {"keyword": "评论关键词2", "reply": "回复内容2"},
]

# ===== CDP 工具 =====
async def send_cdp(ws, msg_id, method, params=None):
    cmd = {"id": msg_id, "method": method}
    if params:
        cmd["params"] = params
    await ws.send(json.dumps(cmd))
    await asyncio.sleep(1.0)
    for _ in range(10):
        try:
            resp = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(resp)
            if data.get("id") == msg_id:
                return data
        except (asyncio.TimeoutError, json.JSONDecodeError):
            continue
    return {"id": msg_id, "result": {"result": {"value": None}}}

async def evaluate(ws, msg_id, js_code):
    result = await send_cdp(ws, msg_id, "Runtime.evaluate", {
        "expression": js_code, "returnByValue": True
    })
    try:
        return result["result"]["result"]["value"]
    except (KeyError, TypeError):
        return result

# ===== 主流程 =====
async def main():
    url = "http://127.0.0.1:9222/json"
    with urllib.request.urlopen(url, timeout=5) as resp:
        tabs = json.loads(resp.read().decode())

    target = None
    for tab in tabs:
        if tab.get("type") == "page" and "xiaohongshu" in tab.get("url", ""):
            target = tab; break
    if not target:
        for tab in tabs:
            if tab.get("type") == "page":
                target = tab; break

    ws_url = target["webSocketDebuggerUrl"]
    cmd_id = 0

    async with websockets.connect(ws_url, max_size=2**20) as ws:
        # 1. 导航到通知中心
        cmd_id += 1
        await send_cdp(ws, cmd_id, "Page.navigate",
            {"url": "https://www.xiaohongshu.com/notification"})
        await asyncio.sleep(8)

        # 2. 切换到「评论和@」标签
        cmd_id += 1
        await evaluate(ws, cmd_id, """
            (function() {
                var tabs = document.querySelectorAll('.tab-item');
                for (var i = 0; i < tabs.length; i++) {
                    if (tabs[i].textContent.trim().indexOf('评论') >= 0) {
                        tabs[i].click(); return 'SWITCHED';
                    }
                }
                var all = document.querySelectorAll('div, span, a');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '评论和@') {
                        all[i].click(); return 'SWITCHED_F';
                    }
                }
                return 'NOT_FOUND';
            })()
        """)
        await asyncio.sleep(4)

        # 3. 逐条回复
        for i, item in enumerate(REPLIES):
            keyword_json = json.dumps(item["keyword"], ensure_ascii=False)
            reply_json = json.dumps(item["reply"], ensure_ascii=False)

            # 3.1 点击回复按钮
            cmd_id += 1
            await evaluate(ws, cmd_id, f"""
                (function() {{
                    var keyword = {keyword_json};
                    var allDivs = document.querySelectorAll('div');
                    for (var i = 0; i < allDivs.length; i++) {{
                        var d = allDivs[i]; var text = d.textContent.trim();
                        if (text.indexOf(keyword) >= 0 && text.indexOf('回复') >= 0 && text.length < 200) {{
                            var children = d.querySelectorAll('div, span, a, button');
                            for (var j = 0; j < children.length; j++) {{
                                if (children[j].textContent.trim() === '回复' && children[j].children.length === 0) {{
                                    children[j].scrollIntoView({{block: 'center'}}); children[j].click();
                                    return 'CLICKED_REPLY';
                                }}
                            }}
                        }}
                    }}
                    return 'NOT_FOUND';
                }})()
            """)
            await asyncio.sleep(2)

            # 3.2 输入回复内容
            cmd_id += 1
            await evaluate(ws, cmd_id, f"""
                (function() {{
                    var replyText = {reply_json};
                    var textareas = document.querySelectorAll('textarea');
                    for (var i = 0; i < textareas.length; i++) {{
                        var t = textareas[i]; var rect = t.getBoundingClientRect();
                        if (rect.width > 100 && rect.height > 20) {{
                            t.focus();
                            var ns = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
                            ns.call(t, replyText);
                            t.dispatchEvent(new Event('input', {{bubbles: true}}));
                            t.dispatchEvent(new Event('change', {{bubbles: true}}));
                            return 'TEXTAREA_OK';
                        }}
                    }}
                    return 'NOT_FOUND';
                }})()
            """)
            await asyncio.sleep(1.5)

            # 3.3 发送回复
            cmd_id += 1
            await evaluate(ws, cmd_id, """
                (function() {
                    var all = document.querySelectorAll('div, span, button, a');
                    var candidates = [];
                    for (var i = 0; i < all.length; i++) {
                        var text = all[i].textContent.trim();
                        if ((text === '发送' || text === '提交' || text === '回复') && all[i].children.length === 0) {
                            var rect = all[i].getBoundingClientRect();
                            if (rect.width > 20 && rect.height > 15) candidates.push(all[i]);
                        }
                    }
                    if (candidates.length > 0) {
                        candidates[candidates.length - 1].click(); return 'SENT';
                    }
                    return 'NOT_FOUND';
                })()
            """)
            await asyncio.sleep(3)
            print(f"✅ 评论 {i+1} 回复完成")

        print("🎉 所有评论回复完成！")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 输出格式（固定产物）

1. **场景 A（发布）**：明确反馈发布结果——成功（附笔记 URL）或失败（附原因与当前页面状态）。中间产物为 `~/image/` 下已下载的热点配图清单。
2. **场景 B（评论）**：结构化列出「已回复的评论」（评论内容 → 回复内容），未回复的剩余评论标注原因。
3. **未确认项**：缺失或无法验证的信息（如图片路径、标题字数、评论加载失败）显式标注「待确认」，不编造。
4. **任务完成**：结构化字段必填（见下节）。

## 任务收尾（必做）

业务动作完成后：输出人类可读摘要 → 提交结构化完成记录：

```json
{
  "result_text": "<一句话总结：如「已发布图文笔记《xxx》（URL），使用 4 张热点配图」>",
  "actions": ["热点搜索与配图", "上传图文", "填写标题", "填写正文", "添加话题", "发布"],
  "conclusion": "<结论：如「发布成功，风控正常」>",
  "artifacts": ["https://www.xiaohongshu.com/explore/xxx", "~/image/hot_photo_1.jpg"],
  "reply_count": "<场景B：已回复评论数>"
}
```

**立即结束，不继续思考或等待输入。**

## 参考文件清单

| 文件 | 用途 | 先读 |
|------|------|------|
| `references/runbook.md` | **执行走查表：两场景逐步命令照抄 + 排查速查** | ⭐ 最先 |
| `scripts/run.py` | 统一入口：检查环境、可选发布/回复、返回码 4=风控 | 与脚本文件清单搭配 |
| `scripts/anti_risk.py` | 防风控五项能力实现（随机延迟/上限/熔断/指纹/原生点击） | 启动即读 |
| `scripts/archive/publish_note.py` | 发布流程参考脚本 | 场景 A 时 |
| `evolution/constraints.md#ev_7fa609ae` | 标题 ≤20 字硬约束 | 写标题前 |
| `evolution/troubleshooting.md#ev_82da2c34` | 按 container 索引精确定位评论/避免误点发送 | 场景 B 时 |
| `evolution/workflow.md#ev_35526f09` | 只回复未回复过的评论，排除已回复对话 | 场景 B 时 |

## Best Practices（演进区）

> 实践经验沉淀区。新增经验请同步更新 `evolution/constraints.md` 并追加 `evolutions.json` 条目（见 README 的演进协议）。演进策略来自 issue-17 的历史 episode。

<!-- evolution-index-start -->
## Evolution Experiences

Use this section as an index of lessons learned from previous executions. Before applying this skill, check whether the current task matches any listed experience summary. If it matches, read the linked detail section first and use the guidance while planning and executing the task.

For narrative guidance, read the relevant `evolution/*.md#...` detail section. For reusable helper code, inspect the specific script source under `scripts/` before adapting or running it. Scripts are implementation aids, not mandatory steps.

This skill has accumulated **4** evolution experiences (3 body, 1 description).

### Experience Index

| Summary | Type | Score | Detail |
|---------|------|-------|--------|
| 生成小红书笔记标题时，标题字数（含标点和emoji）必须小于20个字，否则超过20字的标题会被截断或导致发布失败 | Constraints | 0.60 | [evolution/constraints.md#ev_7fa609ae](evolution/constraints.md#ev_7fa609ae) |
| 技能描述应识别"回复小红书评论""帮我回复小红书最新的评论"等用户输入，自动触发查看评论和回复评论流程 | Instructions | 0.60 | [evolution/instructions.md#ev_9b3d1eb8](evolution/instructions.md#ev_9b3d1eb8) |
| 回复评论时必须按 container 索引精确定位每条评论，在对应容器内查找回复按钮，发送按钮只匹配"发送/提交"避免误点评论列表中的"回复"按钮，每条回复间清理残留对话框防止串扰 | Troubleshooting | 0.60 | [evolution/troubleshooting.md#ev_82da2c34](evolution/troubleshooting.md#ev_82da2c34) |
| 查看评论时需筛选未回复过的评论，排除已回复的对话，避免重复回复已处理评论 | Workflow | 0.60 | [evolution/workflow.md#ev_35526f09](evolution/workflow.md#ev_35526f09) |

*Last updated: 2026-07-30T03:13:20+00:00*
<!-- evolution-index-end -->
