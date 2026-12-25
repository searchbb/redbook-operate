#!/usr/bin/env python3
"""
设置小红书Cookie并自动发布笔记
"""
import json, time, urllib.request, os, sys
from pathlib import Path
from websocket import create_connection

# anti_risk.py 位于上级 scripts/ 目录（本脚本已归档至 scripts/archive/，Issue #54）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from anti_risk import (
    RISK_DETECTED, RiskDetector, SessionLimiter,
    native_click_sync, random_delay_sync, setup_fingerprint_sync,
)

# Cookie 数据从本地文件注入（格式参考 scripts/cookies.example.json），
# 路径优先环境变量 XHS_COOKIE_FILE，否则默认 scripts/cookies.json
def load_cookies():
    """从 Cookie JSON 文件加载 Cookie 列表（name/value/domain/path）"""
    default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cookies.json")
    cookie_file = os.environ.get("XHS_COOKIE_FILE") or default
    if not os.path.exists(cookie_file):
        sys.exit(
            f"❌ Cookie 文件不存在: {cookie_file}\n"
            "请复制 scripts/cookies.example.json 为 cookies.json 并填入真实 Cookie，"
            "或设置环境变量 XHS_COOKIE_FILE 指向你的 Cookie JSON 文件"
            "（切勿把真实 Cookie 提交进仓库）。"
        )
    with open(cookie_file, encoding="utf-8") as f:
        cookies = json.load(f)
    if not isinstance(cookies, list) or not cookies:
        sys.exit("❌ Cookie 文件格式错误：期望非空 JSON 列表（name/value/domain/path）")
    return cookies


COOKIES = load_cookies()

# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS = [
    str(IMG_DIR / "argentina1.jpg"),
    str(IMG_DIR / "argentina2.jpg"),
    str(IMG_DIR / "argentina3.jpg"),
    str(IMG_DIR / "argentina4.jpg")
]

TITLE = "阿根廷绝杀英格兰晋级决赛！🔥 这就是足球的魅力！"
BODY = """昨晚看完整场比赛，现在手还在抖！！🇦🇷⚽

阿根廷2-1绝杀英格兰，这绝对是本届世界杯最精彩的一场比赛没有之一！！

开场双方就对攻，节奏拉满⚡
阿根廷率先破门，整个球场都沸腾了🔥
英格兰也不甘示弱，顽强地将比分扳平
下半场双方你来我往，看得我心都要跳出来了
就在我以为要加时的时候——
伤停补时阶段，阿根廷绝杀进球！！🎯

整个人的眼泪直接下来了😭
这就是足球啊！！！你永远可以相信阿根廷！！！

贝林厄姆赛后直接暴怒拍对手，凯恩赛后喷教练说"领先之后只想苟"
但这就是足球，成王败寇，阿根廷配得上这场胜利！

决赛阿根廷VS西班牙，世界第1对世界第2
我已经准备好速效救心丸了💊

🇦🇷 阿根廷冲鸭！！！🏆

#阿根廷 #英格兰 #世界杯 #足球 #阿根廷晋级决赛 #绝杀 #体育 #足球的魅力"""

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

def evaluate_js(ws, cmd_id, js_code):
    r = send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": js_code, "returnByValue": True})
    try: return r["result"]["result"]["value"]
    except: return None

tabs = get_tabs()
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

# 0. 防风控初始化：浏览器指纹伪装 + 会话限制器 + 风控检测器（Issue #24）
cmd_id = setup_fingerprint_sync(send_cmd, ws, cmd_id + 1)
limiter = SessionLimiter()
detector = RiskDetector()

def check_risk(stage):
    """风控实时熔断：检测到滑块验证码/风控提示时暂停并返回状态。"""
    status = detector.check_sync(lambda js: evaluate_js(ws, 990001, js))
    if status == RISK_DETECTED:
        print(f"🛑 检测到风控拦截（{stage}），已暂停操作，状态: RISK_DETECTED")
        ws.close()
        exit(2)
    return status

# 1. 先导航到小红书首页来设置Cookie的domain
print("\n📌 先导航到小红书首页...")
cmd_id += 1
send_cmd(ws, cmd_id, "Page.navigate", {"url": "https://www.xiaohongshu.com"})
time.sleep(3)

# 2. 设置所有Cookie
print("\n🍪 设置Cookie...")
cookie_count = 0
for c in COOKIES:
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Network.setCookie", {
        "name": c["name"],
        "value": c["value"],
        "domain": c["domain"],
        "path": c["path"]
    })
    if result and "result" in result:
        cookie_count += 1

print(f"✅ 已设置 {cookie_count}/{len(COOKIES)} 个Cookie")

# 3. 导航到创作者发布页
print("\n📌 导航到创作者发布页...")
cmd_id += 1
send_cmd(ws, cmd_id, "Page.navigate",
    {"url": "https://creator.xiaohongshu.com/publish/publish"})
time.sleep(8)

# 检查是否登录成功
current_url = evaluate_js(ws, cmd_id, "document.location.href")
print(f"📌 当前页面: {current_url}")

if "login" in current_url:
    print("❌ Cookie可能过期了，仍然跳转到登录页")
    ws.close()
    exit(1)

print("✅ 登录成功！开始发布笔记！")

check_risk("进入发布页")

# 4. 切换到上传图文（优先 CDP 原生鼠标事件，JS .click() 作为备用）
print("\n📷 切换到上传图文模式...")
cmd_id += 1
pos = evaluate_js(ws, cmd_id, """
    (function() {
        var all = document.querySelectorAll('div, span, li, a, button');
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                var r = all[i].getBoundingClientRect();
                return JSON.stringify({x: r.x + r.width / 2, y: r.y + r.height / 2});
            }
        }
        return '';
    })()
""")
try:
    pos_dict = json.loads(pos) if pos else None
