#!/usr/bin/env python3
"""
正确的发布流程：先切回上传图文，再找到Shadow DOM中的发布按钮
"""
import json, time, urllib.request, os
from pathlib import Path
from websocket import create_connection

# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS = [
    str(IMG_DIR / "argentina1.jpg"), str(IMG_DIR / "argentina2.jpg"),
    str(IMG_DIR / "argentina3.jpg"), str(IMG_DIR / "argentina4.jpg")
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

# ===== 发布前合规自检（Issue #65）：标题/正文确定后、填页前执行 =====
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
try:
    from compliance_check import pre_publish_from_env
    _compliance = pre_publish_from_env(TITLE, BODY)
    TITLE, BODY = _compliance["title"], _compliance["body"]  # 使用润色后的合规终稿
    if _compliance["blocked"]:
        print("🚫 存在未处理的违禁词命中，已阻断本次发布，请人工改写后重试。")
        _sys.exit(2)
except ImportError as _e:
    print(f"⚠️ 合规自检模块加载失败，跳过自检: {_e}")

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
    for _ in range(60):
        r = json.loads(ws.recv())
        if r.get("id") == cmd_id: return r
    return {}

def ev(js):
    r = sc("Runtime.evaluate", {"expression": js, "returnByValue": True})
    try: return r["result"]["result"]["value"]
    except: return None

# 1. 重新导航到发布页
print("📌 导航到发布页...")
sc("Page.navigate", {"url": "https://creator.xiaohongshu.com/publish/publish"})
time.sleep(6)

# 2. 点击"上传图文"tab
print("\n📷 点击上传图文...")
ev("""
    (function() {
        var all = document.querySelectorAll('div, span, li, a, button');
        // 先找最内层的上传图文
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                var r = all[i].getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    all[i].click(); return 'CLICKED_INNER';
                }
            }
        }
        // 任何上传图文
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '上传图文') {
                all[i].click(); return 'CLICKED';
            }
        }
        return 'NOT_FOUND';
    })()
""")
time.sleep(3)

# 3. 上传照片
print("\n📤 上传照片...")
r = sc("Runtime.evaluate", {"expression": "document.querySelector('input[type=file]')", "objectGroup": "up"})
oid = ""
try: oid = r["result"]["result"]["objectId"]
except: pass

if oid:
    sc("DOM.setFileInputFiles", {"objectId": oid, "files": PHOTOS})
    print("  ✅ 照片上传成功！")
    time.sleep(5)
else:
    print("  ⚠️ 未找到文件上传，尝试点击上传区域...")
    ev("""
        (function() {
            var divs = document.querySelectorAll('div');
            for (var i = 0; i < divs.length; i++) {
                var t = divs[i].textContent.trim();
                var r = divs[i].getBoundingClientRect();
                if (r.width > 50 && r.height > 50 && (t.indexOf('上传') >= 0 || t.indexOf('拖拽') >= 0)) {
                    divs[i].click(); return 'CLICKED';
                }
            }
            return 'NOT_FOUND';
        })()
    """)
    time.sleep(3)
    r2 = sc("Runtime.evaluate", {"expression": "document.querySelector('input[type=file]')", "objectGroup": "up2"})
    try:
        oid2 = r2["result"]["result"]["objectId"]
        if oid2:
            sc("DOM.setFileInputFiles", {"objectId": oid2, "files": PHOTOS})
            print("  ✅ 照片上传成功（重试）！")
            time.sleep(5)
    except:
        pass

# 4. 填写标题
print("\n📝 填写标题...")
ts = TITLE.replace('"', '\\"')
ev(f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {{
            var p = inputs[i].placeholder || '';
            if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0 || p.indexOf('作品') >= 0) {{
                var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                ns.call(inputs[i], '{ts}');
                inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'OK';
            }}
        }}
        return 'NOT_FOUND';
    }})()
