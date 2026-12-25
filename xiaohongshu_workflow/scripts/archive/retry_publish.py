#!/usr/bin/env python3
"""
尝试通过点击发布按钮直接发布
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
print(f"🔌 连接: {target.get('url','')[:60]}...")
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

# 先看看发布按钮所在的完整DOM结构
publish_btn_info = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (!btn) return 'NO_BTN';
        var info = {};
        info.tag = 'xhs-publish-btn';
        info.outer = btn.outerHTML.substring(0, 500);
        // 遍历所有属性
        info.keys = Object.getOwnPropertyNames(btn).filter(k => typeof btn[k] !== 'function').join(',');
        info.funcs = Object.getOwnPropertyNames(btn).filter(k => typeof btn[k] === 'function').join(',');
        // 看看附近有没有真实的按钮
        var parent = btn.parentElement;
        if (parent) {
            info.parentInner = parent.innerHTML.substring(0, 300);
        }
        return JSON.stringify(info);
    })()
""")
print(f"🔘 发布按钮详情: {publish_btn_info}")

# 尝试直接调用内部的发布方法
print("\n🔄 尝试通过Vue内部方法发布...")
result = ev("""
    (function() {
        var btn = document.querySelector('xhs-publish-btn');
        if (!btn) return 'NO_BTN';
        
        // 尝试方法1: _onPublish
        if (typeof btn._onPublish === 'function') {
            try {
                btn._onPublish();
                return 'SUCCESS_onPublish';
            } catch(e) {
                return 'ERROR_onPublish: ' + e.message;
            }
        }
        
        // 尝试方法2: 触发Vue事件
        btn.dispatchEvent(new CustomEvent('publish'));
        return 'DISPATCHED_publish_event';
    })()
""")
print(f"  发布调用结果: {result}")
time.sleep(5)

# 检查页面变化
url_after = ev("document.location.href")
print(f"\n📌 URL变化: {url_after}")

# 看看是否有弹窗/提示
toast_check = ev("""
    (function() {
        var text = document.body.textContent;
        // 检查各种成功提示
        var checks = [
            '发布成功', '发布中', '笔记已发布', '提交成功',
            '发布失败', '请登录', '验证',  '违规'
        ];
        var found = [];
        for (var c of checks) {
            if (text.indexOf(c) >= 0) found.push(c);
        }
        // 检查是否有弹窗/遮罩层
        var dialogs = document.querySelectorAll('[class*=dialog], [class*=modal], [class*=toast], [class*=mask]');
        return JSON.stringify({
            found_texts: found,
            dialog_count: dialogs.length,
            url: document.location.href
        });
    })()
""")
print(f"📋 状态检查: {toast_check}")

# 如果没有变化，可能_onPublish是异步的，再等一下
if 'publish' in str(url_after):
    print("\n⏳ 等待发布结果...")
    time.sleep(10)
    
    url_after2 = ev("document.location.href")
    toast_check2 = ev("""
        (function() {
            var text = document.body.textContent;
            if (text.indexOf('发布成功') >= 0) return 'PUBLISH_SUCCESS';
            if (text.indexOf('发布中') >= 0 || text.indexOf('提交') >= 0) return 'PUBLISHING';
            var btns = document.querySelectorAll('xhs-publish-btn');
            if (btns.length === 0) return 'BTN_GONE - MAYBE_SUCCESS';
            return 'STILL_ON_PAGE';
        })()
    """)
    print(f"📌 URL: {url_after2}")
    print(f"📋 状态: {toast_check2}")

ws.close()
