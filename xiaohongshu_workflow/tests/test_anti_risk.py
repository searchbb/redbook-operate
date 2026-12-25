#!/usr/bin/env python3
"""anti_risk.py 单元测试：随机延迟 / 会话上限 / 风控熔断 / 指纹伪装 / 原生点击。"""
import asyncio
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import anti_risk  # noqa: E402
from anti_risk import (  # noqa: E402
    RISK_DETECTED,
    STATUS_OK,
    RiskDetector,
    SessionLimiter,
    load_limits,
    native_click,
    random_delay,
    random_delay_sync,
    setup_fingerprint,
)


# ---------- 工具：fake send / evaluate ----------

class FakeSend:
    def __init__(self):
        self.calls = []

    async def __call__(self, msg_id, method, params):
        self.calls.append({"id": msg_id, "method": method, "params": params})
        return {"id": msg_id, "result": {}}


# ---------- 随机延迟 ----------

def test_random_delay_sync_within_jitter_range():
    for base in (0.01, 0.02):
        start = time.monotonic()
        actual = random_delay_sync(base, 0.3)
        elapsed = time.monotonic() - start
        assert base * 0.7 - 1e-6 <= actual <= base * 1.3 + 1e-6
        assert elapsed >= actual - 0.005  # 实际确有等待（留 5ms 容差）


def test_random_delay_async_within_jitter_range():
    async def run():
        start = time.monotonic()
        actual = await random_delay(0.01, 0.3)
        elapsed = time.monotonic() - start
        return actual, elapsed

    actual, elapsed = asyncio.run(run())
    assert 0.01 * 0.7 - 1e-6 <= actual <= 0.01 * 1.3 + 1e-6
    assert elapsed >= actual - 0.005


def test_random_delay_zero_base_returns_zero():
    assert asyncio.run(random_delay(0)) == 0.0
    assert random_delay_sync(0) == 0.0


def test_jitter_value_bounds():
    for _ in range(100):
        v = anti_risk._jitter_value(10, 0.3)
        assert 7.0 <= v <= 13.0


# ---------- 会话操作上限 ----------

def test_session_limiter_publish_limit():
    limiter = SessionLimiter({"max_publish_per_session": 3, "max_reply_per_session": 10})
    for i in range(3):
        allowed, remaining = limiter.check_publish_limit()
        assert allowed is True
        assert remaining == 3 - i
        limiter.increment("publish")
    allowed, remaining = limiter.check_publish_limit()
    assert allowed is False
    assert remaining == 0


def test_session_limiter_reply_limit():
    limiter = SessionLimiter({"max_publish_per_session": 3, "max_reply_per_session": 10})
    for _ in range(10):
        assert limiter.check_reply_limit()[0] is True
        limiter.increment("reply")
    assert limiter.check_reply_limit()[0] is False


def test_session_limiter_counts_independent():
    limiter = SessionLimiter()
    limiter.increment("publish")
    limiter.increment("publish")
    assert limiter.publish_count == 2
    assert limiter.reply_count == 0
    assert limiter.check_reply_limit()[0] is True


def test_session_limiter_invalid_action():
    with pytest.raises(ValueError):
        SessionLimiter().increment("delete")


# ---------- constraints.json 配置 ----------

def test_load_limits_defaults():
    cfg = load_limits("/nonexistent/path.json")
    assert cfg["max_publish_per_session"] == 3
    assert cfg["max_reply_per_session"] == 10
    assert cfg["jitter_ratio"] == 0.3
    assert cfg["risk_selectors"] and cfg["risk_texts"]


def test_load_limits_from_file(tmp_path):
    p = tmp_path / "constraints.json"
    p.write_text('{"max_publish_per_session": 5, "max_reply_per_session": 20}', encoding="utf-8")
    cfg = load_limits(str(p))
    assert cfg["max_publish_per_session"] == 5
    assert cfg["max_reply_per_session"] == 20
    assert cfg["jitter_ratio"] == 0.3  # 未配置项回退默认


def test_load_limits_reads_repo_constraints_json():
    cfg = load_limits()
    assert cfg["max_publish_per_session"] == 3
    assert cfg["max_reply_per_session"] == 10


