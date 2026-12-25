#!/usr/bin/env python3
"""
小红书猫咪笔记发布脚本 - 完整流程
1. 切换到上传图文模式
2. 上传4张猫咪照片
3. 填写标题
4. 填写正文 + 话题
5. 发布
"""
import json
import time
import urllib.request
import os
import sys
from pathlib import Path
from websocket import create_connection

# anti_risk.py 位于上级 scripts/ 目录（本脚本已归档至 scripts/archive/，Issue #54）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from anti_risk import (
    RISK_DETECTED, RiskDetector, SessionLimiter,
    native_click_sync, random_delay_sync, setup_fingerprint_sync,
)

# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS = [
    str(IMG_DIR / "cat1.jpg"),
    str(IMG_DIR / "cat2.jpg"),
    str(IMG_DIR / "cat3.jpg"),
    str(IMG_DIR / "cat4.jpg")
]

TITLE = "每天都被猫咪可爱到晕古七！🥹💕"

BODY = """谁懂啊！我家这个小家伙真的太太太可爱了！！

每天回家第一件事就是找它，看到它圆溜溜的大眼睛盯着我，心都要被萌化了～那个软乎乎的小脑袋，粉嫩嫩的肉垫，还有毛茸茸的小肚子，每一处都可可爱爱的🥺

🌟 可爱暴击日常：
• 睡觉时缩成一团毛球，像个小天使👼
• 伸懒腰的时候小爪爪开花🌸
• 歪头杀看着我，能把我心都看化
• 玩累了往我腿上一躺就开始咕噜咕噜
• 偷偷看我然后被发现，超心虚的表情哈哈

有猫咪陪伴的日子真的太幸福了～每天都要被它可爱一万遍！你们家的小猫咪也是这么可爱的吗？😆

#猫咪 #小猫咪 #吸猫 #撸猫 #萌宠 #猫咪日常"""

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

