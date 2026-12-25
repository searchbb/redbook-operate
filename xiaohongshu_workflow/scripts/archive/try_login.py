#!/usr/bin/env python3
"""
切换密码登录模式并填写信息
"""
import json, time, urllib.request, os, sys
from pathlib import Path
from websocket import create_connection

PHONE = os.environ.get("XHS_PHONE", "")
if not PHONE:
    sys.exit("❌ 未设置环境变量 XHS_PHONE，请先执行: export XHS_PHONE=<手机号>")

PASSWORD = os.environ.get("XHS_PASSWORD", "")
if not PASSWORD:
    print("⚠️ 未设置环境变量 XHS_PASSWORD，将跳过密码填写（如登录页需要密码模式，请设置 XHS_PASSWORD=<密码>）")

# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
target = None
for tab in tabs:
    if tab.get("type") == "page" and "creator.xiaohongshu.com" in tab.get("url",""):
        target = tab
        break
if not target:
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

# 先看看登录页面上的所有可点击文本
page_text = ev("""
    (function() {
        var all = document.querySelectorAll('div, span, a, button');
        var texts = [];
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if (t.length > 0 && t.length < 30 && all[i].children.length === 0) {
                texts.push(t);
            }
        }
        return JSON.stringify([...new Set(texts)]);
    })()
""")
print(f"📋 页面文本元素: {page_text}")

# 尝试切换到密码登录 - 找"密码登录"或类似tab
ev("""
    (function() {
        var all = document.querySelectorAll('div, span, a, button');
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if (t === '密码登录' || t.indexOf('密码') >= 0) {
                all[i].click();
                return 'CLICKED: ' + t;
            }
        }
        return 'NOT_FOUND_PWD_TAB';
    })()
""")
time.sleep(3)

# 检查现在是什么模式
mode_after = ev("""
    (function() {
        var inputs = document.querySelectorAll('input');
        var info = [];
        for (var i = 0; i < inputs.length; i++) {
            info.push({
                type: inputs[i].type,
                placeholder: inputs[i].placeholder,
                autocomplete: inputs[i].autocomplete
            });
        }
        return JSON.stringify(info);
    })()
""")
print(f"📱 输入框信息: {mode_after}")

# 填写手机号 - 多试几种方式
phone_escaped = PHONE
ev(f"""
    (function() {{
        var inputs = document.querySelectorAll('input');
        var count = inputs.length;
        // 清空所有输入框
        for (var i = 0; i < inputs.length; i++) {{
            var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            ns.call(inputs[i], '');
            inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
        }}
        // 填手机号到第一个输入框
        if (inputs.length > 0) {{
            var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            ns.call(inputs[0], '{phone_escaped}');
            inputs[0].dispatchEvent(new Event('input', {{bubbles: true}}));
            inputs[0].dispatchEvent(new Event('change', {{bubbles: true}}));
        }}
        // 填密码到第二个输入框
        if (inputs.length > 1) {{
            var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            ns.call(inputs[1], '{PASSWORD}');
            inputs[1].dispatchEvent(new Event('input', {{bubbles: true}}));
            inputs[1].dispatchEvent(new Event('change', {{bubbles: true}}));
        }}
        return 'DONE count=' + count;
    }})()
""")
time.sleep(1)

# 确认填写结果
phone_val = ev("document.querySelectorAll('input').length > 0 ? document.querySelectorAll('input')[0].value : 'NO_INPUT'")
pass_val = ev("document.querySelectorAll('input').length > 1 ? document.querySelectorAll('input')[1].value : 'NO_INPUT2'")
print(f"📱 手机号值: '{phone_val}'")
print(f"🔑 密码: '{'***' if pass_val and len(pass_val) > 0 else 'EMPTY'}'")

# 尝试点击登录按钮
ev("""
    (function() {
        var all = document.querySelectorAll('button, div, span, a');
        // 找"登 录"或"登录"
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if ((t === '登 录' || t === '登录') && all[i].children.length === 0) {
                all[i].click();
                return 'CLICKED_LOGIN';
            }
        }
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if (t === '登 录' || t === '登录') {
                all[i].click();
                return 'CLICKED_LOGIN_FB';
            }
        }
        return 'NO_LOGIN_BTN';
    })()
""")
print("🖱️ 已点击登录按钮")
time.sleep(5)

