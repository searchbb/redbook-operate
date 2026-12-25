#!/usr/bin/env python3
"""
小红书评论回复完整脚本

流程：
1. 导航到通知中心
2. 切换到「评论和@」标签
3. 逐条评论：点击「回复」→ 输入回复内容 → 点击「发送」

用法：
    python3 reply_comments.py

配置：
    修改 REPLIES 列表，设置每条评论的关键词和回复内容
"""
import asyncio, json, urllib.request
import websockets

# ===== 配置 =====
REPLIES = [
    {"keyword": "评论关键词1", "reply": "回复内容1"},
    {"keyword": "评论关键词2", "reply": "回复内容2"},
]

# ===== CDP 工具 =====
async def send_cdp(ws, msg_id, method, params=None):
    cmd = {"id": msg_id, "method": method}
    if params:
        cmd["params"] = params
    await ws.send(json.dumps(cmd))
    await asyncio.sleep(1.0)
    for _ in range(10):
        try:
            resp = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(resp)
            if data.get("id") == msg_id:
                return data
        except (asyncio.TimeoutError, json.JSONDecodeError):
            continue
    return {"id": msg_id, "result": {"result": {"value": None}}}

async def evaluate(ws, msg_id, js_code):
    result = await send_cdp(ws, msg_id, "Runtime.evaluate", {
        "expression": js_code, "returnByValue": True
    })
    try:
        return result["result"]["result"]["value"]
    except (KeyError, TypeError):
        return result

# ===== 主流程 =====
async def main():
    url = "http://127.0.0.1:9222/json"
    with urllib.request.urlopen(url, timeout=5) as resp:
        tabs = json.loads(resp.read().decode())

    target = None
    for tab in tabs:
        if tab.get("type") == "page" and "xiaohongshu" in tab.get("url", ""):
            target = tab
            break
    if not target:
        for tab in tabs:
            if tab.get("type") == "page":
                target = tab
                break

    if not target:
        print("❌ 找不到可用的 Chrome 标签页")
        return

    print(f"✅ 找到标签页: {target['url'][:80]}")
    ws_url = target["webSocketDebuggerUrl"]
    cmd_id = 0

    async with websockets.connect(ws_url, max_size=2**20) as ws:
        # 1. 导航到通知中心
        print("→ 导航到通知中心...")
        cmd_id += 1
        await send_cdp(ws, cmd_id, "Page.navigate",
            {"url": "https://www.xiaohongshu.com/notification"})
        await asyncio.sleep(8)

        # 2. 切换到「评论和@」标签
        print("→ 切换到「评论和@」标签...")
        cmd_id += 1
        r = await evaluate(ws, cmd_id, """
            (function() {
                var tabs = document.querySelectorAll('.tab-item');
                for (var i = 0; i < tabs.length; i++) {
                    if (tabs[i].textContent.trim().indexOf('评论') >= 0) {
                        tabs[i].click(); return 'SWITCHED';
                    }
                }
                var all = document.querySelectorAll('div, span, a');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '评论和@') {
                        all[i].click(); return 'SWITCHED_F';
                    }
                }
                return 'NOT_FOUND';
            })()
        """)
        print(f"  结果: {r}")
        await asyncio.sleep(4)

        # 3. 逐条回复
        for i, item in enumerate(REPLIES):
            keyword_json = json.dumps(item["keyword"], ensure_ascii=False)
            reply_json = json.dumps(item["reply"], ensure_ascii=False)
            print(f"\n→ 回复评论 {i+1}: '{item['keyword']}' → '{item['reply']}'")

            # 3.1 点击回复按钮
            cmd_id += 1
            r = await evaluate(ws, cmd_id, f"""
                (function() {{
                    var keyword = {keyword_json};
                    var allDivs = document.querySelectorAll('div');
                    for (var i = 0; i < allDivs.length; i++) {{
                        var d = allDivs[i]; var text = d.textContent.trim();
                        if (text.indexOf(keyword) >= 0 && text.indexOf('回复') >= 0 && text.length < 200) {{
                            var children = d.querySelectorAll('div, span, a, button');
                            for (var j = 0; j < children.length; j++) {{
                                if (children[j].textContent.trim() === '回复' && children[j].children.length === 0) {{
                                    children[j].scrollIntoView({{block: 'center'}}); children[j].click();
                                    return 'CLICKED_REPLY';
                                }}
                            }}
                        }}
                    }}
                    var all = document.querySelectorAll('div, span, a, button');
                    for (var i = 0; i < all.length; i++) {{
                        if (all[i].textContent.trim() === '回复' && all[i].children.length === 0) {{
                            var parent = all[i].parentElement;
                            for (var d = 0; d < 3 && parent; d++) {{
                                if (parent.textContent.indexOf(keyword) >= 0) {{
                                    all[i].scrollIntoView({{block: 'center'}}); all[i].click();
                                    return 'CLICKED_REPLY_FALLBACK';
                                }}
                                parent = parent.parentElement;
                            }}
                        }}
                    }}
                    return 'NOT_FOUND';
                }})()
            """)
            print(f"  点击回复: {r}")
            await asyncio.sleep(2)

            # 3.2 输入回复内容
            cmd_id += 1
            r = await evaluate(ws, cmd_id, f"""
                (function() {{
                    var replyText = {reply_json};
                    var textareas = document.querySelectorAll('textarea');
                    for (var i = 0; i < textareas.length; i++) {{
                        var t = textareas[i]; var rect = t.getBoundingClientRect();
                        if (rect.width > 100 && rect.height > 20) {{
                            t.focus();
                            var ns = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
                            ns.call(t, replyText);
                            t.dispatchEvent(new Event('input', {{bubbles: true}}));
                            t.dispatchEvent(new Event('change', {{bubbles: true}}));
                            return 'TEXTAREA_OK';
                        }}
                    }}
                    var divs = document.querySelectorAll('[contenteditable=true]');
                    for (var i = 0; i < divs.length; i++) {{
                        var d = divs[i]; var rect = d.getBoundingClientRect();
                        if (rect.width > 100 && rect.height > 20) {{
                            d.focus();
                            var sel = window.getSelection();
                            sel.selectAllChildren(d);
                            document.execCommand('insertText', false, replyText);
                            return 'CONTENTEDITABLE_OK';
                        }}
                    }}
                    return 'NOT_FOUND';
                }})()
            """)
            print(f"  输入回复: {r}")
            await asyncio.sleep(1.5)

            # 3.3 发送回复
            cmd_id += 1
            r = await evaluate(ws, cmd_id, """
                (function() {
                    var all = document.querySelectorAll('div, span, button, a');
                    var candidates = [];
                    for (var i = 0; i < all.length; i++) {
                        var text = all[i].textContent.trim();
                        if ((text === '发送' || text === '提交' || text === '回复') && all[i].children.length === 0) {
                            var rect = all[i].getBoundingClientRect();
                            if (rect.width > 20 && rect.height > 15) candidates.push(all[i]);
                        }
                    }
                    if (candidates.length > 0) {
                        candidates[candidates.length - 1].scrollIntoView({block: 'center'});
                        candidates[candidates.length - 1].click(); return 'SENT';
                    }
                    return 'NOT_FOUND';
                })()
            """)
            print(f"  发送回复: {r}")
            await asyncio.sleep(3)

        print("\n🎉 所有评论回复完成！")

if __name__ == "__main__":
    asyncio.run(main())
