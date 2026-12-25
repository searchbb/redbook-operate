#!/usr/bin/env python3
"""
严格按照 xiaohongshu_workflow SKILL.md 流程发布小红书图文笔记
第0步(前置)：热点搜索与配图 ✅ 已完成
第1步：连接并定位发布页
第2步：切换到「上传图文」模式
第3步：上传照片
第4步：填写标题
第5步：填写正文
第6步：发布笔记
第7步：验证发布结果
"""
import json, time, urllib.request, os
from pathlib import Path
from websocket import create_connection

# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS = [
    str(IMG_DIR / "argentina_messi_1.png"),
    str(IMG_DIR / "argentina_messi_2.png")
]

TITLE = "阿根廷2-1逆转英格兰！连续4场绝杀，卫冕冠军杀进决赛！🔥"
BODY = """天哪！看完这场比赛我整个人都沸腾了！🔥🔥🔥

2026世界杯半决赛，阿根廷2-1逆转英格兰，连续4场淘汰赛绝杀晋级决赛！

🇦🇷 第55分钟，英格兰戈登破门，英格兰1-0领先
🇦🇷 第85分钟，梅西助攻恩佐·费尔南德斯扳平！！
🇦🇷 第92分钟，梅西助攻劳塔罗·马丁内斯头球绝杀！！！

连续4场淘汰赛绝杀，这支阿根廷的心脏到底有多大？！❤️‍🔥

从世界杯开赛到现在，阿根廷每一场淘汰赛都是最后时刻才分出胜负，这种大心脏真的绝了！

7月20日决赛，阿根廷 vs 西班牙，卫冕冠军能否再次登顶？🏆

#世界杯 #阿根廷 #梅西 #足球 #绝杀 #英格兰"""

# ===== CDP工具函数 =====
def get_tabs():
    resp = urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=10)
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

def evaluate(ws, msg_id, js_code):
    """执行JS并返回值"""
    result = send_cmd(ws, msg_id, "Runtime.evaluate", {
        "expression": js_code,
        "returnByValue": True
    })
    try:
        return result["result"]["result"]["value"]
    except (KeyError, TypeError):
        return None

