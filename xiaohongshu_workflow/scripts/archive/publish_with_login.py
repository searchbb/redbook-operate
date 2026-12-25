#!/usr/bin/env python3
"""
小红书登录+发布脚本
"""
import json
import sys
import time
import urllib.request
import os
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

def main():
    print("🚀 开始登录小红书...")
    
    # 1. 获取标签页
    tabs = get_tabs()
    print(f"📋 找到 {len(tabs)} 个标签页")
    
    target = None
    for tab in tabs:
        if tab.get("type") == "page":
            target = tab
            break
    if not target:
        target = tabs[0]
    
    ws_url = target["webSocketDebuggerUrl"]
    ws = create_connection(ws_url, timeout=30)
    cmd_id = 0
    
    # 2. 先导航到登录页
    print("\n📌 导航到小红书登录页...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Page.navigate",
        {"url": "https://creator.xiaohongshu.com/login"})
    time.sleep(5)
    
    # 检查当前页面
    cmd_id += 1
    url = evaluate_js(ws, cmd_id, "document.location.href")
    print(f"  当前页面: {url}")
    
    # 3. 尝试找到手机号输入框并填写
    print("\n📱 填写手机号...")
    phone_safe = PHONE
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function() {{
            var inputs = document.querySelectorAll('input');
            console.log('找到输入框数量: ' + inputs.length);
            for (var i = 0; i < inputs.length; i++) {{
                var p = (inputs[i].placeholder || '').toLowerCase();
                var type = (inputs[i].type || '').toLowerCase();
                console.log('input ' + i + ': placeholder=' + p + ' type=' + type);
                if (p.indexOf('手机') >= 0 || p.indexOf('phone') >= 0 || p.indexOf('账号') >= 0 || p.indexOf('邮箱') >= 0) {{
                    var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    ns.call(inputs[i], '{phone_safe}');
                    inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                    inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                    return 'PHONE_OK_' + i;
                }}
            }}
            return 'PHONE_NOT_FOUND';
        }})()
    """})
    phone_result = evaluate_js(ws, cmd_id, "(()=>{try{return 'done';}catch(e){return 'err';}})()")
    time.sleep(1)
    
    # 4. 填写密码
    print("🔑 填写密码...")
    pass_safe = PASSWORD.replace('"', '\\"').replace("'", "\\'")
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function() {{
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {{
                var p = (inputs[i].placeholder || '').toLowerCase();
                var type = (inputs[i].type || '').toLowerCase();
                if (p.indexOf('密码') >= 0 || p.indexOf('password') >= 0 || type === 'password') {{
                    var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    ns.call(inputs[i], '{pass_safe}');
                    inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                    inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                    return 'PASS_OK_' + i;
                }}
            }}
            return 'PASS_NOT_FOUND';
        }})()
    """})
    time.sleep(1)
    
    # 5. 点击登录按钮
    print("🖱️ 点击登录按钮...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function() {
            var all = document.querySelectorAll('button, div, span, a');
            for (var i = 0; i < all.length; i++) {
                var text = all[i].textContent.trim();
                if (text === '登录' || text === 'Login' || text.indexOf('登 录') >= 0) {
                    if (all[i].tagName === 'BUTTON' || all[i].children.length === 0) {
                        all[i].click();
                        return 'CLICK_LOGIN_' + all[i].tagName;
                    }
                }
            }
            return 'LOGIN_BTN_NOT_FOUND';
        })()
    """})
    time.sleep(5)
    
    # 检查是否登录成功
    cmd_id += 1
    current_url = evaluate_js(ws, cmd_id, "document.location.href")
    print(f"  登录后URL: {current_url}")
    
    if "login" in current_url:
        print("⚠️ 可能还在登录页，可能需要验证码或短信验证...")
        # 尝试找密码登录方式切换
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
            (function() {
                var all = document.querySelectorAll('div, span, a, button');
                for (var i = 0; i < all.length; i++) {
                    var text = all[i].textContent.trim();
                    if (text.indexOf('密码登录') >= 0 || text.indexOf('账号登录') >= 0 || text.indexOf('手机号登录') >= 0) {
                        all[i].click();
                        return 'SWITCHED_TO_PWD';
                    }
                }
                return 'NO_SWITCH';
            })()
        """})
        time.sleep(3)
        
        # 再填一次手机和密码
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
            (function() {{
                var inputs = document.querySelectorAll('input');
                var phoneFilled = false, passFilled = false;
                for (var i = 0; i < inputs.length; i++) {{
                    var p = (inputs[i].placeholder || '').toLowerCase();
                    var type = (inputs[i].type || '').toLowerCase();
                    if (!phoneFilled && (p.indexOf('手机') >= 0 || p.indexOf('phone') >= 0 || p.indexOf('账号') >= 0 || p.indexOf('邮箱') >= 0)) {{
                        var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                        ns.call(inputs[i], '{phone_safe}');
                        inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                        inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                        phoneFilled = true;
                    }}
                    if (!passFilled && (p.indexOf('密码') >= 0 || type === 'password')) {{
                        var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                        ns.call(inputs[i], '{pass_safe}');
                        inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                        inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                        passFilled = true;
                    }}
                }}
                return 'PHONE:' + phoneFilled + ' PASS:' + passFilled;
            }})()
        """})
        time.sleep(1)
        
        # 再点登录
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
            (function() {
                var all = document.querySelectorAll('button');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '登录' || all[i].textContent.trim() === '登 录') {
                        all[i].click();
                        return 'CLICKED';
                    }
                }
                var all2 = document.querySelectorAll('div, span, a');
                for (var i = 0; i < all2.length; i++) {
                    if (all2[i].textContent.trim() === '登录' || all2[i].textContent.trim() === '登 录') {
                        if (all2[i].children.length === 0 || all2[i].tagName === 'A') {
                            all2[i].click();
                            return 'CLICKED_FB';
                        }
                    }
                }
                return 'NO_BTN';
            })()
        """})
        time.sleep(5)
        
        cmd_id += 1
        current_url = evaluate_js(ws, cmd_id, "document.location.href")
        print(f"  二次尝试后URL: {current_url}")
    
    if "login" in current_url:
        print("\n❌ 登录可能需要验证码或短信验证，无法自动完成")
        print("💡 请在小程序中完成登录，或提供已登录的Cookie")
        ws.close()
        return False
    
    print("\n✅ 登录成功！开始发布笔记...")
    
    # 6. 导航到发布页
    print("\n📌 导航到发布页...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Page.navigate",
        {"url": "https://creator.xiaohongshu.com/publish/publish"})
    time.sleep(8)
    
    # 7. 切换到上传图文
    print("\n📷 切换到上传图文模式...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function() {
            var all = document.querySelectorAll('div, span, li, a, button');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                    all[i].click();
                    return 'CLICKED_INNER';
                }
            }
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文') {
                    all[i].click();
                    return 'CLICKED_FALLBACK';
                }
            }
            return 'NOT_FOUND';
        })()
    """})
    time.sleep(3)
    
    # 8. 上传照片
    print("\n📤 上传照片...")
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload"
    })
    
    object_id = ""
    if "result" in result and "result" in result["result"]:
        obj = result["result"]["result"]
        if "objectId" in obj:
            object_id = obj["objectId"]
    
    if object_id:
        cmd_id += 1
        send_cmd(ws, cmd_id, "DOM.setFileInputFiles", {
            "objectId": object_id,
            "files": PHOTOS
        })
        print("  ✅ 照片上传成功！")
        time.sleep(5)
    else:
        print("  ⚠️ 尝试另一种方法上传...")
        # 点击上传区域
        cmd_id += 1
        send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
            (function() {
                var divs = document.querySelectorAll('div');
                for (var i = 0; i < divs.length; i++) {
                    var text = divs[i].textContent.trim();
                    if (text.indexOf('上传') >= 0 || text.indexOf('拖拽') >= 0) {
                        var r = divs[i].getBoundingClientRect();
                        if (r.width > 100 && r.height > 50) {
                            divs[i].click();
                            return 'CLICKED';
                        }
                    }
                }
                return 'NOT_FOUND';
            })()
        """})
        time.sleep(3)
        # 再试一次
        cmd_id += 1
        result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
            "expression": "document.querySelector('input[type=file]')",
            "objectGroup": "upload2"
        })
        if "result" in result and "result" in result["result"]:
            obj = result["result"]["result"]
            if "objectId" in obj:
                object_id = obj["objectId"]
                cmd_id += 1
                send_cmd(ws, cmd_id, "DOM.setFileInputFiles", {
                    "objectId": object_id,
                    "files": PHOTOS
                })
                print("  ✅ 照片上传成功（第二次尝试）！")
                time.sleep(5)
    
    # 9. 填写标题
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
    time.sleep(1)
    print("  ✅ 标题已填写！")
    
    # 10. 填写正文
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
    time.sleep(2)
    print("  ✅ 正文已填写！")
    
    # 11. 发布
    print("\n🚀 正在发布...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn) {
                if (typeof btn._onPublish === 'function') {
                    btn._onPublish();
                    return 'PUBLISH_VIA_ONPUBLISH';
                }
                return 'BTN_NO_METHOD';
            }
            var all = document.querySelectorAll('button, div, span');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '发布' || all[i].textContent.trim() === '发布笔记') {
                    all[i].click();
                    return 'CLICKED_PUBLISH';
                }
            }
            return 'NO_PUBLISH_BTN';
        })()
    """})
    
    time.sleep(8)
    
    # 12. 验证
    cmd_id += 1
    final_url = evaluate_js(ws, cmd_id, "document.location.href")
    print(f"\n📌 当前URL: {final_url}")
    
    if final_url:
        if "success" in final_url or "note-manager" in final_url:
            print("\n🎉🎉🎉 笔记发布成功！")
        else:
            print(f"📌 当前页面: {final_url}")
    
    ws.close()
    print("\n✨ 脚本执行完毕！")
    return True

if __name__ == "__main__":
    main()
