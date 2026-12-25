# scripts/archive/ — 历史迭代脚本归档

本目录存放小红书发布流程开发过程中的**历史迭代版本**（Issue #54 收敛归档）。
这些脚本内容与流程高度重叠，且配图/标题/正文为硬编码，仅作历史参考，**不建议直接使用**。

当前发布入口请使用：`../run.py`（参数化统一入口），见仓库根 `README.md` 的「快速开始」。

| 归档脚本 | 历史用途 |
|---------|---------|
| `publish_note.py` | 完整发布流程初版（猫咪笔记实践） |
| `final_publish.py` | 优化版：修复标题输入与正文填写 |
| `deep_publish.py` | 深度调试版 |
| `publish_with_login.py` | 含手机号 + 验证码登录的发布版本 |
| `retry_publish.py` | 发布失败重试版本 |
| `click_publish.py` | 发布按钮点击专项调试 |
| `set_cookies_and_publish.py` | Cookie 设置 + 发布版本 |
| `publish_argentina.py` | 阿根廷世界杯专题发布实践 |
| `publish_worldcup.py` | 世界杯专题发布实践 |
| `try_login.py` | 登录流程调试 |
| `publish_note.ps1` | PowerShell 版发布脚本 v1（仅 Windows） |
| `publish_note_v2.ps1` | PowerShell 版发布脚本 v2（仅 Windows） |
| `publish_note_v3.ps1` | PowerShell 版发布脚本 v3（仅 Windows） |

> ⚠️ 注意：归档脚本中的历史测试账号、密码与 Cookie 值已统一脱敏为 `<REDACTED_PASSWORD>`（原值已失效，请勿尝试还原）；脚本仅为历史留存，请勿在生产环境复用。
