#!/usr/bin/env python3
"""
小红书发布：阿根廷2-1英格兰，晋级世界杯决赛
"""
import json, time, urllib.request, os
from pathlib import Path
from websocket import create_connection

# ===== 配置 =====
# 图片目录：优先环境变量 XHS_IMG_DIR，否则用户主目录下 image/（跨平台，自动创建）
IMG_DIR = Path(os.environ.get("XHS_IMG_DIR", str(Path.home() / "image")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS = [
    str(IMG_DIR / "argentina_messi_1.png"),
    str(IMG_DIR / "argentina_messi_2.png")
]

TITLE = "阿根廷又双叒绝杀了！连续4场！英格兰92分钟被逆转😭🔥"

BODY = """熬夜看完这场世界杯半决赛，到现在心脏还在狂跳！🇦🇷🇦🇷🇦🇷

阿根廷2-1逆转英格兰，连续4场淘汰赛绝杀，这剧本谁敢这么写？！

下半场英格兰先由安东尼·戈登进球，看起来稳了...

但别忘了，对面有梅西！🔥

第85分钟，梅西助攻恩佐·费尔南德斯扳平！
第92分钟，梅西又助攻劳塔罗·马丁内斯头球绝杀！！

从地狱到天堂只用了7分钟！阿根廷的韧性太恐怖了😭

7月20日，阿根廷vs西班牙，卫冕冠军vs欧洲冠军，这场决赛我必看！

你们支持谁？🇦🇷vs🇪🇸

#世界杯 #阿根廷 #梅西 #足球 #体育 #绝杀 #英格兰 #世界杯决赛"""

# ===== CDP 工具 =====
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

def main():
    # 1. 连接Chrome
    print("📡 连接Chrome...")
    tabs = get_tabs()
    target = None
    for tab in tabs:
        url = tab.get("url", "")
        if "publish" in url and "creator.xiaohongshu.com" in url:
            target = tab; break
    if not target:
        for tab in tabs:
            if "creator.xiaohongshu.com" in tab.get("url", ""):
                target = tab; break
    
    if not target:
        print("❌ 找不到小红书发布页")
        return
    
    ws_url = target["webSocketDebuggerUrl"]
    ws = create_connection(ws_url, timeout=30)
    cmd_id = 0
    print(f"✅ 已连接到小红书发布页")

    # 2. 切换到上传图文模式
    print("📋 切换到上传图文...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function(){
            var all = document.querySelectorAll('div, span, li, a, button');
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='上传图文' && all[i].children.length===0){
                    all[i].click();return 'OK';
                }
            }
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='上传图文'){
                    all[i].click();return 'OK_F';
                }
            }
            return 'NO';
        })()
    """})
    time.sleep(3)

    # 3. 上传照片
    print(f"📤 上传 {len(PHOTOS)} 张照片...")
    cmd_id += 1
    r = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload"
    })
    obj_id = r.get("result",{}).get("result",{}).get("objectId","")
    if obj_id:
        cmd_id += 1
        send_cmd(ws, cmd_id, "DOM.setFileInputFiles",
            {"objectId": obj_id, "files": PHOTOS})
        print("✅ 照片上传成功")
    else:
        print("⚠️ 找不到文件上传控件")
    time.sleep(4)

    # 4. 填写标题
    print("✏️ 填写标题...")
    title_safe = TITLE.replace('"', '\\"').replace("'", "\\'")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function(){{
            var inputs = document.querySelectorAll('input');
            for(var i=0;i<inputs.length;i++){{
                var p=inputs[i].placeholder||'';
                if(p.indexOf('标题')>=0 || p.indexOf('title')>=0 || p.indexOf('作品')>=0){{
                    var ns=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
                    ns.call(inputs[i],'{title_safe}');
                    inputs[i].dispatchEvent(new Event('input',{{bubbles:true}}));
                    inputs[i].dispatchEvent(new Event('change',{{bubbles:true}}));
                    return 'OK';
                }}
            }}
            return 'NO';
        }})()
    """})
    time.sleep(1)
    print(f"✅ 标题已填写")

    # 5. 填写正文
    print("✏️ 填写正文...")
    body_json = json.dumps(BODY, ensure_ascii=False)
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": f"""
        (function(){{
            var t={body_json};
            var divs=document.querySelectorAll('[contenteditable=true]');
            for(var i=0;i<divs.length;i++){{
                if(divs[i].textContent.trim().length===0 || divs[i].textContent.trim().indexOf('说点什么')>=0){{
                    divs[i].focus();
                    var sel=window.getSelection();
                    sel.selectAllChildren(divs[i]);
                    document.execCommand('insertText',false,t);
                    return 'OK';
                }}
            }}
            if(divs.length>0){{
                divs[0].focus();
                divs[0].innerHTML='';
                var sel=window.getSelection();
                sel.selectAllChildren(divs[0]);
                document.execCommand('insertText',false,t);
                return 'OK_FORCE';
            }}
            return 'NO';
        }})()
    """})
    time.sleep(2)
    print(f"✅ 正文已填写")

    # 6. 发布
    print("🚀 点击发布...")
    cmd_id += 1
    send_cmd(ws, cmd_id, "Runtime.evaluate", {"expression": """
        (function(){
            var btn=document.querySelector('xhs-publish-btn');
            if(btn && typeof btn._onPublish==='function'){
                btn._onPublish();return 'PUBLISH_OK';
            }
            var all=document.querySelectorAll('button,div,span');
            for(var i=0;i<all.length;i++){
                if(all[i].textContent.trim()==='发布'){all[i].click();return 'CLICKED_PUBLISH';}
            }
            return 'NO_BTN';
        })()
    """})
    time.sleep(5)

    # 7. 验证
    cmd_id += 1
    url = send_cmd(ws, cmd_id, "Runtime.evaluate", {
        "expression": "document.location.href",
        "returnByValue": True
    })
    final = url.get("result",{}).get("result",{}).get("value","")
    if "success" in final or "note-manager" in final:
        print("🎉 笔记发布成功！")
    else:
        print(f"📌 当前URL: {final}")
    ws.close()

if __name__ == "__main__":
    main()
