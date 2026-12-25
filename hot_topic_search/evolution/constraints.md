# Evolution: hot_topic_search 经验沉淀

> 演进协议：`evolution/*.md` 记录叙述式约束；每次新增经验同时追加 `evolutions.json` 条目。
> 记录格式：**日期 / 场景 / 约束**。

## 首次交付

**日期**：2026-07-16
**场景**：模板初始化

### 约束

- 暂无经验沉淀。每次新增一段 Markdown（>=3 行），同时向 `../evolutions.json` 的 `entries` 追加对应条目（`source` 取 `user_intent` / `runtime_failure` / `self_reflection`）。

## 已有演进经验

**日期**：2026-07-16
**场景**：运行时失败（Bing/百度图片结果不相关或受限）

### 约束

- 行业垂直新闻网站图片兜底流程（策略 C 详案）：当 Bing/百度图片搜索返回不相关结果或受限时，根据热点行业类别定位垂直新闻网站（体育/娱乐/科技/财经/社会），从目标网站获取相关文章并从正文提取配图。完整流程见 `instructions.md#ev_a67d2d93`。