# ---------- 风控检测 ----------

def _run_risk_check(js):
    async def evaluate(js_code):
        assert js_code == js
        return True

    return asyncio.run(RiskDetector().check(evaluate))


def test_risk_detector_detected():
    async def evaluate(js_code):
        return True

    assert asyncio.run(RiskDetector().check(evaluate)) == RISK_DETECTED


def test_risk_detector_ok():
    async def evaluate(js_code):
        return False

    assert asyncio.run(RiskDetector().check(evaluate)) == STATUS_OK


def test_risk_detector_none_treated_as_ok():
    async def evaluate(js_code):
        return None

    assert asyncio.run(RiskDetector().check(evaluate)) == STATUS_OK


def test_risk_detector_sync():
    assert RiskDetector().check_sync(lambda js: True) == RISK_DETECTED
    assert RiskDetector().check_sync(lambda js: False) == STATUS_OK


def test_risk_detector_js_contains_selectors_and_texts():
    d = RiskDetector(selectors=[".my-captcha"], texts=["自定义风控文案"])
    assert ".my-captcha" in d.js
    assert "自定义风控文案" in d.js


# ---------- 指纹伪装 ----------

def test_setup_fingerprint_commands():
    send = FakeSend()

    async def run():
        return await setup_fingerprint(send, 10)

    asyncio.run(run())
    methods = [c["method"] for c in send.calls]
    assert methods == [
        "Network.setUserAgentOverride",
        "Emulation.setDeviceMetricsOverride",
        "Page.addScriptToEvaluateOnNewDocument",
    ]
    ua_params = send.calls[0]["params"]
    assert "Mozilla/5.0" in ua_params["userAgent"]
    assert ua_params["platform"] == "Win32"
    vp_params = send.calls[1]["params"]
    assert vp_params["width"] == 1920 and vp_params["height"] == 1080
    assert vp_params["mobile"] is False
    nav_js = send.calls[2]["params"]["source"]
    assert "webdriver" in nav_js and "plugins" in nav_js and "languages" in nav_js


def test_setup_fingerprint_custom():
    send = FakeSend()

    async def run():
        return await setup_fingerprint(send, 1, user_agent="TestUA", viewport={"width": 1366, "height": 768})

    asyncio.run(run())
    assert send.calls[0]["params"]["userAgent"] == "TestUA"
    assert send.calls[1]["params"]["width"] == 1366


def test_setup_fingerprint_sync():
    calls = []

    def send_cmd(ws, cmd_id, method, params):
        calls.append({"id": cmd_id, "method": method, "params": params})
        return {}

    next_id = anti_risk.setup_fingerprint_sync(send_cmd, None, 5)
    assert next_id == 8
    assert [c["id"] for c in calls] == [5, 6, 7]
    assert [c["method"] for c in calls][0] == "Network.setUserAgentOverride"


# ---------- 原生点击 ----------

def test_native_click_dispatches_press_and_release():
    send = FakeSend()

    async def run():
        return await native_click(send, 20, 123, 456, press_release_gap=0)

    asyncio.run(run())
    assert len(send.calls) == 2
    pressed, released = send.calls
    assert pressed["method"] == "Input.dispatchMouseEvent"
    assert pressed["params"]["type"] == "mousePressed"
    assert pressed["params"]["x"] == 123.0 and pressed["params"]["y"] == 456.0
    assert pressed["params"]["button"] == "left" and pressed["params"]["clickCount"] == 1
    assert released["params"]["type"] == "mouseReleased"
    assert released["id"] == 21


def test_native_click_sync():
    calls = []

    def send_cmd(ws, cmd_id, method, params):
        calls.append({"id": cmd_id, "method": method, "params": params})
        return {}

    next_id = anti_risk.native_click_sync(send_cmd, None, 30, 10, 20, press_release_gap=0)
    assert next_id == 32
    assert [c["params"]["type"] for c in calls] == ["mousePressed", "mouseReleased"]
    assert calls[0]["params"]["x"] == 10.0 and calls[0]["params"]["y"] == 20.0
