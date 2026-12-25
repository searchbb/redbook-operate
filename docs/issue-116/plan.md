# Issue #116 方案设计：preflight_check.py

## 脚本位置与运行方式

- 路径：`xiaohongshu_workflow/scripts/preflight_check.py`（与现有脚本同目录）；
- 运行：`python3 xiaohongshu_workflow/scripts/preflight_check.py [--port 9222] [--json] [--cookie-file PATH]`。

## 模块结构（全部纯函数，便于测试）

```
CheckResult      dataclass: name / level("fatal"|"warn"|"ok") / message / hint
check_python()        → Python 版本 >= 3.8
check_packages()      → websocket-client / websockets / Pillow 导入
check_chrome()        → PATH 中查找 chrome 可执行文件
check_port(port)      → socket 连接 127.0.0.1:port 判占用
check_cookie_config(cookie_file) → 存在性 + 必填字段 + 占位值检测
check_constraints(path) → 存在 + 基础字段 max_publish_per_session 等
check_env_credentials()  → XHS_PHONE 等 env 缺失提示
check_dir_permissions()  → 根/scripts/tests 读写探测（os.access + 实写探针文件）
run_all_checks(port, cookie_file) → 汇总 [CheckResult]
render_report(results) → 文本报告（分节 + 汇总）
render_json(results)   → JSON 报告
main()                 → argparse 入口，sys.exit(1 if any fatal)
```

## 关键决策

1. **仅标准库**：`socket`/`shutil`/`json`/`tempfile`/`importlib` 实现全部检查，被检第三方包用 `importlib.util.find_spec` 探测（不触发导入副作用）；
2. **占位值检测**：value 以 `YOUR_` 开头视为未填写（与 `cookies.example.json` 模板一致）；
3. **端口占用语义**：9222 被占用可能是已启动的调试 Chrome（正常）也可能是冲突，统一输出 WARN 并给出确认命令；
4. **权限探针**：目录内尝试创建再删除 `.preflight_probe_<pid>` 临时文件，比 `os.access` 更可靠（处理 root 场景）；
5. **测试用 importlib 加载脚本**（仿照 `tests/test_paths.py` 的 `load_script` 模式），所有检查函数接受路径/参数注入，不依赖真实环境。

## 风险

- 脚本运行环境可能本身就是 root（CI 容器），权限检查恒通过——属预期，报告仍如实输出 OK。
