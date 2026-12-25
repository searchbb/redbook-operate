# Constraints

> Auto-generated from evolutions.json. Do not edit directly.

<a id="ev_7fa609ae"></a>
### [ev_7fa609ae] 生成小红书笔记标题时，标题字数（含标点和emoji）必须小于20个字，否则超过20字的标题会被截断或导致发布失败
生成小红书笔记标题时，务必确保标题总字数（含标点和emoji）不超过20个字。小红书发布页的标题输入框右侧有"x/20"字数计数器，超过20字的标题会显示为超限状态（如"30/20"），导致发布按钮无法正常提交，笔记发布失败。

在生成标题后，必须用代码统计字符数确保 ≤20。例如合规标题：
- 「梅西两助攻！阿根廷又绝杀挺进决赛🔥」（17字）
- 「阿根廷2-1淘汰英格兰！梅西两助攻封神✨」（18字）

超限标题示例（不可用）：
- 「梅西两助攻+劳塔罗绝杀！🇦🇷阿根廷又双叒绝杀挺进决赛🔥」（30字×）

注意：统计的是字符数（含中文、英文、标点、空格、emoji），不是字数。

*Source: user_intent | 2026-07-16T07:26:35.005513+00:00*

---

<a id="ev_anti_risk_24"></a>
### [ev_anti_risk_24] 所有 CDP 自动化操作必须启用防风控能力（随机延迟/会话上限/风控熔断/指纹伪装/原生点击）

小红书对自动化行为有严格风控（设备指纹、活动比率监控、时序模式分析）。所有发布/评论自动化操作必须使用 `scripts/anti_risk.py` 提供的五项能力（统一入口 `scripts/run.py` 已内置），否则易被风控拦截：

1. **操作间随机延迟**：每步 CDP 操作间使用 `random_delay` / `random_delay_sync`（默认 ±30% jitter），禁止使用固定 `sleep` 产生规律时序
2. **会话操作上限**：发布 ≤3 篇/会话、评论回复 ≤10 条/会话（`constraints.json` 可配置），达到上限必须停止，禁止绕过
3. **风控实时熔断**：进入发布页、发布前、发布后等关键节点必须用 `RiskDetector` 检测滑块验证码/风控提示；返回 `RISK_DETECTED` 时立即暂停并返回状态，**不得**自动破解滑块
4. **指纹伪装**：CDP 连接建立后必须先调用 `setup_fingerprint` / `setup_fingerprint_sync` 设置 UA / navigator / viewport
5. **原生输入事件**：点击操作优先使用 `native_click` / `native_click_sync`（`Input.dispatchMouseEvent`），JS `.click()` 仅作为取不到坐标时的 fallback

*Source: issue #24 | 2026-10-20*

---
