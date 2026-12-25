#!/usr/bin/env python3
"""
正确填写手机号并发送验证码（更精准的方式）
"""
import json, os, sys, time, urllib.request
from websocket import create_connection

PHONE = os.environ.get("XHS_PHONE", "")
if not PHONE:
    sys.exit("❌ 未设置环境变量 XHS_PHONE，请先执行: export XHS_PHONE=<手机号>")

tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
target = None
for tab in tabs:
    if tab.get("type") == "page":
        target = tab
        break
if not target: target = tabs[0]

ws_url = target["webSocketDebuggerUrl"]
ws = create_connection(ws_url, timeout=30)
cmd_id = 0

def sc(m, p=None):
    global cmd_id
    cmd_id += 1
    c = {"id": cmd_id, "method": m}
    if p: c["params"] = p
    ws.send(json.dumps(c))
    for _ in range(30):
        r = json.loads(ws.recv())
        if r.get("id") == cmd_id: return r
    return {}

def ev(js):
    r = sc("Runtime.evaluate", {"expression": js, "returnByValue": True})
    try: return r["result"]["result"]["value"]
    except: return None

# 导航到登录页
sc("Page.navigate", {"url": "https://creator.xiaohongshu.com/login"})
time.sleep(6)

# 先看所有输入框的详情
inputs_info = ev("""
    (function() {
        var inputs = document.querySelectorAll('input');
        var result = [];
        for (var i = 0; i < inputs.length; i++) {
            var rect = inputs[i].getBoundingClientRect();
            result.push({
                idx: i,
                type: inputs[i].type,
                placeholder: inputs[i].placeholder,
                id: inputs[i].id,
                className: (inputs[i].className || '').substring(0, 40),
                visible: rect.width > 0 && rect.height > 0,
                x: Math.round(rect.x),
                y: Math.round(rect.y),
                w: Math.round(rect.width),
                h: Math.round(rect.height)
            });
        }
        return JSON.stringify(result);
    })()
""")
print(f"📋 所有输入框: {inputs_info}")

# 找到手机号输入框的坐标并点击它
phone_input_info = ev("""
    (function() {
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            if (inputs[i].placeholder === '手机号') {
                var rect = inputs[i].getBoundingClientRect();
                return JSON.stringify({idx: i, x: rect.x + rect.width/2, y: rect.y + rect.height/2});
            }
        }
        return 'NOT_FOUND';
    })()
""")
print(f"📱 手机号输入框位置: {phone_input_info}")

# 用CDP点击输入框的位置
try:
    pinfo = json.loads(phone_input_info)
    # 点击输入框
    sc("Input.dispatchMouseEvent", {
        "type": "mousePressed", "x": pinfo["x"], "y": pinfo["y"],
        "button": "left", "clickCount": 1
    })
    time.sleep(0.2)
    sc("Input.dispatchMouseEvent", {
        "type": "mouseReleased", "x": pinfo["x"], "y": pinfo["y"],
        "button": "left", "clickCount": 1
    })
    time.sleep(0.5)
    print("  已点击手机号输入框")
except:
    print("  ❌ 无法定位输入框")

# 选中并清除已有内容，然后填入手机号
phone_escaped = PHONE
ev(f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {{
            if (inputs[i].placeholder === '手机号') {{
                // 点击聚焦
                inputs[i].focus();
                inputs[i].select();
                // 用value setter
                var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(inputs[i], '');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                ns.call(inputs[i], '{phone_escaped}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'FILLED phone input ' + i;
            }}
        }}
        return 'NO_PHONE_INPUT';
    }})()
""")
time.sleep(1)

# 验证手机号
phone_val = ev("""
    (function() {
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            if (inputs[i].placeholder === '手机号') {
                return '手机号: ' + inputs[i].value;
            }
        }
        return 'NOT_FOUND';
    })()
""")
print(f"📱 验证: {phone_val}")

# 查找"发送验证码"按钮的精确坐标并点击
sms_btn_info = ev("""
    (function() {
        var all = document.querySelectorAll('div, span, button');
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发送验证码' && all[i].children.length === 0) {
                var rect = all[i].getBoundingClientRect();
                return JSON.stringify({
                    x: Math.round(rect.x + rect.width/2),
                    y: Math.round(rect.y + rect.height/2),
                    w: Math.round(rect.width),
                    h: Math.round(rect.height)
                });
            }
        }
        // 或者找第一个含发送验证码的内层元素
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发送验证码') {
                var rect = all[i].getBoundingClientRect();
                return JSON.stringify({
                    x: Math.round(rect.x + rect.width/2),
                    y: Math.round(rect.y + rect.height/2),
                    w: Math.round(rect.width),
                    h: Math.round(rect.height)
                });
            }
        }
        return 'NOT_FOUND';
    })()
""")
print(f"🎯 发送验证码按钮坐标: {sms_btn_info}")

# 点击发送验证码
try:
    sinfo = json.loads(sms_btn_info)
    sc("Input.dispatchMouseEvent", {
        "type": "mousePressed", "x": sinfo["x"], "y": sinfo["y"],
        "button": "left", "clickCount": 1
    })
    time.sleep(0.2)
    sc("Input.dispatchMouseEvent", {
        "type": "mouseReleased", "x": sinfo["x"], "y": sinfo["y"],
        "button": "left", "clickCount": 1
    })
    print("✅ 已点击发送验证码！")
except:
    print("  ❌ 无法点击发送验证码")

time.sleep(3)

# 检查状态
status = ev("""
    (function() {
        var text = document.body.textContent;
        if (text.indexOf('已发送') >= 0) return '✅ 验证码已发送';
        if (text.indexOf('重新获取') >= 0) return '✅ 可重新获取';
        if (text.indexOf('60s') >= 0) return '⏳ 验证码已发送(60s倒计时)';
        return '检查中...';
    })()
""")
print(f"\n📨 状态: {status}")

ws.close()
print(f"\n⏳ 请查看手机 {PHONE[:3]}****{PHONE[-4:]} 的短信，收到验证码后发给我！")
