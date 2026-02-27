# SearchAgent

论文统计与对比看板：ICLR 投稿/接收对比、基于 Google Scholar 的**单作者分析**看板。

## 依赖

```bash
pip install -r requirements.txt
```

- **ICLR 看板**：仅需 Python 3 标准库（无需额外依赖）。
- **作者看板**：需要 `requests`、`beautifulsoup4`、`google-genai`（Gemini，用于无监督聚类）；仅当使用配置文件覆盖模式时才需要 `pyyaml`。

## 1. ICLR 投稿 vs 接收 对比

从 OpenReview 拉取 ICLR 投稿数据，按「全部投稿 vs 已接收」做关键词/任务/技术对比，并生成 HTML 看板。

```bash
python code/iclr_paper_stats.py --year 2026 --outdir output/iclr2026_dashboard
```

然后打开 `output/iclr2026_dashboard/index.html`。

可选参数：`--top-k`、`--limit`（调试）、`--invitation`。

## 2. Scholar 单作者分析看板

根据 **Google Scholar 个人主页 URL** 抓取该作者的论文列表，做单作者维度分析，**无需**特定期刊配置。

### 功能

- **作者位次统计**：一作 / 二作 / 尾作 / 普通作者 的论文数量（通过页面作者名与每篇作者列表匹配）
- **发文趋势**：按年的论文数量
- **引用量分析**：总引用、篇均引用、各年引用、高引论文 Top 20
- **发表期刊/会议统计**：按 venue 汇总篇数与总引用；可在配置中维护 **venue_meta**，为期刊/会议标注 CCF 级别、分区（一区/二区/Q1/Q2）、影响因子、是否 SCI 等，看板表格中会展示
- **方向/专题统计**：对所有论文的 title+abstract 统一发送给 Gemini，由 Gemini 直接给出聚类结果（方向名称 + 每篇论文所属簇），完全不依赖本地 KMeans/TF‑IDF。参数在 `scholar_clusters.md` 中配置。未配置或未安装依赖时使用内置任务/技术/专题模式
- **关键词统计**：Top K 关键词
- **论文列表**：支持搜索，展示标题、年份、期刊、位次、引用数、链接

### 运行

**仅需提供 Scholar URL（无需配置文件）：**

```bash
python code/author_paper_stats.py --url "https://scholar.google.com/citations?user=USER_ID&hl=en" --outdir output/author_dashboard
```

然后打开 `output/author_dashboard/index.html`。

可选参数：`--config`、`--clusters`（聚类参数 MD，默认 `code/scholar_clusters.md`）、`--top-k`、`--limit`（调试）。

### 可选配置

若需自定义方向匹配规则，可复制示例配置并填写 `scholar_url` 或覆盖 `task_patterns` / `technique_patterns` / `special_topic_patterns`：

```bash
cp code/author_dashboard_config.example.yaml code/author_dashboard_config.yaml
```

配置文件中的 `scholar_url` 可作为默认 URL（命令行 `--url` 优先）。**期刊/会议级别**：在配置中增加 `venue_meta` 列表，每项包含 `name`、`patterns`（用于匹配论文 venue 的子串）、`ccf`、`region`、`impact_factor`、`sci`、`type`（conference/journal），详见 `author_dashboard_config.example.yaml`。**方向/专题（无监督聚类）**：复制 `code/scholar_clusters.example.md` 为 `code/scholar_clusters.md` 后可在 YAML 中调整聚类参数（如 `max_clusters`、`llm_model` 等）；不预设学科类别，方向由数据自动形成。需要提前配置好 `GOOGLE_API_KEY`（Gemini API Key）。

### 说明与限制

- **抓取**：Google Scholar 无官方 API，脚本解析 HTML。仅供个人、低频使用；若遇 404 或限流，会得到 0 条并仍生成看板。
- **作者位次**：从个人主页顶部抓取作者姓名，与每篇论文的作者列表字符串匹配得到一作/二作/尾作/普通作者；姓名格式差异可能导致部分标为「普通作者」。
- **引用数**：来自列表页 "Cited by"；若页面无该元素则为 0。
- **方向/关键词**：方向由无监督聚类（Gemini 直接聚类）自动得到；关键词仍基于标题与摘要的统计。

## 输出文件

- **ICLR**：`papers_all.csv`、`papers_accepted.csv`、`compare_keywords.csv`、`compare_tasks.csv`、`compare_techniques.csv`、`dashboard_data.json`、`meta.json`、`index.html`。
- **单作者看板**：`papers.csv`、`position_stats.csv`、`trend_by_year.csv`、`citation_top.csv`、`venue_stats.csv`、`meta.json`、`dashboard_data.json`、`index.html`。

## 代码结构

- `code/iclr_paper_stats.py`：ICLR 看板入口。
- `code/author_paper_stats.py`：单作者分析入口（抓取、位次/趋势/引用/方向/关键词、HTML）。
- `code/scholar_fetch.py`：Google Scholar 页面抓取与解析（作者名、论文列表、作者位次、引用数）；返回 `(profile_name, List[ScholarPaper])`。
- `code/stats_common.py`：共用统计逻辑（Paper、停用词、任务/技术/专题模式、关键词与对比统计、写 CSV、时间格式化等）。
- `code/text_clustering.py`：无监督聚类（所有 title+abstract 发送给 Gemini，由 Gemini 直接给出聚类结果），从 `scholar_clusters.md` 读取聚类参数。
- `code/scholar_clusters.example.md`：聚类参数模板（`max_clusters`、`llm_model` 等）；复制为 `scholar_clusters.md` 即可使用或自定义。
