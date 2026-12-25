#!/usr/bin/env python3
"""
小红书防风控模块（anti_risk）

提供五项核心能力，用于降低自动化操作被风控拦截的概率：
1. random_delay / random_delay_sync     — ±30% 随机延迟（jitter），打乱时序模式
2. SessionLimiter                       — 每会话操作上限（发布≤3/会话、评论回复≤10/会话，可配置）
3. RiskDetector                         — 滑块验证码/风控拦截实时熔断（返回 RISK_DETECTED）
4. setup_fingerprint / _sync            — 浏览器指纹基础伪装（UA / navigator / viewport）
5. native_click / _sync                 — CDP 原生输入事件（Input.dispatchMouseEvent）

API 风格：
- 异步版（主）：`send` 为 async callable `(msg_id, method, params) -> response dict`
- 同步版（_sync 后缀）：`send_cmd` 为现有同步脚本中的 `(ws, cmd_id, method, params) -> response dict`

操作上限与风控检测关键词均可通过 xiaohongshu_workflow/constraints.json 配置。
"""
import asyncio
import json
import os
import random
import time

RISK_DETECTED = "RISK_DETECTED"
STATUS_OK = "OK"

DEFAULT_LIMITS = {
    "max_publish_per_session": 3,
    "max_reply_per_session": 10,
    "jitter_ratio": 0.3,
}

# 滑块验证码/风控拦截检测：CSS 选择器 + 页面文本（均要求元素可见/文本出现）
DEFAULT_RISK_SELECTORS = [
    ".captcha-container",
    "#captcha",
    ".verify-wrap",
    ".slider-captcha",
    "iframe[src*='captcha']",
]
DEFAULT_RISK_TEXTS = [
    "拖动滑块验证",
    "请完成安全验证",
    "滑动验证",
    "安全验证",
    "访问受限",
    "操作频繁",
]

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
DEFAULT_VIEWPORT = {"width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False}


def _constraints_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "constraints.json")


def load_limits(path=None):
    """加载 constraints.json 中的防风控配置，缺省项回退到 DEFAULT_LIMITS。"""
    cfg = dict(DEFAULT_LIMITS)
    p = path or _constraints_path()
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            if isinstance(user_cfg, dict):
                cfg.update({k: user_cfg[k] for k in cfg if k in user_cfg})
                for key in ("risk_selectors", "risk_texts"):
                    if isinstance(user_cfg.get(key), list) and user_cfg[key]:
                        cfg[key] = user_cfg[key]
        except (json.JSONDecodeError, OSError):
            pass
    cfg.setdefault("risk_selectors", list(DEFAULT_RISK_SELECTORS))
    cfg.setdefault("risk_texts", list(DEFAULT_RISK_TEXTS))
    return cfg


def _jitter_value(base_seconds, jitter_ratio):
    """计算随机延迟秒数：base * (1 ± jitter_ratio)。"""
    if base_seconds <= 0:
        return 0.0
    ratio = abs(jitter_ratio)
    return random.uniform(base_seconds * (1 - ratio), base_seconds * (1 + ratio))


async def random_delay(base_seconds, jitter_ratio=0.3):
    """异步随机延迟：等待 base*(1±jitter) 秒，返回实际等待秒数。"""
    delay = _jitter_value(base_seconds, jitter_ratio)
    if delay > 0:
        await asyncio.sleep(delay)
    return delay


def random_delay_sync(base_seconds, jitter_ratio=0.3):
    """同步随机延迟（用于 websocket-client 同步脚本），返回实际等待秒数。"""
    delay = _jitter_value(base_seconds, jitter_ratio)
    if delay > 0:
        time.sleep(delay)
    return delay


class SessionLimiter:
    """每会话操作计数器：发布/评论回复达到上限后拒绝继续操作。"""

    def __init__(self, limits=None):
        cfg = limits if isinstance(limits, dict) else load_limits()
        self.max_publish = int(cfg.get("max_publish_per_session", 3))
        self.max_reply = int(cfg.get("max_reply_per_session", 10))
        self._counts = {"publish": 0, "reply": 0}

    @property
    def publish_count(self):
        return self._counts["publish"]

    @property
    def reply_count(self):
        return self._counts["reply"]

    def check_publish_limit(self):
        """返回 (allowed, remaining)。达到上限后 allowed=False。"""
        remaining = max(self.max_publish - self._counts["publish"], 0)
        return (self._counts["publish"] < self.max_publish, remaining)

    def check_reply_limit(self):
        """返回 (allowed, remaining)。达到上限后 allowed=False。"""
        remaining = max(self.max_reply - self._counts["reply"], 0)
        return (self._counts["reply"] < self.max_reply, remaining)

    def increment(self, action):
        """操作计数 +1（action: 'publish' / 'reply'），返回新的计数。"""
        if action not in self._counts:
            raise ValueError("action must be 'publish' or 'reply'")
        self._counts[action] += 1
        return self._counts[action]


def _risk_detect_js(selectors, texts):
    """构造风控检测 JS：选择器命中（可见）或正文文本命中即判定风控页面。"""
    return (
        "(function() {\n"
        "    var selectors = %s;\n"
        "    for (var i = 0; i < selectors.length; i++) {\n"
        "        try {\n"
        "            var el = document.querySelector(selectors[i]);\n"
        "            if (el && el.offsetParent !== null) return true;\n"
        "        } catch (e) {}\n"
        "    }\n"
        "    var texts = %s;\n"
        "    var body = document.body ? (document.body.innerText || '') : '';\n"
        "    for (var j = 0; j < texts.length; j++) {\n"
        "        if (body.indexOf(texts[j]) >= 0) return true;\n"
        "    }\n"
        "    return false;\n"
        "})()"
        % (json.dumps(selectors, ensure_ascii=False), json.dumps(texts, ensure_ascii=False))
    )