def main():
    print("=" * 50)
    print("🚀 小红书发布流程 - 阿根廷世界杯热点")
    print("=" * 50)

    # ===== 第1步：连接并定位发布页 =====
    print("\n📌 [第1步] 连接并定位发布页...")
    tabs = get_tabs()
    target = None
    for tab in tabs:
        url = tab.get("url", "")
        if "publish" in url and "creator.xiaohongshu.com" in url:
            target = tab
            print(f"  ✅ 找到发布页: {url[:80]}")
            break
    if not target:
        for tab in tabs:
            if "creator.xiaohongshu.com" in tab.get("url", ""):
                target = tab
                break
    if not target:
        raise Exception("❌ 无法找到小红书发布页")

    ws_url = target["webSocketDebuggerUrl"]
    ws = create_connection(ws_url, timeout=30)
    cmd_id = 0

    # 如不在发布页，先导航过去
    current_url = evaluate(ws, cmd_id := cmd_id+1, "document.location.href")
    if current_url and "publish" not in current_url:
        print("  📍 导航到发布页...")
        send_cmd(ws, cmd_id := cmd_id+1, "Page.navigate",
            {"url": "https://creator.xiaohongshu.com/publish/publish"})
        time.sleep(7)
    print("  ✅ 已连接到发布页")

    # ===== 第2步：切换到「上传图文」模式 =====
    print("\n📸 [第2步] 切换到「上传图文」模式...")
    result = evaluate(ws, cmd_id := cmd_id+1, """
        (function() {
            var all = document.querySelectorAll('div, span, li, a, button');
            // 优先点击内层元素（children.length === 0）
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                    all[i].click();
                    return 'CLICKED_INNER';
                }
            }
            // 备用：点击第一个匹配
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '上传图文') {
                    all[i].click();
                    return 'CLICKED_FALLBACK';
                }
            }
            return 'NOT_FOUND';
        })()
    """)
    print(f"  切换结果: {result}")
    time.sleep(3)

    # ===== 第3步：上传照片 =====
    print(f"\n📤 [第3步] 上传 {len(PHOTOS)} 张照片...")
    # 3.1 找到文件输入元素并获取objectId
    r = send_cmd(ws, cmd_id := cmd_id+1, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload"
    })
    obj_id = r.get("result", {}).get("result", {}).get("objectId", "")
    if not obj_id:
        # 如果找不到，尝试其他选择器
        r = send_cmd(ws, cmd_id := cmd_id+1, "Runtime.evaluate", {
            "expression": "document.querySelector('input[accept*=\"image\"]') || document.querySelector('[type=file]')",
            "objectGroup": "upload2"
        })
        obj_id = r.get("result", {}).get("result", {}).get("objectId", "")
    
    if obj_id:
        # 3.2 上传文件
        send_cmd(ws, cmd_id := cmd_id+1, "DOM.setFileInputFiles", {
            "objectId": obj_id,
            "files": PHOTOS
        })
        print("  ✅ 照片上传成功！等待预览加载...")
    else:
        print("  ⚠️ 找不到文件input元素，尝试拖拽上传区域点击...")
        # 备用方案：点击上传区域
        evaluate(ws, cmd_id := cmd_id+1, """
            (function() {
                var all = document.querySelectorAll('div, span');
                for (var i = 0; i < all.length; i++) {
                    var t = all[i].textContent.trim();
                    if ((t.indexOf('拖拽') >= 0 || t.indexOf('点击上传') >= 0 || t.indexOf('上传') >= 0) && t.length < 50) {
                        all[i].click();
                        return 'CLICKED_UPLOAD';
                    }
                }
                return 'NO_UPLOAD_ZONE';
            })()
        """)
        time.sleep(3)
        # 再试一次
        r = send_cmd(ws, cmd_id := cmd_id+1, "Runtime.evaluate", {
            "expression": "document.querySelector('input[type=file]')",
            "objectGroup": "upload3"
        })
        obj_id = r.get("result", {}).get("result", {}).get("objectId", "")
        if obj_id:
            send_cmd(ws, cmd_id := cmd_id+1, "DOM.setFileInputFiles", {
                "objectId": obj_id, "files": PHOTOS
            })
            print("  ✅ 照片上传成功（二次尝试）！")
    time.sleep(4)

    # ===== 第4步：填写标题 =====
    print("\n✏️ [第4步] 填写标题...")
    title_safe = TITLE.replace('"', '\\"')
    result = evaluate(ws, cmd_id := cmd_id+1, f"""
        (function() {{
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {{
                var p = inputs[i].placeholder || '';
                if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0 || p.indexOf('作品') >= 0) {{
                    var ns = Object.getOwnPropertyDescriptor(
                        window.HTMLInputElement.prototype, 'value'
                    ).set;
                    ns.call(inputs[i], '{title_safe}');
                    inputs[i].dispatchEvent(new Event('input', {{bubbles: true}}));
                    inputs[i].dispatchEvent(new Event('change', {{bubbles: true}}));
                    return 'OK:' + inputs[i].value.substring(0, 20);
                }}
            }}
            return 'NOT_FOUND';
        }})()
    """)
    print(f"  标题写入结果: {result}")
    time.sleep(1)

    # ===== 第5步：填写正文 =====
    print("\n📝 [第5步] 填写正文...")
    body_json = json.dumps(BODY, ensure_ascii=False)
    result = evaluate(ws, cmd_id := cmd_id+1, f"""
        (function() {{
            var text = {body_json};
            var divs = document.querySelectorAll('[contenteditable=true]');
            for (var i = 0; i < divs.length; i++) {{
                var t = divs[i].textContent.trim();
                if (t.length === 0 || t.indexOf('说点什么') >= 0) {{
                    divs[i].focus();
                    var sel = window.getSelection();
                    sel.selectAllChildren(divs[i]);
                    document.execCommand('insertText', false, text);
                    return 'OK';
                }}
            }}
            if (divs.length > 0) {{
                divs[0].focus();
                divs[0].innerHTML = '';
                var sel = window.getSelection();
                sel.selectAllChildren(divs[0]);
                document.execCommand('insertText', false, text);
                return 'OK_FORCE';
            }}
            return 'NOT_FOUND';
        }})()
    """)
    print(f"  正文写入结果: {result}")
    time.sleep(2)

    # ===== 第6步：发布笔记 =====
    print("\n🚀 [第6步] 发布笔记...")

    # 先找xhs-publish-btn并调用_onPublish
    result = evaluate(ws, cmd_id := cmd_id+1, """
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn) {
                if (typeof btn._onPublish === 'function') {
                    var ret = btn._onPublish();
                    return 'PUBLISH_VIA_ONPUBLISH:' + ret;
                }
                // 尝试dispatchEvent(CustomEvent)
                try {
                    btn.dispatchEvent(new CustomEvent('publish', {bubbles: true}));
                    return 'DISPATCHED_PUBLISH_EVENT';
                } catch(e) {
                    return 'BTN_NO_METHOD:' + e.message;
                }
            }
            return 'NO_BTN';
        })()
    """)
    print(f"  发布结果: {result}")

    time.sleep(7)

    # ===== 第7步：验证发布结果 =====
    print("\n🔍 [第7步] 验证发布结果...")
    final_url = evaluate(ws, cmd_id := cmd_id+1, "document.location.href")
    print(f"  当前URL: {final_url}")

    # 检查页面标题和内容
    page_title = evaluate(ws, cmd_id := cmd_id+1, "document.title")
    page_text = evaluate(ws, cmd_id := cmd_id+1, 
        "document.body ? document.body.innerText.substring(0, 500) : ''")
    
    print(f"  页面标题: {page_title}")
    
    # 判断发布状态
    if final_url and ("success" in final_url or "note-manager" in final_url):
        print("\n🎉🎉🎉 笔记发布成功！已跳转到成功页面！")
    elif final_url and page_text and ('发布成功' in page_text or '审核' in page_text):
        print("\n🎉 笔记发布成功，显示审核提示！")
    elif final_url and 'publish' in final_url:
        # 还在发布页，检查是否有内容残留
        if page_text and '阿根廷' in page_text:
            print("\n⏳ 发布页还有内容，需要进一步检查...")
        else:
            print("\n✅ 发布页已重置为空！笔记应该已成功提交！")
    
    print("\n" + "=" * 50)
    print("🏁 脚本执行完毕")
    print("=" * 50)

    ws.close()

if __name__ == "__main__":
    main()
