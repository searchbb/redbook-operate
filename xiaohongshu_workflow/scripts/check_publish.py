#!/usr/bin/env python3
"""
检查发布状态并重试发布
"""
import json, time, urllib.request
from websocket import create_connection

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

# 先检查当前页面状态
url = ev("document.location.href")
print(f"📌 当前URL: {url}")

# 检查页面上有没有提示信息
page_text = ev("document.body.textContent.substring(0, 2000)")
print(f"📄 页面内容前2000字:\n{page_text[:500]}...")

# 检查发布按钮状态
publish_btn = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (btn) {
            return JSON.stringify({
                tag: 'xhs-publish-btn',
                hasOnPublish: typeof btn._onPublish === 'function',
                attrs: Object.keys(btn).filter(k => k.startsWith('_') || k.startsWith('on')).join(',')
            });
        }
        // 找"发布"按钮
        var all = document.querySelectorAll('button, div, span');
        for (var i = 0; i < all.length; i++) {
            if (all[i].textContent.trim() === '发布') {
                return JSON.stringify({
                    tag: all[i].tagName,
                    text: all[i].textContent.trim(),
                    className: (all[i].className || '').substring(0, 50),
                    rect: JSON.stringify(all[i].getBoundingClientRect())
                });
            }
        }
        return 'NO_PUBLISH_BTN';
    })()
""")
print(f"\n🔘 发布按钮: {publish_btn}")

# 如果还有发布按钮，说明没发布成功，再试一次
if 'xhs-publish-btn' in str(publish_btn) or '发布' in str(publish_btn):
    print("\n🔄 尝试重新发布...")
    result = ev("""
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn && typeof btn._onPublish === 'function') {
                btn._onPublish();
                return 'PUBLISHED_via_onPublish';
            }
            var all = document.querySelectorAll('button, div, span');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '发布') {
                    all[i].click();
                    return 'CLICKED_' + all[i].tagName;
                }
            }
            return 'FAILED';
        })()
    """)
    print(f"  发布结果: {result}")
    time.sleep(10)
    
    final_url = ev("document.location.href")
    print(f"\n📌 最终URL: {final_url}")
    
    if final_url:
        if "success" in final_url or "note-manager" in final_url:
            print("\n🎉🎉🎉 笔记发布成功！")
        else:
            # 检查是否有成功提示
            success_text = ev("document.body.textContent.indexOf('发布成功') >= 0 || document.body.textContent.indexOf('笔记已发布') >= 0")
            print(f"\n  是否有成功提示: {success_text}")
            if success_text:
                print("\n🎉🎉🎉 笔记发布成功！（页面提示确认）")
else:
    print("\n✅ 看起来发布按钮已不存在，可能已经发布成功了！")

ws.close()