except (ValueError, TypeError):
    pos_dict = None

if pos_dict and pos_dict.get("x", 0) > 0:
    cmd_id = native_click_sync(send_cmd, ws, cmd_id + 1, pos_dict["x"], pos_dict["y"])
    print("  🖱️ 已通过 CDP 原生鼠标事件点击「上传图文」")
else:
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function() {
            var all = document.querySelectorAll('div, span, li, a, button');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文') {
                    all[i].click(); return 'OK_F';
                }
            }
            return 'NO';
        })()
    """})
random_delay_sync(3)

# 5. 上传照片
print("\n📤 上传照片...")
cmd_id += 1
result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
    "expression": "document.querySelector('input[type=file]')",
    "objectGroup": "upload"
})

object_id = ""
try: object_id = result["result"]["result"]["objectId"]
except: pass

if object_id:
    cmd_id += 1
    send_cmd(ws, cmd_id, "DOM.setFileInputFiles", {
        "objectId": object_id,
        "files": PHOTOS
    })
    print("  ✅ 照片上传成功！")
    random_delay_sync(5)
else:
    print("  ⚠️ 未找到文件输入框")
    # 尝试点击上传区域
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function() {
            var divs = document.querySelectorAll('div');
            for (var i = 0; i < divs.length; i++) {
                var t = divs[i].textContent.trim();
                var r = divs[i].getBoundingClientRect();
                if (r.width > 100 && r.height > 50 && (t.indexOf('上传') >= 0 || t.indexOf('拖拽') >= 0)) {
                    divs[i].click(); return 'CLICKED';
                }
            }
            return 'NO';
        })()
    """})
    random_delay_sync(3)
    # 重试
    cmd_id += 1
    r2 = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload2"
    })
    try:
        oid2 = r2["result"]["result"]["objectId"]
        if oid2:
            cmd_id += 1
            send_cmd(ws, cmd_id, "DOM.setFileInputFiles", {"objectId": oid2, "files": PHOTOS})
            print("  ✅ 照片上传成功（第二次）！")
            random_delay_sync(5)
    except:
        print("  ⚠️ 无法上传照片")

# 6. 填写标题
print("\n📝 填写标题...")
title_safe = TITLE.replace('"', '\\"').replace("'", "\\'")
cmd_id += 1
send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {{
            var p = inputs[i].placeholder || '';
            if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0 || p.indexOf('作品') >= 0) {{
                var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(inputs[i], '{title_safe}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'OK';
            }}
        }}
        return 'NOT_FOUND';
    }})()
"""})
random_delay_sync(1)
print("  ✅ 标题已填写！")

# 7. 填写正文
print("\n📄 填写正文...")
body_json = json.dumps(BODY, ensure_ascii=False)
cmd_id += 1
send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
    (function() {{
        var t = {body_json};
        var divs = document.querySelectorAll('[contenteditable=true]');
        for (var i = 0; i < divs.length; i++) {{
            if (divs[i].textContent.trim().length === 0 || divs[i].textContent.indexOf('说点什么') >= 0) {{
                divs[i].focus();
                var sel = window.getSelection();
                sel.selectAllChildren(divs[i]);
                document.execCommand('insertText', false, t);
                return 'OK';
            }}
        }}
        if (divs.length > 0) {{
            divs[0].focus();
            divs[0].innerHTML = '';
            var sel = window.getSelection();
            sel.selectAllChildren(divs[0]);
            document.execCommand('insertText', false, t);
            return 'OK_FORCE';
        }}
        return 'NOT_FOUND';
    }})()
"""})
random_delay_sync(2)
print("  ✅ 正文已填写！")

# 8. 发布（先校验会话上限与风控状态）
print("\n🚀 发布中...")
allowed, remaining = limiter.check_publish_limit()
if not allowed:
    print(f"🛑 已达本会话发布上限（{limiter.max_publish} 篇），停止发布操作")
    ws.close()
    exit(0)
check_risk("发布前")
print(f"  ℹ️ 本会话已发布 {limiter.publish_count}/{limiter.max_publish} 篇")
random_delay_sync(2)
cmd_id += 1
send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (btn) {
            if (typeof btn._onPublish === 'function') {
                btn._onPublish(); return 'ONPUBLISH';
            }
            return 'BTN_NOMETHOD';
        }
        var all = document.querySelectorAll('button, div, span');
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发布' || all[i].textContent.trim() === '发布笔记') {
                all[i].click(); return 'CLICKED';
            }
        }
        return 'NO_BTN';
    })()
"""})
random_delay_sync(8)

# 9. 验证结果
cmd_id += 1
final_url = evaluate_js(ws, cmd_id, "document.location.href")
print(f"\n📌 最终URL: {final_url}")

if final_url:
    if "success" in final_url or "note-manager" in final_url:
        print("\n🎉🎉🎉 笔记发布成功！")
        limiter.increment("publish")
        print(f"  ℹ️ 本会话发布计数: {limiter.publish_count}/{limiter.max_publish}")
    else:
        print(f"📌 当前页面: {final_url}")
        # 再等一会看看
        random_delay_sync(5)
        final_url2 = evaluate_js(ws, cmd_id, "document.location.href")
        print(f"📌 等待后URL: {final_url2}")
        check_risk("发布后")

ws.close()
print("\n✨ 脚本执行完毕！")
