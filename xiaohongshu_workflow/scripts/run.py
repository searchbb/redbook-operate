#!/usr/bin/env python3
"""
小红书图文笔记发布统一入口（Issue #54）

用法:
    python run.py check   （Windows / 无 python3 的环境）
    python3 run.py check  （Linux / macOS）
        环境自检: Python 依赖、Chrome 调试端口(9222)、小红书登录态提示

    python run.py publish \
        --photos "~/image/p1.jpg,~/image/p2.jpg,~/image/p3.jpg,~/image/p4.jpg" \
        --title "标题（不超过 20 字）" \
        --body "正文内容（不含 # 话题标签）" \
        --topics "话题1,话题2,话题3"
    （Windows 无 python3 时统一用 python 替代 python3）

前置条件:
    1. Chrome 以远程调试模式运行:
       google-chrome --remote-debugging-port=9222
    2. 已在 Chrome 中登录 creator.xiaohongshu.com（建议使用测试账号）
    3. 已安装依赖: pip install websocket-client

安全提示:
    - --remote-debugging-port=9222 会将已登录浏览器完全暴露给本机任意进程，
      仅限隔离测试环境使用，切勿在共享/生产环境开启。
    - 自动发布到真实账号存在合规与限流/封号风险，请先用测试账号验证。

防风控（Issue #24，scripts/anti_risk.py）:
    - 连接即设浏览器指纹伪装（UA/navigator/viewport）
    - 步骤间 ±30% 随机延迟（jitter 比例可配置）
    - 会话发布上限默认 3 篇/会话（constraints.json 可配置），达上限自动停止
    - 滑块验证码/风控提示实时熔断，命中返回退出码 4（RISK_DETECTED）
"""
import argparse
import glob
import json
import os
import sys
import time
import urllib.request

# Windows GBK 控制台兼容：统一 UTF-8 输出，避免中文/emoji 乱码或 stdout 为空
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

try:
    from websocket import create_connection
except ImportError:
    create_connection = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anti_risk import (  # noqa: E402
    RISK_DETECTED,
    RiskDetector,
    SessionLimiter,
    native_click_sync,
    random_delay_sync,
    setup_fingerprint_sync,
)

CDP_PORT = 9222
TITLE_MAX_LEN = 20
PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish"
# anti_risk CDP 命令使用独立 id 段，避免与 CDP 类自增 id 冲突
RISK_CMD_ID = 990000


