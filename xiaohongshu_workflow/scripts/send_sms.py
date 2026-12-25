#!/usr/bin/env python3
"""
发送小红书短信验证码
"""
import json
import os
import sys
import time
import urllib.request
from websocket import create_connection

PHONE = os.environ.get("XHS_PHONE", "")
if not PHONE:
    sys.exit("❌ 未设置环境变量 XHS_PHONE，请先执行: export XHS_PHONE=<手机号>")

def get_tabs():
    resp = urllib.request.urlopen("http://127.0.0.1:9222/json")
    return json.loads(resp.read().decode())

def send_cmd(ws, cmd_id, method, params=None):
    cmd = {"id": cmd_id, "method": method}
    if params:
        cmd["params"] = params
    ws.send(json.dumps(cmd))
    for _ in range(60):
        resp = ws.recv()
        data = json.loads(resp)
        if "id" in data and data["id"] == cmd_id:
            return data
    return {"error": "timeout"}

def evaluate_js(ws, cmd_id, js_code):
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": js_code,
        "returnByValue": True
    })
    try:
        return result["result"]["result"]["value"]
    except (KeyError, TypeError):
        return None

tabs = get_tabs()
target = None
for tab in tabs:
    if tab.get("type") == "page":
        target = tab
        break
if not target:
    target = tabs[0]

ws_url = target["webSocketDebuggerUrl"]
print(f"🔌 连接标签页: {target.get('url','')[:60]}...")
ws = create_connection(ws_url, timeout=30)
cmd_id = 0

# 先导航到登录页
print("\n📌 导航到登录页...")
cmd_id += 1
send_cmd(ws, cmd_id, "Page.navigate",
    {"url": "https://creator.xiaohongshu.com/login"})
time.sleep(5)

# 填写手机号
print("\n📱 填写手机号...")
phone_safe = PHONE
cmd_id += 1
send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {{
            var p = (inputs[i].placeholder || '').toLowerCase();
            if (p.indexOf('手机') >= 0 || p.indexOf('phone') >= 0) {{
                var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(inputs[i], '{phone_safe}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'PHONE_OK';
            }}
        }}
        return 'PHONE_NOT_FOUND';
    }})()
"""})
time.sleep(1)

# 找"获取验证码"或"发送验证码"按钮
print("\n📤 查找获取验证码按钮...")
cmd_id += 1
result = send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
    (function() {
        var all = document.querySelectorAll('button, span, div, a');
        var results = [];
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if (text.indexOf('验证码') >= 0 || text.indexOf('获取') >= 0 || text.indexOf('发送') >= 0) {
                results.push({tag: all[i].tagName, text: text.substring(0, 20), classes: all[i].className.substring(0, 40)});
            }
        }
        return JSON.stringify(results);
    })()
""", "returnByValue": True})
time.sleep(1)

# 显示所有可能的按钮
all_btns = evaluate_js(ws, cmd_id, """
    (function() {
        var all = document.querySelectorAll('button, span, div, a');
        var results = [];
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if (text.indexOf('验证码') >= 0 || text.indexOf('获取') >= 0 || text.indexOf('发送') >= 0 || text.indexOf('登录') >= 0) {
                results.push({idx: i, tag: all[i].tagName, text: text.substring(0, 30), rect: JSON.stringify(all[i].getBoundingClientRect())});
            }
        }
        return JSON.stringify(results);
    })()
""")
print(f"找到以下按钮: {all_btns}")

# 尝试点击"获取验证码"或"发送验证码"
cmd_id += 1
result = send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
    (function() {
        var all = document.querySelectorAll('button, span, div, a');
        // 先找"获取验证码"
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if (text === '获取验证码' || text.indexOf('获取验证') >= 0) {
                all[i].click();
                return 'CLICKED_GET_CODE: ' + all[i].tagName;
            }
        }
        // 找包含"验证码"的
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if (text.indexOf('验证码') >= 0 && all[i].tagName === 'BUTTON') {
                all[i].click();
                return 'CLICKED_CODE_BTN: ' + all[i].tagName;
            }
        }
        // 找包含"获取"或"发送"的按钮
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if ((text.indexOf('获取') >= 0 || text.indexOf('发送') >= 0) && all[i].tagName === 'BUTTON') {
                all[i].click();
                return 'CLICKED_GET_BTN: ' + text;
            }
        }
        // 看看登录页还有哪些元素
        return JSON.stringify(document.body.innerHTML.substring(0, 500));
    })()
"""})
time.sleep(2)

click_result = evaluate_js(ws, cmd_id, "document.querySelector('input').value")
print(f"手机号已填入: {click_result}")

time.sleep(5)

# 查看页面变化
cmd_id += 1
page_info = evaluate_js(ws, cmd_id, """
    (function() {
        var info = {};
        info.url = document.location.href;
        info.title = document.title;
        // 找所有可见的文本按钮
        var btns = document.querySelectorAll('button, .btn, [role=button]');
        info.buttons = [];
        for (var i = 0; i < btns.length; i++) {
            info.buttons.push(btns[i].textContent.trim().substring(0, 30));
        }
        return JSON.stringify(info);
    })()
""")
print(f"\n📄 页面信息: {page_info}")

# 看看是否有倒计时提示（验证码已发送）
cmd_id += 1
code_sent = evaluate_js(ws, cmd_id, """
    (function() {
        var body = document.body.textContent;
        if (body.indexOf('已发送') >= 0 || body.indexOf('验证码已') >= 0 || body.indexOf('60s') >= 0 || body.indexOf('重新获取') >= 0) {
            return 'VERIFICATION_CODE_SENT';
        }
        return 'NOT_YET';
    })()
""")
print(f"\n📨 验证码状态: {code_sent}")

ws.close()
print("\n⏳ 请查看手机短信，收到验证码后告诉我！")
