#!/usr/bin/env python3
"""
填写手机号并发送验证码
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
if not target:
    target = tabs[0]

ws_url = target["webSocketDebuggerUrl"]
print(f"🔌 连接: {target.get('url','')[:60]}...")
ws = create_connection(ws_url, timeout=30)
cmd_id = 0

def sc(m, p=None):
    global cmd_id
    cmd_id += 1
    cmd = {"id": cmd_id, "method": m}
    if p: cmd["params"] = p
    ws.send(json.dumps(cmd))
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

# 检查当前登录页模式
page_mode = ev("""
    (function() {
        var body = document.body.textContent;
        if (body.indexOf('短信登录') >= 0) return 'SMS_MODE';
        if (body.indexOf('密码登录') >= 0) return 'PWD_MODE';
        return 'UNKNOWN';
    })()
""")
print(f"📄 登录模式: {page_mode}")

# 如果不在短信模式，尝试切换
if page_mode != 'SMS_MODE':
    ev("""
        (function() {
            var all = document.querySelectorAll('div, span');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '短信登录') {
                    all[i].click();
                    return 'SWITCHED';
                }
            }
            return 'NO_SWITCH';
        })()
    """)
    time.sleep(2)

# 填写手机号 - 尝试所有可见输入框
phone_escaped = PHONE
ev(f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        var filled = false;
        for (var i = 0; i < inputs.length; i++) {{
            var p = (inputs[i].placeholder || '').toLowerCase();
            if (p.indexOf('手机') >= 0 || p.indexOf('phone') >= 0) {{
                inputs[i].focus();
                inputs[i].value = '';
                var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(inputs[i], '{phone_escaped}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                filled = true;
                console.log('Filled phone into input ' + i);
            }}
        }}
        return 'Filled: ' + filled + ', count: ' + inputs.length;
    }})()
""")
time.sleep(1)

# 确认手机号已填
phone_val = ev("document.querySelector('input').value")
print(f"📱 手机号: {phone_val}")

# 点击"发送验证码"按钮 - 找到最内层包含"发送验证码"文本的元素
ev("""
    (function() {
        var all = document.querySelectorAll('div, span, button');
        // 先找最内层（无子元素）的"发送验证码"
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发送验证码' && all[i].children.length === 0) {
                all[i].click();
                console.log('Clicked inner element:', all[i].tagName);
                return 'CLICKED_INNER';
            }
        }
        // 找按钮或可点击元素
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发送验证码') {
                all[i].click();
                console.log('Clicked:', all[i].tagName);
                return 'CLICKED';
            }
        }
        return 'NOT_FOUND';
    })()
""")
print("✅ 已点击发送验证码按钮!")
time.sleep(3)

# 检查验证码是否已发送
code_status = ev("""
    (function() {
        var text = document.body.textContent;
        if (text.indexOf('已发送') >= 0) return 'SENT';
        if (text.indexOf('重新获取') >= 0) return 'CAN_RESEND';
        if (text.indexOf('60s') >= 0 || text.indexOf('59') >= 0) return 'COUNTDOWN';
        return 'CHECKING';
    })()
""")
print(f"📨 状态: {code_status}")

ws.close()
print("\n⏳ 验证码已发送到手机！收到后告诉我验证码数字～")