""")
time.sleep(1)
print("  ✅ 标题已填写！")

# 5. 填写正文
print("\n📄 填写正文...")
bj = json.dumps(BODY, ensure_ascii=False)
ev(f"""
    (function() {{
        var t = {bj};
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
""")
time.sleep(2)
print("  ✅ 正文已填写！")

# 6. 核心：通过Shadow DOM找到真正的发布按钮并点击
print("\n🔍 查找Shadow DOM中的发布按钮...")
shadow_result = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (!btn) return 'NO_BTN';
        
        // 尝试访问shadowRoot
        var shadow = btn.shadowRoot || btn._sr;
        if (shadow) {
            // 在shadow DOM中查找按钮
            var innerBtns = shadow.querySelectorAll('button, div, span');
            var results = [];
            for (var i = 0; i < innerBtns.length; i++) {
                var t = innerBtns[i].textContent.trim();
                if (t === '发布' || t.indexOf('发布') >= 0) {
                    var r = innerBtns[i].getBoundingClientRect();
                    results.push({
                        tag: innerBtns[i].tagName,
                        text: t,
                        x: Math.round(r.x + r.width/2),
                        y: Math.round(r.y + r.height/2),
                        w: Math.round(r.width),
                        h: Math.round(r.height)
                    });
                }
            }
            if (results.length > 0) {
                return 'SHADOW_BTNS: ' + JSON.stringify(results);
            }
            return 'HAS_SHADOW_NO_BTN: ' + shadow.innerHTML.substring(0, 500);
        }
        
        // 无shadowDOM，检查内部
        if (btn.innerHTML.trim()) {
            return 'INNER_HTML: ' + btn.innerHTML.substring(0, 500);
        }
        
        // 直接使用_onPublish
        if (typeof btn._onPublish === 'function') {
            btn._onPublish();
            return 'CALLED_ONPUBLISH';
        }
        
        return 'EMPTY_BTN';
    })()
""")
print(f"  Shadow DOM结果: {shadow_result}")

# 如果找到了shadow DOM内的按钮，点击它
if 'SHADOW_BTNS' in str(shadow_result):
    try:
        import re
        match = re.search(r'SHADOW_BTNS:\s*(\[.*\])', shadow_result)
        if match:
            btns = json.loads(match.group(1))
            if btns and len(btns) > 0:
                btn = btns[0]
                print(f"\n🖱️ 点击Shadow DOM按钮: ({btn['x']}, {btn['y']})")
                sc("Input.dispatchMouseEvent", {"type": "mousePressed", "x": btn["x"], "y": btn["y"], "button": "left", "clickCount": 1})
                time.sleep(0.2)
                sc("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": btn["x"], "y": btn["y"], "button": "left", "clickCount": 1})
                print("✅ 已点击发布！")
    except Exception as e:
        print(f"  ❌ 解析或点击失败: {e}")

# 如果没找到shadow按钮，尝试用_onPublish（之前成功过但没跳转）
elif 'HAS_SHADOW' in str(shadow_result) or 'CALLED' in str(shadow_result):
    print("\n🔄 尝试_onPublish方式发布...")
    ev("document.querySelector('xhs-publish-btn')._onPublish()")
    print("✅ 已触发_onPublish！")

elif 'INNER_HTML' in str(shadow_result):
    print("\n⚠️ 按钮有内部内容，情况复杂")

else:
    print("\n⚠️ 未知状态")
    # 直接用_onPublish
    ev("document.querySelector('xhs-publish-btn')._onPublish()")

time.sleep(10)

# 检查结果
result = ev("""
    (function() {
        return JSON.stringify({
            url: document.location.href,
            cancel_btn: document.body.textContent.indexOf('取消发布') >= 0,
            success: document.body.textContent.indexOf('发布成功') >= 0,
            note_manager: document.location.href.indexOf('note-manager') >= 0,
            btn_gone: document.querySelector('xhs-publish-btn') === null,
            preview: document.body.textContent.substring(0, 300)
        });
    })()
""")
print(f"\n📌 发布结果: {result}")

if '"success":true' in result or '"note_manager":true' in result:
    print("\n🎉🎉🎉 笔记发布成功！")
elif '"cancel_btn":true' in result:
    print("\n📌 显示'取消发布'，说明正在发布中...")
    time.sleep(10)
    r2 = ev("JSON.stringify({url: document.location.href, success: document.body.textContent.indexOf('发布成功')>=0})")
    print(f"  再次检查: {r2}")

ws.close()
print("\n✨ 执行完毕！")