class RiskDetector:
    """滑块验证码/风控拦截实时检测。命中返回 RISK_DETECTED，调用方应暂停操作。"""

    def __init__(self, selectors=None, texts=None):
        if selectors is None or texts is None:
            cfg = load_limits()
            selectors = selectors if selectors is not None else cfg["risk_selectors"]
            texts = texts if texts is not None else cfg["risk_texts"]
        self.selectors = list(selectors)
        self.texts = list(texts)
        self.js = _risk_detect_js(self.selectors, self.texts)

    async def check(self, evaluate):
        """异步检测：evaluate 为 async callable (js_code) -> value。返回 RISK_DETECTED / OK。"""
        value = await evaluate(self.js)
        return RISK_DETECTED if value else STATUS_OK

    def check_sync(self, evaluate_sync):
        """同步检测：evaluate_sync 为 callable (js_code) -> value。返回 RISK_DETECTED / OK。"""
        value = evaluate_sync(self.js)
        return RISK_DETECTED if value else STATUS_OK


_NAVIGATOR_OVERRIDE_JS = (
    "Object.defineProperty(navigator, 'webdriver', {get: function() { return undefined; }});\n"
    "Object.defineProperty(navigator, 'plugins', {get: function() { return [1, 2, 3, 4, 5]; }});\n"
    "Object.defineProperty(navigator, 'languages', {get: function() { return ['zh-CN', 'zh', 'en']; }});\n"
)


async def setup_fingerprint(send, msg_id, user_agent=None, viewport=None):
    """
    异步设置浏览器指纹基础伪装：
    - Network.setUserAgentOverride        — UA / platform / acceptLanguage
    - Emulation.setDeviceMetricsOverride  — viewport
    - Page.addScriptToEvaluateOnNewDocument — navigator.webdriver / plugins / languages

    send: async callable (msg_id, method, params) -> response
    返回各命令的响应列表。
    """
    ua = user_agent or DEFAULT_USER_AGENT
    vp = dict(DEFAULT_VIEWPORT)
    if viewport:
        vp.update(viewport)
    responses = []
    responses.append(await send(msg_id, "Network.setUserAgentOverride", {
        "userAgent": ua,
        "acceptLanguage": "zh-CN,zh;q=0.9,en;q=0.8",
        "platform": "Win32",
    }))
    responses.append(await send(msg_id + 1, "Emulation.setDeviceMetricsOverride", {
        "width": int(vp["width"]),
        "height": int(vp["height"]),
        "deviceScaleFactor": vp.get("deviceScaleFactor", 1),
        "mobile": bool(vp.get("mobile", False)),
    }))
    responses.append(await send(msg_id + 2, "Page.addScriptToEvaluateOnNewDocument", {
        "source": _NAVIGATOR_OVERRIDE_JS,
    }))
    return responses


async def native_click(send, msg_id, x, y, press_release_gap=0.05):
    """
    CDP 原生鼠标点击：Input.dispatchMouseEvent（mousePressed + mouseReleased）。
    send: async callable (msg_id, method, params) -> response
    返回 (pressed_resp, released_resp)。
    """
    pressed = await send(msg_id, "Input.dispatchMouseEvent", {
        "type": "mousePressed",
        "x": float(x),
        "y": float(y),
        "button": "left",
        "clickCount": 1,
    })
    await asyncio.sleep(press_release_gap)
    released = await send(msg_id + 1, "Input.dispatchMouseEvent", {
        "type": "mouseReleased",
        "x": float(x),
        "y": float(y),
        "button": "left",
        "clickCount": 1,
    })
    return pressed, released


def setup_fingerprint_sync(send_cmd, ws, cmd_id, user_agent=None, viewport=None):
    """同步版指纹伪装（用于 websocket-client 同步脚本）。
    send_cmd: (ws, cmd_id, method, params) -> response。返回下一个可用 cmd_id。"""
    ua = user_agent or DEFAULT_USER_AGENT
    vp = dict(DEFAULT_VIEWPORT)
    if viewport:
        vp.update(viewport)
    send_cmd(ws, cmd_id, "Network.setUserAgentOverride", {
        "userAgent": ua,
        "acceptLanguage": "zh-CN,zh;q=0.9,en;q=0.8",
        "platform": "Win32",
    })
    send_cmd(ws, cmd_id + 1, "Emulation.setDeviceMetricsOverride", {
        "width": int(vp["width"]),
        "height": int(vp["height"]),
        "deviceScaleFactor": vp.get("deviceScaleFactor", 1),
        "mobile": bool(vp.get("mobile", False)),
    })
    send_cmd(ws, cmd_id + 2, "Page.addScriptToEvaluateOnNewDocument", {
        "source": _NAVIGATOR_OVERRIDE_JS,
    })
    return cmd_id + 3


def native_click_sync(send_cmd, ws, cmd_id, x, y, press_release_gap=0.05):
    """同步版原生点击。send_cmd: (ws, cmd_id, method, params) -> response。返回下一个可用 cmd_id。"""
    send_cmd(ws, cmd_id, "Input.dispatchMouseEvent", {
        "type": "mousePressed",
        "x": float(x),
        "y": float(y),
        "button": "left",
        "clickCount": 1,
    })
    time.sleep(press_release_gap)
    send_cmd(ws, cmd_id + 1, "Input.dispatchMouseEvent", {
        "type": "mouseReleased",
        "x": float(x),
        "y": float(y),
        "button": "left",
        "clickCount": 1,
    })
    return cmd_id + 2
