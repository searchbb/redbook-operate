#!/usr/bin/env python3
"""
用鼠标点击方式发布
"""
import json, logging, time, urllib.request
from websocket import create_connection

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("click_publish")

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
    try:
        return r["result"]["result"]["value"]
    except (KeyError, TypeError) as e:
        logger.warning("Runtime.evaluate 结果缺少取值字段: %r", e, exc_info=True)
        return None

# 1. 找xhs-publish-btn的坐标
btn_rect = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (!btn) return 'NO_BTN';
        var rect = btn.getBoundingClientRect();
        return JSON.stringify({
            x: Math.round(rect.x + rect.width/2),
            y: Math.round(rect.y + rect.height/2),
            w: Math.round(rect.width),
            h: Math.round(rect.height),
            visible: rect.width > 0 && rect.height > 0
        });
    })()
""")
print(f"🎯 xhs-publish-btn 位置: {btn_rect}")

# 2. 同时也找包含"发布"文本的最内层可见元素的坐标
publish_text_rect = ev("""
    (function() {
        var all = document.querySelectorAll('div, span, button, a');
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if (t === '发布' && all[i].children.length === 0) {
                var rect = all[i].getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    return JSON.stringify({
                        x: Math.round(rect.x + rect.width/2),
                        y: Math.round(rect.y + rect.height/2),
                        w: Math.round(rect.width),
                        h: Math.round(rect.height),
                        tag: all[i].tagName
                    });
                }
            }
        }
        return 'NOT_FOUND';
    })()
""")
print(f"🎯 '发布'文本位置: {publish_text_rect}")

# 尝试用鼠标点击
target_rect = None
try:
    if publish_text_rect != 'NOT_FOUND':
        target_rect = json.loads(publish_text_rect)
        print("\n🖱️ 点击'发布'文本按钮...")
    elif btn_rect != 'NO_BTN':
        target_rect = json.loads(btn_rect)
        print("\n🖱️ 点击xhs-publish-btn元素...")
    else:
        print("❌ 找不到发布按钮")
        ws.close()
        exit(1)
except (ValueError, KeyError, TypeError) as e:
    logger.error("解析发布按钮坐标失败: %s", e, exc_info=True)
    print("❌ 解析坐标失败")
    ws.close()
    exit(1)

# 点击
sc("Input.dispatchMouseEvent", {
    "type": "mousePressed",
    "x": target_rect["x"],
    "y": target_rect["y"],
    "button": "left",
    "clickCount": 1
})
time.sleep(0.2)
sc("Input.dispatchMouseEvent", {
    "type": "mouseReleased",
    "x": target_rect["x"],
    "y": target_rect["y"],
    "button": "left",
    "clickCount": 1
})
print("✅ 已点击发布按钮！")
time.sleep(8)

# 检查结果
final_url = ev("document.location.href")
success_text = ev("""
    (function() {
        var text = document.body.textContent;
        return JSON.stringify({
            url: document.location.href,
            has_success: text.indexOf('发布成功') >= 0 || text.indexOf('笔记已发布') >= 0,
            has_loading: text.indexOf('发布中') >= 0 || text.indexOf('提交') >= 0,
            has_error: text.indexOf('发布失败') >= 0 || text.indexOf('错误') >= 0,
            btn_exists: document.querySelector('xhs-publish-btn') !== null,
            page_text_preview: text.substring(0, 300)
        });
    })()
""")
print(f"\n📌 最终结果: {success_text}")

if final_url and ("success" in final_url or "note-manager" in final_url):
    print("\n🎉🎉🎉 笔记发布成功！")
elif 'has_success' in str(success_text) and 'true' in str(success_text):
    print("\n🎉🎉🎉 笔记发布成功！（页面提示确认）")
else:
    print("\n⚠️ 可能需要更多操作或检查")

ws.close()