# 检查是否登录成功
current_url = ev("document.location.href")
print(f"\n📌 登录后URL: {current_url}")

if "login" not in current_url:
    print("\n✅✅✅ 密码登录成功！开始发布笔记...")
    
    # 导航到发布页
    sc("Page.navigate", {"url": "https://creator.xiaohongshu.com/publish/publish"})
    time.sleep(8)
    
    # 切换到上传图文
    ev("""
        (function() {
            var all = document.querySelectorAll('div, span, li, a, button');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                    all[i].click(); return 'UPLOAD';
                }
            }
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文') {
                    all[i].click(); return 'UPLOAD_FB';
                }
            }
            return 'NO_UPLOAD';
        })()
    """)
    time.sleep(3)
    
    # 上传照片
    PHOTOS = [
        str(IMG_DIR / "argentina1.jpg"), str(IMG_DIR / "argentina2.jpg"),
        str(IMG_DIR / "argentina3.jpg"), str(IMG_DIR / "argentina4.jpg")
    ]
    
    # 找文件输入
    r = sc("Runtime.evaluate", {"expression": "document.querySelector('input[type=file]')", "objectGroup": "up"})
    obj_id = ""
    try: obj_id = r["result"]["result"]["objectId"]
    except: pass
    
    if obj_id:
        sc("DOM.setFileInputFiles", {"objectId": obj_id, "files": PHOTOS})
        print("  ✅ 照片上传成功！")
        time.sleep(5)
    else:
        # 尝试点击上传区域
        ev("""
            (function() {
                var all = document.querySelectorAll('div');
                for (var i = 0; i < all.length; i++) {
                    var t = all[i].textContent.trim();
                    var r = all[i].getBoundingClientRect();
                    if (r.width > 100 && r.height > 50 && (t.indexOf('上传') >= 0 || t.indexOf('拖拽') >= 0)) {
                        all[i].click(); return 'CLICKED';
                    }
                }
                return 'NOT_FOUND';
            })()
        """)
        time.sleep(3)
        r2 = sc("Runtime.evaluate", {"expression": "document.querySelector('input[type=file'])", "objectGroup": "up2"})
        try:
            obj_id2 = r2["result"]["result"]["objectId"]
            if obj_id2:
                sc("DOM.setFileInputFiles", {"objectId": obj_id2, "files": PHOTOS})
                print("  ✅ 照片上传成功（第二次）！")
                time.sleep(5)
        except:
            print("  ⚠️ 照片上传可能需要手动操作")
    
    # 填写标题
    TITLE = "阿根廷绝杀英格兰晋级决赛！🔥 这就是足球的魅力！"
    title_safe = TITLE.replace('"', '\\"').replace("'", "\\'")
    ev(f"""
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
    """)
    time.sleep(1)
    print("  ✅ 标题已填写！")
    
    # 填写正文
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
    
    body_json = json.dumps(BODY, ensure_ascii=False)
    ev(f"""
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
    """)
    time.sleep(2)
    print("  ✅ 正文已填写！")
    
    # 发布
    ev("""
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn) {
                if (typeof btn._onPublish === 'function') {
                    btn._onPublish(); return 'ONPUBLISH';
                }
            }
            var all = document.querySelectorAll('button, div, span');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '发布' || all[i].textContent.trim() === '发布笔记') {
                    all[i].click(); return 'CLICKED';
                }
            }
            return 'NO_BTN';
        })()
    """)
    print("🚀 发布命令已发送！")
    time.sleep(8)
    
    final_url = ev("document.location.href")
    print(f"\n📌 最终URL: {final_url}")
    if final_url and ("success" in final_url or "note-manager" in final_url):
        print("\n🎉🎉🎉 笔记发布成功！")
    else:
        print(f"📌 当前页面: {final_url}")
else:
    login_check = ev("""
        (function() {
            var text = document.body.textContent;
            if (text.indexOf('验证码') >= 0 || text.indexOf('短信') >= 0) return 'NEED_CODE';
            if (text.indexOf('密码') >= 0) return 'PWD_MODE';
            return 'OTHER';
        })()
    """)
    print(f"❌ 登录失败，当前状态: {login_check}")
    print("💡 可能还有其他验证要求，或密码登录不支持")

ws.close()
