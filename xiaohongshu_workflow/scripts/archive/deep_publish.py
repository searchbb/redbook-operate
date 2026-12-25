#!/usr/bin/env python3
"""
深度分析发布按钮并尝试多种发布方式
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
    for _ in range(60):
        r = json.loads(ws.recv())
        if r.get("id") == cmd_id: return r
    return {}

def ev(js):
    r = sc("Runtime.evaluate", {"expression": js, "returnByValue": True})
    try: return r["result"]["result"]["value"]
    except: return None

# 1. 先检查现在在哪个tab（图文/视频）
active_tab = ev("""
    (function() {
        var all = document.querySelectorAll('[class*=tab], [class*=Tab], li, div[role=tab]');
        var results = [];
        for (var i = 0; i < all.length; i++) {
            var text = all[i].textContent.trim();
            if (text === '上传图文' || text === '上传视频') {
                var cls = all[i].className || '';
                var isActive = cls.indexOf('active') >= 0 || cls.indexOf('current') >= 0 || cls.indexOf('selected') >= 0 || all[i].getAttribute('aria-selected') === 'true';
                results.push({text: text, active: isActive, cls: cls.substring(0, 30)});
            }
        }
        return JSON.stringify(results);
    })()
""")
print(f"📑 当前标签: {active_tab}")

# 2. 深度查找所有可见的含"发布"文本的元素及其父元素
all_publish_elements = ev("""
    (function() {
        var all = document.querySelectorAll('*');
        var results = [];
        for (var i = 0; i < all.length; i++) {
            var t = all[i].textContent.trim();
            if (t === '发布' || t === '发布笔记') {
                var rect = all[i].getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    results.push({
                        tag: all[i].tagName,
                        id: all[i].id,
                        classes: (all[i].className || '').substring(0, 50),
                        text: t,
                        x: Math.round(rect.x + rect.width/2),
                        y: Math.round(rect.y + rect.height/2),
                        w: Math.round(rect.width),
                        h: Math.round(rect.height),
                        depth: (function getDepth(el, d) { return el.parentElement ? getDepth(el.parentElement, d+1) : d; })(all[i], 0)
                    });
                }
            }
        }
        return JSON.stringify(results);
    })()
""")
print(f"🔍 所有'发布'元素: {all_publish_elements}")

# 3. 查看xhs-publish-btn的shadow DOM或内部内容
btn_children = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (!btn) return 'NO_BTN';
        // 检查是否有shadow root
        var shadow = btn.shadowRoot;
        if (shadow) {
            return 'HAS_SHADOW: ' + shadow.innerHTML.substring(0, 500);
        }
        // 看看内部内容
        var inner = btn.innerHTML;
        if (inner.trim().length > 0) {
            return 'INNER_HTML: ' + inner.substring(0, 500);
        }
        // 看看Vue内部状态
        var props = {};
        for (var key in btn) {
            if (btn.hasOwnProperty(key) || typeof btn[key] !== 'function') {
                try { props[key] = String(btn[key]).substring(0, 50); } catch(e) {}
            }
        }
        return 'NO_INNER: ' + JSON.stringify(props);
    })()
""")
print(f"🔬 按钮内部: {btn_children}")

# 4. 如果有找到"发布"文本的可见元素，点击它
try:
    elements = json.loads(all_publish_elements)
    if isinstance(elements, list) and len(elements) > 0:
        # 选择深度最大的（最内层）元素
        elements.sort(key=lambda e: -e['depth'])
        target = elements[0]
        print(f"\n🖱️ 点击最内层发布元素: {target['tag']} @ ({target['x']}, {target['y']})")
        
        sc("Input.dispatchMouseEvent", {
            "type": "mousePressed", "x": target["x"], "y": target["y"],
            "button": "left", "clickCount": 1
        })
        time.sleep(0.2)
        sc("Input.dispatchMouseEvent", {
            "type": "mouseReleased", "x": target["x"], "y": target["y"],
            "button": "left", "clickCount": 1
        })
        time.sleep(5)
        
        # 检查结果
        status = ev("""
            (function() {
                var text = document.body.textContent;
                return JSON.stringify({
                    url: document.location.href,
                    has_success: text.indexOf('发布成功') >= 0 || text.indexOf('笔记已发布') >= 0,
                    btn_gone: document.querySelector('xhs-publish-btn') === null,
                    loading: text.indexOf('发布中') >= 0 || text.indexOf('提交中') >= 0
                });
            })()
        """)
        print(f"📌 点击后状态: {status}")
        
        # 再等一会
        time.sleep(10)
        
        status2 = ev("""
            (function() {
                return JSON.stringify({
                    url: document.location.href,
                    text_preview: document.body.textContent.substring(0, 200)
                });
            })()
        """)
        print(f"📌 最终状态: {status2}")
        
    else:
        # 没有找到"发布"文本，尝试直接在xhs-publish-btn上dispatch click事件
        print("\n🔄 未找到发布文本，尝试dispatch click事件...")
        click_result = ev("""
            (function() {
                var btn = document.querySelector('xhs-publish-btn');
                if (!btn) return 'NO_BTN';
                
                // 尝试各种触发方式
                var results = [];
                
                // 1. dispatchEvent click
                btn.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true}));
                results.push('dispatched_click');
                
                // 2. 也调用_onPublish
                if (typeof btn._onPublish === 'function') {
                    btn._onPublish();
                    results.push('called_onPublish');
                }
                
                return results.join(', ');
            })()
        """)
        print(f"  触发结果: {click_result}")
        time.sleep(8)
        
        final = ev("""
            (function() {
                return JSON.stringify({
                    url: document.location.href,
                    btn_exists: document.querySelector('xhs-publish-btn') !== null,
                    success_text: document.body.textContent.indexOf('发布成功') >= 0
                });
            })()
        """)
        print(f"  最终: {final}")
        
except json.JSONDecodeError as e:
    print(f"❌ 解析失败: {e}")

ws.close()