def main():
    # ===== 发布前合规自检（Issue #65）：标题/正文确定后、填页前执行 =====
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    try:
        from compliance_check import pre_publish_from_env
        _compliance = pre_publish_from_env(TITLE, BODY)
        globals()["TITLE"], globals()["BODY"] = _compliance["title"], _compliance["body"]
        if _compliance["blocked"]:
            print("🚫 存在未处理的违禁词命中，已阻断本次发布，请人工改写后重试。")
            _sys.exit(2)
    except ImportError as _e:
        print(f"⚠️ 合规自检模块加载失败，跳过自检: {_e}")

    tabs = get_tabs()
    target = None
    for tab in tabs:
        url = tab.get("url", "")
        if "publish" in url:
            target = tab
            break
    if not target:
        for tab in tabs:
            url = tab.get("url", "")
            if "creator.xiaohongshu.com" in url:
                target = tab
                break
    if not target:
        target = tabs[0]
    
    ws_url = target["webSocketDebuggerUrl"]
    print(f"使用标签: {target.get('url', '')[:60]}")
    
    ws = create_connection(ws_url, timeout=30)
    cmd_id = 0

    # 防风控初始化：浏览器指纹伪装 + 会话限制器 + 风控检测器（Issue #24）
    cmd_id = setup_fingerprint_sync(send_cmd, ws, cmd_id + 1)
    limiter = SessionLimiter()
    detector = RiskDetector()

    def check_risk(stage):
        """风控实时熔断：检测到滑块验证码/风控提示时暂停并返回状态。"""
        status = detector.check_sync(lambda js: evaluate_sync(ws, js))
        if status == RISK_DETECTED:
            print(f"🛑 检测到风控拦截（{stage}），已暂停操作，状态: RISK_DETECTED")
            ws.close()
            exit(2)
        return status

    def evaluate_sync(ws_, js_code):
        r = send_cmd(ws_, 990001, "Runtime.evaluate", {
            "expression": js_code, "returnByValue": True})
        try:
            return r["result"]["result"]["value"]
        except (KeyError, TypeError):
            return None

    # ===== Step 1: 切换到"上传图文"模式（优先 CDP 原生鼠标事件，JS .click() 备用） =====
    print("\n=== 切换到上传图文模式 ===")
    check_risk("开始发布前")
    allowed, remaining = limiter.check_publish_limit()
    if not allowed:
        print(f"🛑 已达本会话发布上限（{limiter.max_publish} 篇），停止发布操作")
        ws.close()
        return
    print(f"  ℹ️ 本会话已发布 {limiter.publish_count}/{limiter.max_publish} 篇")

    cmd_id += 1
    pos = evaluate_sync(ws, """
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
        print("🖱️ 已通过 CDP 原生鼠标事件点击「上传图文」")
    else:
        cmd_id += 1
        result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
            "expression": """
            (function() {
                var all = document.querySelectorAll('div, span, li, a, button');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '上传图文') {
                        all[i].click();
                        return 'JS_CLICK_FALLBACK';
                    }
                }
                return 'NOT_FOUND';
            })()
            """
        })
        if "result" in result and "result" in result["result"]:
            print(f"切换结果(JS备用): {result['result']['result']['value']}")

    random_delay_sync(3)
    
    # ===== Step 2: 上传照片 =====
    print("\n=== 上传照片 ===")
    
    # 找到文件输入元素
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": """
        (function() {
            var fileInput = document.querySelector('input[type=file].upload-input, input[type=file]');
            if (fileInput) {
                // 获取objectId引用
                return JSON.stringify({found: true, tag: fileInput.tagName, id: fileInput.id, className: fileInput.className.substring(0, 50)});
            }
            // 也可能是隐藏的file input
            var allInputs = document.querySelectorAll('input[type=file]');
            if (allInputs.length > 0) {
                return JSON.stringify({found: true, count: allInputs.length, tag: allInputs[0].tagName, className: allInputs[0].className.substring(0, 50)});
            }
            return JSON.stringify({found: false, hint: 'no file input, checking visible elements...'});
        })()
        """
    })
    if "result" in result and "result" in result["result"]:
        val = json.loads(result["result"]["result"]["value"])
        print(f"文件输入: {val}")
    
    # 先点击上传区域，看看是否会出现文件选择器
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": """
        (function() {
            // 找上传图文区域的点击区域
            // 查找包含文字"上传图文"或"拖拽"的元素
            var all = document.querySelectorAll('div, span');
            for (var i = 0; i < all.length; i++) {
                var text = all[i].textContent.trim();
                if ((text.indexOf('拖拽') >= 0 || text.indexOf('点击上传') >= 0) && all[i].children.length > 0) {
                    all[i].click();
                    return '点击了上传区域';
                }
            }
            // 找大面积的上传区域
            var divs = document.querySelectorAll('div');
            for (var i = 0; i < divs.length; i++) {
                var r = divs[i].getBoundingClientRect();
                if (r.width > 200 && r.height > 100 && divs[i].children.length > 0) {
                    var text = divs[i].textContent.trim();
                    if (text.indexOf('上传') >= 0 || text.indexOf('拖拽') >= 0) {
                        divs[i].click();
                        return '点击了大面积上传区域';
                    }
                }
            }
            return '未找到可点击的上传区域';
        })()
        """
    })
    if "result" in result and "result" in result["result"]:
        print(f"上传区域点击: {result['result']['result']['value']}")
    
    time.sleep(3)
    
    # 重新查找file input
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]') !== null"
    })
    if "result" in result and "result" in result["result"]:
        has_file_input = result["result"]["result"]["value"]
        print(f"文件输入元素存在: {has_file_input}")
    
    if has_file_input:
        # 获取 objectId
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
                print(f"获取到 objectId: {object_id[:30]}...")
        
        if object_id:
            # 上传文件
            cmd_id += 1
            upload_cmd = {
                "id": cmd_id,
                "method": "DOM.setFileInputFiles",
                "params": {
                    "objectId": object_id,
                    "files": PHOTOS
                }
            }
            result = send_cmd(ws, cmd_id, "DOM.setFileInputFiles", upload_cmd["params"])
            print(f"上传结果: {result.get('result', {}).get('success', 'ok')}")
            random_delay_sync(4)
            print("✅ 照片上传成功！等待预览加载...")

    random_delay_sync(2)
    
    # ===== Step 3: 填写标题 =====
    print("\n=== 填写标题 ===")
    title_escaped = TITLE.replace('"', '\\"')
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": f"""
        (function() {{
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {{
                var p = inputs[i].placeholder || '';
                if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0 || p.indexOf('作品') >= 0) {{
                    var ns = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    ns.call(inputs[i], '{title_escaped}');
                    inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                    inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                    return '标题已设置: ' + inputs[i].value.substring(0, 30);
                }}
            }}
            return '未找到标题输入框, inputs数量: ' + inputs.length;
        }})()
        """
    })
    if "result" in result and "result" in result["result"]:
        print(f"标题: {result['result']['result']['value']}")

    random_delay_sync(1)
    
    # ===== Step 4: 填写正文 =====
    print("\n=== 填写正文 ===")
    # 将body转为JSON字符串传给JavaScript
    body_json = json.dumps(BODY, ensure_ascii=False)
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": f"""
        (function() {{
            var bodyText = {body_json};
            var divs = document.querySelectorAll('[contenteditable=true]');
            for (var i = 0; i < divs.length; i++) {{
                if (divs[i].textContent.trim().length === 0 || divs[i].textContent.indexOf('说点什么') >= 0) {{
                    divs[i].focus();
                    var sel = window.getSelection();
                    sel.selectAllChildren(divs[i]);
                    document.execCommand('insertText', false, bodyText);
                    return '正文已设置, 长度: ' + divs[i].textContent.length;
                }}
            }}
            // 如果没找到空的内容区域，找第一个
            if (divs.length > 0) {{
                divs[0].focus();
                divs[0].innerHTML = '';
                var sel = window.getSelection();
                sel.selectAllChildren(divs[0]);
                document.execCommand('insertText', false, bodyText);
                return '正文已设置(强制), 长度: ' + divs[0].textContent.length;
            }}
            return '未找到正文区域, divs数量: ' + divs.length;
        }})()
        """
    })
    if "result" in result and "result" in result["result"]:
        print(f"正文: {result['result']['result']['value']}")

    random_delay_sync(2)

    # ===== Step 5: 发布（先校验风控状态） =====
    print("\n=== 发布笔记 ===")
    check_risk("发布前")
    random_delay_sync(2)
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": """
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn) {
                if (typeof btn._onPublish === 'function') {
                    btn._onPublish();
                    return '调用_onPublish发布成功';
                }
                return '找到按钮但_onPublish不可用';
            }
            // 备用:找发布按钮
            var all = document.querySelectorAll('button, div, span');
            for (var i = 0; i < all.length; i++) {
                var text = all[i].textContent.trim();
                if (text === '发布' || text === '发布笔记') {
                    all[i].click();
                    return '点击了发布按钮: ' + all[i].tagName + ' ' + text;
                }
            }
            return '未找到发布按钮';
        })()
        """
    })
    if "result" in result and "result" in result["result"]:
        print(f"发布结果: {result['result']['result']['value']}")

    random_delay_sync(5)
    
    # 检查发布结果
    cmd_id += 1
    result = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.location.href"
    })
    if "result" in result and "result" in result["result"]:
        final_url = result["result"]["result"]["value"]
        print(f"\n最终URL: {final_url}")
        
        if "success" in final_url or "note-manager" in final_url:
            print("\n🎉🎉🎉 笔记发布成功！")
            limiter.increment("publish")
            print(f"  ℹ️ 本会话发布计数: {limiter.publish_count}/{limiter.max_publish}")
        else:
            print(f"\n当前URL: {final_url}")
            check_risk("发布后")
    
    ws.close()

if __name__ == "__main__":
    main()
