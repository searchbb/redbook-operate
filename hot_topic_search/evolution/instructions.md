# Instructions

> Auto-generated from evolutions.json. Do not edit directly.

<a id="ev_a67d2d93"></a>
### [ev_a67d2d93] 当Bing/百度图片搜索返回不相关结果或受限时，根据热点所属行业类别确定目标垂直新闻网站，从该网站直接获取配图作为兜底补充方案
## 行业垂直新闻网站图片兜底流程

在搜索热点相关图片时，若 Bing 图片搜索返回结果不相关、百度图片搜索遭遇验证码限制，或搜索结果中缺乏高质量配图时，应执行以下兜底流程：

### 第一步：判断热点行业类别
根据热点话题内容确定所属行业领域：
- **体育赛事**（足球/篮球/世界杯等）→ 懂球帝(dongqiudi.com)、腾讯体育(sports.qq.com)
- **娱乐八卦**（明星/影视/综艺）→ 新浪娱乐(ent.sina.com.cn)、腾讯娱乐(ent.qq.com)
- **科技数码** → 36氪(36kr.com)、虎嗅(huxiu.com)
- **财经** → 东方财富(eastmoney.com)、华尔街见闻(wallstreetcn.com)
- **社会/综合** → 澎湃新闻(thepaper.cn)、新浪新闻(news.sina.com.cn)

### 第二步：搜索目标网站上的相关文章
使用 `fetch_webpage` 先访问目标垂直网站的首页或搜索入口，获取热点相关文章列表。例如：
- 体育类：访问 `https://www.dongqiudi.com/` 首页查找相关新闻标题和链接
- 根据首页展示的新闻标题，提取与热点主题匹配的文章 URL

### 第三步：提取文章配图
1. 用 `fetch_webpage` 获取文章详情页内容（设置 max_chars 为 30000 以获取足够内容）
2. 从 HTML 中提取图片 URL：查找 `<img>` 标签的 `src` 属性，优先选择尺寸较大、位于文章正文区域的图片
3. 用 `bash` 命令通过 `curl` 或 `wget` 下载图片到本地

### 第四步：验证图片质量
下载后检查图片文件大小，丢弃过小（<10KB）的图标/装饰图，保留真实新闻配图。

### 行业垂直网站速查表
| 行业 | 推荐网站 | 说明 |
|------|----------|------|
| 体育 | dongqiudi.com | 足球篮球新闻丰富，配有大量赛事图片 |
| 体育 | sports.qq.com | 综合体育新闻配图 |
| 娱乐 | ent.sina.com.cn | 新浪娱乐，明星资讯配图 |
| 科技 | 36kr.com | 科技资讯配图 |
| 财经 | wallstreetcn.com | 财经新闻配图 |
| 社会 | thepaper.cn | 社会热点新闻配图 |

*Source: user_intent | 2026-07-16T07:28:40.535800+00:00*

---