def http_json(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def tab_healthy(ws_url, timeout=4):
    """探测标签页 WebSocket 是否可响应：发送低开销 Runtime.evaluate 命令。

    返回 True 表示该标签页 CDP 通信正常（可用），False 表示挂起/无响应。
    """
    try:
        ws = create_connection(ws_url, timeout=timeout)
        try:
            ws.send(json.dumps({
                "id": 424242,
                "method": "Runtime.evaluate",
                "params": {"expression": "1+1", "returnByValue": True},
            }))
            deadline = time.time() + timeout
            while time.time() < deadline:
                data = json.loads(ws.recv())
                if data.get("id") == 424242:
                    return True
            return False
        finally:
            try:
                ws.close()
            except Exception:
                pass
    except Exception:
        return False


def get_target_tab(port):
    """选择可用标签页。

    优先顺序：publish 发布页 → creator 创作页 → 任意小红书页 → 任意页面。
    每个候选先做 CDP 健康探测，跳过挂起无响应的标签页（避免 WebSocket 超时整体失败）。
    """
    tabs = http_json("http://127.0.0.1:%d/json" % port)
    candidates = [
        t for t in tabs
        if t.get("type") == "page" and "publish" in t.get("url", "")
    ]
    candidates += [
        t for t in tabs
        if t.get("type") == "page" and "creator.xiaohongshu" in t.get("url", "")
    ]
    candidates += [
        t for t in tabs
        if t.get("type") == "page" and "xiaohongshu" in t.get("url", "")
    ]
    candidates += [t for t in tabs if t.get("type") == "page"]
    # 去重（保持顺序）
    seen = set()
    unique = []
    for t in candidates:
        if t.get("id") not in seen:
            seen.add(t.get("id"))
            unique.append(t)

    for tab in unique:
        if tab_healthy(tab.get("webSocketDebuggerUrl", "")):
            return tab

    # 全部挂起：返回第一个候选并提示（由上层决定重试或停止）
    if unique:
        print("[!] 所有候选标签页 CDP 均无响应，将使用第一个候选（可能再次超时）")
        return unique[0]
    return None


def check_env(port, verbose=True):
    ok = True

    missing = []
    if create_connection is None:
        missing.append("websocket-client")
    try:
        import websockets  # noqa: F401
    except ImportError:
        missing.append("websockets")
    if missing:
        ok = False
        if verbose:
            print("[X] 缺少 Python 依赖: %s" % ", ".join(missing))
            print("    安装: pip install %s" % " ".join(missing))
    elif verbose:
        print("[OK] Python 依赖已安装 (websocket-client, websockets)")

    try:
        tabs = http_json("http://127.0.0.1:%d/json" % port, timeout=3)
        if verbose:
            print("[OK] Chrome 调试端口 %d 可访问（%d 个标签页）" % (port, len(tabs)))
        xhs = [t for t in tabs if "xiaohongshu" in t.get("url", "")]
        if xhs:
            if verbose:
                print("[OK] 检测到小红书标签页（登录态需人工确认）")
        else:
            if verbose:
                print("[!] 未检测到小红书标签页，请先在 Chrome 中登录 creator.xiaohongshu.com")
    except Exception as e:
        ok = False
        if verbose:
            print("[X] 无法连接 Chrome 调试端口 %d: %s" % (port, e))
            print("    启动: google-chrome --remote-debugging-port=%d" % port)

    if verbose:
        print("[!] 安全提醒: 9222 调试端口会将已登录浏览器暴露给本机任意进程，"
              "仅限隔离测试环境；自动发布请先用测试账号验证。")
    return ok


class CDP:
    def __init__(self, port, retries=3, backoff=(1, 2, 4)):
        self.retries = retries
        self.backoff = backoff
        tab = get_target_tab(port)
        if not tab:
            raise RuntimeError("Chrome 中没有可用标签页，请确认调试端口 %d 已启动" % port)
        self.ws = create_connection(tab["webSocketDebuggerUrl"], timeout=30)
        self.cmd_id = 0

    def send(self, method, params=None):
        """发送 CDP 命令并等待匹配响应；瞬时超时按退避重试（默认 3 次：1s/2s/4s）。"""
        last_err = None
        for attempt in range(self.retries + 1):
            self.cmd_id += 1
            cmd_id = self.cmd_id
            cmd = {"id": cmd_id, "method": method}
            if params:
                cmd["params"] = params
            try:
                self.ws.send(json.dumps(cmd))
                for _ in range(60):
                    data = json.loads(self.ws.recv())
                    if data.get("id") == cmd_id:
                        return data
                return {"error": "timeout"}
            except Exception as e:
                last_err = e
                if attempt < self.retries:
                    wait = self.backoff[attempt] if attempt < len(self.backoff) else self.backoff[-1]
                    print("[RETRY] CDP %s 失败（%s），%.1fs 后重试 %d/%d"
                          % (method, type(e).__name__, wait, attempt + 1, self.retries))
                    time.sleep(wait)
        raise RuntimeError("CDP 命令 %s 重试 %d 次仍失败: %s" % (method, self.retries, last_err))

    def ev(self, js):
        r = self.send("Runtime.evaluate", {"expression": js, "returnByValue": True})
        try:
            return r["result"]["result"]["value"]
        except (KeyError, TypeError):
            return None

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def js_str(text):
    return json.dumps(text, ensure_ascii=False)


def raw_send(ws, cmd_id, method, params=None):
    """以指定 id 直发 CDP 命令（anti_risk 同步 API 的 send_cmd 形态）。

    瞬时超时按退避重试（默认 3 次：1s/2s/4s），避免挂起标签页导致整体失败。
    """
    cmd = {"id": cmd_id, "method": method}
    if params:
        cmd["params"] = params
    last_err = None
    for attempt in range(4):
        try:
            ws.send(json.dumps(cmd))
            for _ in range(60):
                data = json.loads(ws.recv())
                if data.get("id") == cmd_id:
                    return data
            return {"error": "timeout"}
        except Exception as e:
            last_err = e
            if attempt < 3:
                wait = (1, 2, 4)[attempt]
                print("[RETRY] raw_send %s 失败（%s），%.1fs 后重试 %d/3"
                      % (method, type(e).__name__, wait, attempt + 1))
                time.sleep(wait)
    raise RuntimeError("CDP 命令 %s 重试 3 次仍失败: %s" % (method, last_err))


class AntiRiskGuard:
    """防风控守卫：会话上限 + 风控实时熔断（Issue #24）。"""

    def __init__(self, cdp):
        self.cdp = cdp
        self.limiter = SessionLimiter()
        self.detector = RiskDetector()

    def setup_fingerprint(self):
        """CDP 连接建立后立即设置浏览器指纹伪装（UA/navigator/viewport）。"""
        setup_fingerprint_sync(raw_send, self.cdp.ws, RISK_CMD_ID)

    def check_risk(self, stage):
        """风控实时熔断：命中滑块验证码/风控提示返回 RISK_DETECTED。"""
        status = self.detector.check_sync(lambda js: self.cdp.ev(js))
        if status == RISK_DETECTED:
            print("[RISK] 检测到风控拦截（%s），已熔断暂停，状态: RISK_DETECTED" % stage)
        return status

    def check_publish_limit(self):
        allowed, remaining = self.limiter.check_publish_limit()
        if not allowed:
            print("[LIMIT] 已达本会话发布上限（%d 篇），停止发布操作" % self.limiter.max_publish)
        return allowed


def navigate_to_publish(cdp):
    cdp.send("Page.navigate", {"url": PUBLISH_URL})
    random_delay_sync(6)


def switch_to_photo_mode(cdp):
    # 优先 CDP 原生鼠标事件（Input.dispatchMouseEvent），取不到坐标时回退 JS .click()
    pos = cdp.ev("""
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
        native_click_sync(raw_send, cdp.ws, RISK_CMD_ID, pos_dict["x"], pos_dict["y"])
        r = "NATIVE_CLICK"
    else:
        r = cdp.ev("""
            (function() {
                var all = document.querySelectorAll('div, span, li, a, button');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '上传图文' && all[i].children.length === 0) {
                        all[i].click(); return 'OK';
                    }
                }
                for (var i = 0; i < all.length; i++) {
                    if (all[i].textContent.trim() === '上传图文') {
                        all[i].click(); return 'OK_F';
                    }
                }
                return 'NO';
            })()
        """)
    random_delay_sync(3)
    return r


def upload_photos(cdp, photos):
    r = cdp.send("Runtime.evaluate", {
        "expression": "document.querySelector('input[type=file]')",
        "objectGroup": "upload",
    })
    obj_id = ""
    try:
        obj_id = r["result"]["result"]["objectId"]
    except (KeyError, TypeError):
        pass
    if not obj_id:
        raise RuntimeError("找不到文件上传输入框，请确认已切换到「上传图文」模式")
    cdp.send("DOM.setFileInputFiles", {"objectId": obj_id, "files": photos})
    random_delay_sync(4)


def fill_title(cdp, title):
    title_json = js_str(title)
    js = """
        (function() {
            var t = """ + title_json + """;
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {
                var p = inputs[i].placeholder || '';
                if (p.indexOf('标题') >= 0 || p.indexOf('title') >= 0) {
                    var ns = Object.getOwnPropertyDescriptor(
                        window.HTMLInputElement.prototype, 'value').set;
                    ns.call(inputs[i], t);
                    inputs[i].dispatchEvent(new Event('input', {bubbles: true}));
                    inputs[i].dispatchEvent(new Event('change', {bubbles: true}));
                    return 'OK';
                }
            }
            return 'NO';
        })()
    """
    r = cdp.ev(js)
    random_delay_sync(1)
    return r


def fill_body(cdp, body):
    body_json = js_str(body)
    js = """
        (function() {
            var t = """ + body_json + """;
            var divs = document.querySelectorAll('[contenteditable=true]');
            for (var i = 0; i < divs.length; i++) {
                var cur = divs[i].textContent.trim();
                if (cur.length === 0 || cur.indexOf('说点什么') >= 0) {
                    divs[i].focus();
                    var sel = window.getSelection();
                    sel.selectAllChildren(divs[i]);
                    document.execCommand('insertText', false, t);
                    return 'OK';
                }
            }
            if (divs.length > 0) {
                divs[0].focus();
                divs[0].innerHTML = '';
                var sel = window.getSelection();
                sel.selectAllChildren(divs[0]);
                document.execCommand('insertText', false, t);
            return 'OK_FORCE';
        }
        return 'NO';
    })()
    """
    r = cdp.ev(js)
    random_delay_sync(2)
    return r


def add_topic(cdp, topic):
    topic_json = js_str(topic)
    type_js = """
        (function() {
            var divs = document.querySelectorAll('[contenteditable=true]');
            for (var i = 0; i < divs.length; i++) {
                if (divs[i].textContent.trim().length > 0) {
                    divs[i].focus();
                    var range = document.createRange();
                    range.selectNodeContents(divs[i]);
                    range.collapse(false);
                    var sel = window.getSelection();
                    sel.removeAllRanges();
                    sel.addRange(range);
                    document.execCommand('insertText', false, ' #');
                    document.execCommand('insertText', false, """ + topic_json + """);
                    return 'TYPED';
                }
            }
            return 'NO_DIV';
        })()
    """
    cdp.ev(type_js)
    random_delay_sync(2.5)
    click_js = """
        (function() {
            var topicText = """ + topic_json + """;
            var allDivs = document.querySelectorAll('div');
            var candidates = [];
            for (var i = 0; i < allDivs.length; i++) {
                var d = allDivs[i];
                var rect = d.getBoundingClientRect();
                var style = window.getComputedStyle(d);
                if (rect.width > 100 && rect.height > 30 && rect.height < 600 &&
                    (style.position === 'absolute' || style.position === 'fixed' ||
                     parseInt(style.zIndex) > 10)) {
                    var children = d.querySelectorAll('div, span, li, a, p');
                    for (var j = 0; j < children.length; j++) {
                        var c = children[j];
                        var cRect = c.getBoundingClientRect();
                        var cText = c.textContent.trim();
                        if (cRect.width > 50 && cRect.height > 15 &&
                            cRect.height < 80 && cText.length > 0 &&
                            cText.length < 50 && c.children.length <= 2) {
                            var score = 0;
                            if (cText === topicText) score = 100;
                            else if (cText.indexOf(topicText) >= 0 && cText.indexOf('#') >= 0) score = 90;
                            else if (cText.indexOf(topicText) >= 0) score = 70;
                            else if (cText.indexOf('#') >= 0 && cText.length < 30) score = 40;
                            if (score > 0) {
                                candidates.push({el: c, score: score, text: cText});
                            }
                        }
                    }
                }
            }
            candidates.sort(function(a, b) { return b.score - a.score; });
            if (candidates.length > 0) {
                candidates[0].el.scrollIntoView({block: 'center'});
                candidates[0].el.click();
                return 'CLICKED: ' + candidates[0].text.substring(0, 30);
            }
            return 'NO_MATCH';
        })()
    """
    r = cdp.ev(click_js)
    random_delay_sync(2)
    return r


def click_publish(cdp):
    r = cdp.ev("""
        (function() {
            var btn = document.querySelector('xhs-publish-btn');
            if (btn) {
                if (typeof btn._onPublish === 'function') {
                    btn._onPublish(); return 'PUBLISH_OK';
                }
                return 'BTN_NO_METHOD';
            }
            var all = document.querySelectorAll('button, div, span');
            for (var i = 0; i < all.length; i++) {
                if (all[i].textContent.trim() === '发布') {
                    all[i].click(); return 'CLICKED_PUBLISH';
                }
            }
            return 'NO_BTN';
        })()
    """)
    random_delay_sync(5)
    return r


def verify_published(cdp):
    url = cdp.ev("document.location.href")
    if url and ("success" in url or "note-manager" in url):
        return True, url
    return False, url


def expand_photos(photo_args):
    photos = []
    for item in photo_args:
        matched = sorted(glob.glob(item))
        photos.extend(matched if matched else [item])
    return photos


def validate_inputs(photos, title, body):
    errors = []
    if not photos:
        errors.append("缺少图片: 通过 --photos 指定（逗号分隔路径或 glob，如 ~/image/*.jpg）")
    else:
        import os
        missing_files = [p for p in photos if not os.path.isfile(p)]
        if missing_files:
            errors.append("图片文件不存在: %s" % ", ".join(missing_files))
    if not title:
        errors.append("缺少标题: 通过 --title 指定")
    elif len(title) > TITLE_MAX_LEN:
        errors.append("标题超限: %d 字（含标点/emoji），最大 %d 字" % (len(title), TITLE_MAX_LEN))
    if not body:
        errors.append("缺少正文: 通过 --body 指定")
    return errors


def do_publish(args):
    photos = expand_photos(args.photos)
    errors = validate_inputs(photos, args.title, args.body)
    if errors:
        for e in errors:
            print("[X] " + e)
        return 2

    if not check_env(args.port):
        print("[X] 环境自检未通过，中止发布。可先运行: python run.py check 或 python3 run.py check")
        return 3

    print("[1/7] 连接 Chrome (CDP %d) ..." % args.port)
    cdp = CDP(args.port)
    guard = AntiRiskGuard(cdp)
    try:
        # 防风控初始化：连接即设指纹 + 会话上限校验
        guard.setup_fingerprint()
        print("      指纹伪装已设置（UA/navigator/viewport）")
        if not guard.check_publish_limit():
            return 0
        print("      本会话已发布 %d/%d 篇" % (guard.limiter.publish_count, guard.limiter.max_publish))

        print("[2/7] 导航到发布页 ...")
        navigate_to_publish(cdp)
        if guard.check_risk("进入发布页") == RISK_DETECTED:
            return 4
        print("[3/7] 切换「上传图文」模式 ... %s" % switch_to_photo_mode(cdp))
        print("[4/7] 上传 %d 张图片 ..." % len(photos))
        upload_photos(cdp, photos)
        print("[5/7] 填写标题/正文 ... %s / %s" % (fill_title(cdp, args.title), fill_body(cdp, args.body)))
        if args.topics:
            for topic in args.topics:
                print("      添加话题 #%s ... %s" % (topic, add_topic(cdp, topic)))
        if guard.check_risk("发布前") == RISK_DETECTED:
            return 4
        print("[6/7] 点击发布 ... %s" % click_publish(cdp))
        ok, url = verify_published(cdp)
        if ok:
            guard.limiter.increment("publish")
            print("[7/7] 🎉 笔记发布成功！（本会话发布计数: %d/%d）"
                  % (guard.limiter.publish_count, guard.limiter.max_publish))
            return 0
        print("[7/7] ⚠️ 未能确认发布成功，当前 URL: %s" % url)
        if guard.check_risk("发布后") == RISK_DETECTED:
            return 4
        return 1
    finally:
        cdp.close()


def build_parser():
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="小红书图文笔记发布统一入口（环境自检 + CDP 自动发布）")
    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="环境自检: 依赖 / Chrome 9222 / 登录态提示")
    p_check.add_argument("--port", type=int, default=CDP_PORT, help="Chrome 调试端口（默认 9222）")

    p_pub = sub.add_parser("publish", help="发布图文笔记")
    p_pub.add_argument("--photos", nargs="+", required=True,
                       metavar="PATH",
                       help="图片路径（多个空格分隔，支持 glob，如 ~/image/*.jpg）")
    p_pub.add_argument("--title", required=True, help="标题（含标点/emoji 不超过 20 字）")
    p_pub.add_argument("--body", required=True, help="正文（不含 # 话题标签）")
    p_pub.add_argument("--topics", default="",
                       help="话题标签，逗号分隔（2-4 个，通过 # 弹窗添加）")
    p_pub.add_argument("--port", type=int, default=CDP_PORT, help="Chrome 调试端口（默认 9222）")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        return 0 if check_env(args.port) else 1
    if args.command == "publish":
        if args.topics:
            args.topics = [t.strip() for t in args.topics.split(",") if t.strip()]
        return do_publish(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
