#!/usr/bin/env python3
"""
Author research dashboard: fetch papers from a Google Scholar profile URL,
compute single-author stats (position, trend, citations, keywords, directions).
No target-journals comparison; config is optional for pattern overrides.
"""

from __future__ import annotations

import argparse
import re
import json
import os
import sys
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, List

# Ensure code directory is on path when run from repo root
_code_dir = os.path.dirname(os.path.abspath(__file__))
if _code_dir not in sys.path:
    sys.path.insert(0, _code_dir)

from scholar_fetch import (
    ScholarPaper,
    fetch_papers_from_scholar_url,
    POSITION_FIRST,
    POSITION_SECOND,
    POSITION_LAST,
    POSITION_OTHER,
)
from stats_common import (
    TASK_PATTERNS,
    TECHNIQUE_PATTERNS,
    SPECIAL_TOPIC_PATTERNS,
    keyword_stats,
    count_by_patterns,
    topic_stats,
    write_csv,
    dt_str,
    ensure_dir,
)
from text_clustering import load_clustering_config, cluster_papers_unsupervised

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "author_dashboard_config.yaml")
DEFAULT_CLUSTERS_PATH = os.path.join(os.path.dirname(__file__), "scholar_clusters.md")
CITATION_TOP_N = 20


def load_config(path: str) -> dict:
    try:
        import yaml
    except ImportError:
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def get_patterns(config: dict, key: str, default: Dict[str, Any]) -> Dict[str, Any]:
    val = config.get(key)
    if val is None or not isinstance(val, dict):
        return default
    out = {}
    for k, v in val.items():
        if isinstance(v, list):
            out[str(k)] = [str(p) for p in v]
        else:
            out[str(k)] = [str(v)]
    return out if out else default


def _normalize_venue_for_grouping(raw: str) -> str:
    """
    Normalize venue string for grouping: strip volume/page/year suffixes so that
    e.g. "Journal of Hazardous Materials 492, 138180, 2025" and
    "Journal of Hazardous Materials 491, 137904, 2025" merge into one.
    """
    s = (raw or "").strip()
    if not s:
        return s
    # Remove trailing " volume, page, year" (e.g. " 492, 138180, 2025")
    s = re.sub(r"\s+\d{1,6}\s*,\s*\d{1,6}\s*,\s*\d{4}\s*$", "", s)
    # Remove trailing ", volume, page, year"
    s = re.sub(r",\s*\d{1,6}\s*,\s*\d{1,6}\s*,\s*\d{4}\s*$", "", s)
    # Remove trailing " (year)" or " year"
    s = re.sub(r"\s*\(\d{4}\)\s*$", "", s)
    s = re.sub(r"\s+\d{4}\s*$", "", s)
    s = re.sub(r",\s*\d{4}\s*$", "", s)
    return s.strip() or raw.strip()


def get_venue_meta(config: dict) -> List[Dict[str, Any]]:
    """
    Load optional venue metadata from config under 'venue_meta'.
    Each item may contain:
      - name: display name
      - patterns: list of substrings (case-insensitive) to match in venue string
      - ccf: CCF 级别
      - region: 分区（一区/二区/Q1/Q2 等）
      - impact_factor: 影响因子
      - sci: bool, 是否 SCI
    """
    raw = config.get("venue_meta")
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        pats = item.get("patterns") or []
        if isinstance(pats, str):
            pats = [pats]
        if not isinstance(pats, list) or not pats:
            continue
        patterns = [str(p).strip().lower() for p in pats if str(p).strip()]
        if not patterns:
            continue
        meta = {
            "name": name or None,
            "patterns": patterns,
            "type": item.get("type") or None,
            "ccf": item.get("ccf") or None,
            "region": item.get("region") or None,
            "impact_factor": item.get("impact_factor") or None,
            "sci": item.get("sci") if isinstance(item.get("sci"), bool) else None,
        }
        out.append(meta)
    return out


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Single-author Scholar analysis dashboard")
    p.add_argument("--url", type=str, default=None, help="Google Scholar profile URL (required if not in config)")
    p.add_argument("--config", type=str, default=DEFAULT_CONFIG_PATH, help="Optional config YAML for pattern overrides")
    p.add_argument("--clusters", type=str, default=DEFAULT_CLUSTERS_PATH, help="Optional MD file with YAML clusters for direction/topic stats")
    p.add_argument("--outdir", type=str, default="output/author_dashboard")
    p.add_argument("--top-k", type=int, default=20)
    p.add_argument("--limit", type=int, default=None, help="Max papers to fetch (debug)")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    config: dict = {}
    if os.path.isfile(args.config):
        try:
            config = load_config(args.config)
        except Exception as e:
            print(f"[Config] Skip: {e}", flush=True)

    url = (args.url or config.get("scholar_url") or "").strip()
    if not url:
        print("Provide --url or set scholar_url in config.")
        return 1

    print(f"[Fetch] {url}", flush=True)
    profile_name, papers = fetch_papers_from_scholar_url(url, limit=args.limit)
    print(f"[Fetch] got {len(papers)} papers, profile_name={profile_name!r}", flush=True)

    task_pat = get_patterns(config, "task_patterns", TASK_PATTERNS)
    tech_pat = get_patterns(config, "technique_patterns", TECHNIQUE_PATTERNS)
    topic_pat = get_patterns(config, "special_topic_patterns", SPECIAL_TOPIC_PATTERNS)
    venue_meta = get_venue_meta(config)

    # Position stats
    pos_counter: Counter = Counter()
    for p in papers:
        pos_counter[p.author_position] += 1
    position_stats = [
        {"position": POSITION_FIRST, "label": "一作", "count": pos_counter.get(POSITION_FIRST, 0)},
        {"position": POSITION_SECOND, "label": "二作", "count": pos_counter.get(POSITION_SECOND, 0)},
        {"position": POSITION_LAST, "label": "尾作", "count": pos_counter.get(POSITION_LAST, 0)},
        {"position": POSITION_OTHER, "label": "普通作者", "count": pos_counter.get(POSITION_OTHER, 0)},
    ]

    # Trend by year: paper count and citations per year
    year_to_count: Counter = Counter()
    year_to_citations: Counter = Counter()
    for p in papers:
        if p.year:
            year_to_count[p.year] += 1
            year_to_citations[p.year] += p.citations
    years_sorted = sorted(year_to_count.keys(), reverse=True)
    trend_by_year = [
        {"year": y, "paper_count": year_to_count[y], "total_citations": year_to_citations[y]}
        for y in years_sorted
    ]

    # Citation summary
    total_citations = sum(p.citations for p in papers)
    avg_citations = (total_citations / len(papers)) if papers else 0
    citations_by_year = [{"year": y, "citations": year_to_citations[y]} for y in years_sorted]
    top_cited = sorted(papers, key=lambda x: x.citations, reverse=True)[:CITATION_TOP_N]

    # Venue stats (journal / conference) with optional level info from config
    # Normalize venue for grouping so "Journal X 492, 138180, 2025" and "Journal X 491, 137904, 2025" merge
    venue_stats_map: Dict[str, Dict[str, Any]] = {}
    for p in papers:
        v_raw = (p.venue or "").strip()
        if not v_raw:
            continue
        vkey = _normalize_venue_for_grouping(v_raw)
        vnorm = vkey.lower()
        meta_match: Dict[str, Any] | None = None
        for m in venue_meta:
            for pat in m.get("patterns") or []:
                if pat and pat in vnorm:
                    meta_match = m
                    break
            if meta_match:
                break
        rec = venue_stats_map.get(vkey)
        if not rec:
            rec = {
                "venue": vkey,
                "count": 0,
                "total_citations": 0,
                "ccf": meta_match.get("ccf") if meta_match else None,
                "region": meta_match.get("region") if meta_match else None,
                "impact_factor": meta_match.get("impact_factor") if meta_match else None,
                "sci": meta_match.get("sci") if meta_match else None,
                "type": meta_match.get("type") if meta_match else None,
            }
            venue_stats_map[vkey] = rec
        rec["count"] += 1
        rec["total_citations"] += p.citations
    venue_stats = sorted(venue_stats_map.values(), key=lambda x: -x["count"])

    # Keywords
    all_corpus = [f"{p.title} {p.abstract}" for p in papers]
    keywords = keyword_stats(all_corpus, args.top_k)

    # Direction/topic: unsupervised clustering from config MD if present, else built-in patterns
    cluster_stats: List[dict] = []
    task_stats: List[dict] = []
    technique_stats: List[dict] = []
    special_topics: List[dict] = []
    if os.path.isfile(args.clusters):
        clustering_config = load_clustering_config(args.clusters)
        if clustering_config:
            cluster_stats = cluster_papers_unsupervised(papers, clustering_config)
            if cluster_stats:
                print(f"[Clusters] unsupervised: {len(cluster_stats)} clusters from {args.clusters}", flush=True)
            elif len(papers) >= 2:
                print("[Clusters] 未从 Gemini 得到聚类结果（请检查 GOOGLE_API_KEY / 配额 / scholar_clusters 配置）", flush=True)
    if not cluster_stats:
        task_counts = count_by_patterns(all_corpus, task_pat)
        technique_counts = count_by_patterns(all_corpus, tech_pat)
        task_stats = [{"name": k, "count": v} for k, v in task_counts]
        technique_stats = [{"name": k, "count": v} for k, v in technique_counts]
        for p in papers:
            p.accepted = True
        special_topics = topic_stats(papers, topic_pat)

    ensure_dir(args.outdir)

    papers_csv = os.path.join(args.outdir, "papers.csv")
    write_csv(
        papers_csv,
        ["id", "title", "authors", "venue", "year", "author_position", "citations", "openreview_url", "cdate"],
        [
            [p.paper_id, p.title, p.authors, p.venue, p.year, p.author_position, p.citations, p.openreview_url, p.cdate]
            for p in papers
        ],
    )

    position_csv = os.path.join(args.outdir, "position_stats.csv")
    write_csv(position_csv, ["author_position", "label", "count"], ([x["position"], x["label"], x["count"]] for x in position_stats))

    trend_csv = os.path.join(args.outdir, "trend_by_year.csv")
    write_csv(trend_csv, ["year", "paper_count", "total_citations"], ([t["year"], t["paper_count"], t["total_citations"]] for t in trend_by_year))

    citation_top_csv = os.path.join(args.outdir, "citation_top.csv")
    write_csv(
        citation_top_csv,
        ["title", "year", "citations", "author_position", "openreview_url"],
        [[p.title, p.year, p.citations, p.author_position, p.openreview_url] for p in top_cited],
    )

    venue_csv = os.path.join(args.outdir, "venue_stats.csv")
    write_csv(
        venue_csv,
        ["venue", "count", "total_citations", "ccf", "region", "impact_factor", "sci", "type"],
        (
            [
                v["venue"],
                v["count"],
                v["total_citations"],
                v.get("ccf") or "",
                v.get("region") or "",
                v.get("impact_factor") if v.get("impact_factor") is not None else "",
                "Y" if v.get("sci") else "",
                v.get("type") or "",
            ]
            for v in venue_stats
        ),
    )

    meta = {
        "profile_name": profile_name,
        "author_source_url": url,
        "total_papers": len(papers),
        "total_citations": total_citations,
        "avg_citations": round(avg_citations, 2),
        "generated_at_unix": int(time.time()),
        "generated_at_iso": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    meta_json = os.path.join(args.outdir, "meta.json")
    with open(meta_json, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    all_papers_serial = [
        {
            "id": p.paper_id,
            "title": p.title,
            "abstract": p.abstract,
            "venue": p.venue,
            "year": p.year,
            "authors": p.authors,
            "citations": p.citations,
            "author_position": p.author_position,
            "openreview_url": p.openreview_url,
            "cdate": p.cdate,
            "cdate_str": dt_str(p.cdate),
        }
        for p in papers
    ]

    dashboard = {
        "meta": meta,
        "position_stats": position_stats,
        "trend_by_year": trend_by_year,
        "citation_summary": {
            "total_citations": total_citations,
            "avg_citations": round(avg_citations, 2),
            "citations_by_year": citations_by_year,
        },
        "top_cited": [
            {"title": p.title, "year": p.year, "citations": p.citations, "author_position": p.author_position, "openreview_url": p.openreview_url}
            for p in top_cited
        ],
        "keywords": [{"name": k, "count": v} for k, v in keywords],
        "cluster_stats": cluster_stats,
        "task_stats": task_stats,
        "technique_stats": technique_stats,
        "topic_stats": special_topics,
        "venue_stats": venue_stats,
        "all_papers": all_papers_serial,
    }
    dashboard_json = os.path.join(args.outdir, "dashboard_data.json")
    with open(dashboard_json, "w", encoding="utf-8") as f:
        json.dump(dashboard, f, ensure_ascii=False)

    index_html = os.path.join(args.outdir, "index.html")
    build_html_author(index_html, dashboard)

    print(f"Saved: {papers_csv}")
    print(f"Saved: {position_csv}")
    print(f"Saved: {trend_csv}")
    print(f"Saved: {citation_top_csv}")
    print(f"Saved: {venue_csv}")
    print(f"Saved: {index_html}")
    print(f"Papers: {len(papers)}, Total citations: {total_citations}")
    return 0


def build_html_author(path: str, dashboard: dict) -> None:
    """Single-author analysis dashboard: name, position, trend, citations, directions, keywords, paper list."""
    payload = json.dumps(dashboard, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Scholar 单作者分析</title>
  <style>
    :root {{ --bg: #f6fafc; --card: #fff; --ink: #0f172a; --muted: #64748b; --line: #d8e3ef; --bar: #0ea5e9; --hl: #f0f9ff; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; color: var(--ink); background: var(--bg); font-family: "PingFang SC", "Noto Sans SC", "Segoe UI", sans-serif; }}
    .wrap {{ max-width: 1280px; margin: 0 auto; padding: 20px; }}
    h1 {{ margin: 0 0 4px; font-size: 28px; }}
    .sub {{ color: var(--muted); margin-bottom: 16px; font-size: 14px; }}
    .stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }}
    .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px; }}
    .card .k {{ color: var(--muted); font-size: 12px; }}
    .card .v {{ font-size: 24px; font-weight: 700; margin-top: 4px; }}
    .panel {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px; margin-bottom: 16px; }}
    .panel h3 {{ margin: 0 0 10px; font-size: 16px; }}
    .bar-row {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; cursor: default; }}
    .bar-label {{ width: 80px; font-size: 13px; }}
    .bar-bg {{ flex: 1; height: 22px; background: #edf4fb; border-radius: 6px; overflow: hidden; }}
    .bar-fill {{ height: 100%; background: var(--bar); border-radius: 6px; }}
    .bar-num {{ font-size: 13px; font-weight: 700; min-width: 36px; text-align: right; }}
    .trend-chart {{ display: flex; align-items: flex-end; gap: 6px; height: 120px; margin-top: 10px; }}
    .trend-item {{ flex: 1; min-width: 10px; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 2px; }}
    .trend-count {{ font-size: 11px; color: var(--muted); }}
    .trend-bar {{ width: 100%; background: var(--bar); border-radius: 4px 4px 0 0; }}
    .trend-year {{ font-size: 11px; color: var(--muted); }}
    .trend-labels {{ display: flex; justify-content: space-between; margin-top: 6px; font-size: 11px; color: var(--muted); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 8px 10px; text-align: left; border-bottom: 1px solid var(--line); }}
    th {{ color: var(--muted); font-weight: 600; }}
    a {{ color: #0b63b6; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    input[type=search] {{ width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; margin-bottom: 10px; font-size: 14px; }}
    .list {{ max-height: 500px; overflow: auto; }}
    .paper-item {{ border: 1px solid var(--line); border-radius: 8px; padding: 10px; margin-bottom: 8px; background: #fcfdff; }}
    .paper-item a {{ font-weight: 600; }}
    .paper-meta {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
    .cluster-block {{ margin-bottom: 6px; }}
    .cluster-header {{ cursor: pointer; }}
    .cluster-header:hover .bar-label {{ text-decoration: underline; }}
    .cluster-trend {{ margin-left: 90px; margin-top: 4px; display: none; }}
    .cluster-block.open .cluster-trend {{ display: block; }}
    .cluster-trend .bar-row {{ margin-bottom: 4px; }}
    .empty {{ color: var(--muted); padding: 16px; text-align: center; }}
    .pos {{ display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 11px; background: #e0f2fe; }}
    @media (max-width: 768px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1 id="mainTitle">Scholar 单作者分析</h1>
    <div class="sub" id="sub"></div>
    <div class="stats">
      <div class="card"><div class="k">作者</div><div class="v" id="profileName">-</div></div>
      <div class="card"><div class="k">论文数</div><div class="v" id="totalPapers">-</div></div>
      <div class="card"><div class="k">总引用</div><div class="v" id="totalCitations">-</div></div>
      <div class="card"><div class="k">篇均引用</div><div class="v" id="avgCitations">-</div></div>
    </div>
    <div class="panel">
      <h3>作者位次分布</h3>
      <div id="positionBars"></div>
    </div>
    <div class="panel">
      <h3>发文趋势（按年）</h3>
      <div class="trend-chart" id="trendChart"></div>
      <div class="trend-labels" id="trendLabels"></div>
    </div>
    <div class="panel">
      <h3>引用量 · 高引论文 Top 20</h3>
      <div id="citationSummary"></div>
      <table id="topCitedTable"><thead><tr><th>标题</th><th>年份</th><th>引用</th><th>位次</th></tr></thead><tbody></tbody></table>
    </div>
    <div class="panel">
      <h3>发表期刊/会议统计</h3>
      <p class="sub" style="margin-top:0">按 venue 汇总；CCF/分区/影响因子/SCI 需在配置 <code>venue_meta</code> 中维护。</p>
      <table id="venueStatsTable"><thead><tr><th>期刊/会议</th><th>篇数</th><th>总引用</th><th>CCF</th><th>分区</th><th>影响因子</th><th>SCI</th></tr></thead><tbody></tbody></table>
    </div>
    <div class="panel" id="clusterPanel" style="display:none">
      <h3>方向/专题统计（无监督聚类）</h3>
      <p class="sub" style="margin-top:0">对所有论文 title+abstract 一次性交给 Gemini 进行聚类，得到每个方向及其包含的论文；点击每个方向可展开按年份的发文趋势。</p>
      <div id="clusterStats"></div>
    </div>
    <div class="panel" id="legacyPanels">
      <h3>方向统计（任务）</h3>
      <div id="taskStats"></div>
    </div>
    <div class="panel" id="techPanel">
      <h3>方向统计（技术）</h3>
      <div id="techStats"></div>
    </div>
    <div class="panel" id="topicPanel">
      <h3>专题统计</h3>
      <div id="topicStats"></div>
    </div>
    <div class="panel">
      <h3>关键词 Top 20</h3>
      <div id="keywordStats"></div>
    </div>
    <div class="panel">
      <h3>论文列表</h3>
      <input id="searchInput" type="search" placeholder="搜索标题/摘要/期刊..." />
      <div class="list" id="paperList"></div>
    </div>
    <div class="panel">
      <h3>说明</h3>
      <p>数据来自 Google Scholar 个人主页抓取。作者位次由页面作者名与每篇作者列表匹配得到（一作/二作/尾作/普通作者）。引用数来自页面 "Cited by"。</p>
    </div>
  </div>
  <script>
    const DATA = {payload};
    const posLabel = {{ "first": "一作", "second": "二作", "last": "尾作", "other": "普通作者" }};
    function esc(s) {{
      return String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
    }}
    document.getElementById('profileName').textContent = DATA.meta.profile_name || '（未识别）';
    document.getElementById('totalPapers').textContent = DATA.meta.total_papers;
    document.getElementById('totalCitations').textContent = DATA.meta.total_citations;
    document.getElementById('avgCitations').textContent = DATA.meta.avg_citations ?? (DATA.meta.total_papers ? (DATA.meta.total_citations / DATA.meta.total_papers).toFixed(1) : '-');
    document.getElementById('mainTitle').textContent = (DATA.meta.profile_name || '作者') + ' · Scholar 单作者分析';
    document.getElementById('sub').textContent = '来源: Google Scholar · 生成: ' + (DATA.meta.generated_at_iso || '');

    const posStats = DATA.position_stats || [];
    const posMax = Math.max(...posStats.map(x => x.count), 1);
    document.getElementById('positionBars').innerHTML = posStats.map(p => {{
      const w = Math.max(2, (p.count / posMax) * 100);
      return '<div class="bar-row"><span class="bar-label">' + esc(p.label) + '</span><div class="bar-bg"><div class="bar-fill" style="width:' + w + '%"></div></div><span class="bar-num">' + p.count + '</span></div>';
    }}).join('') || '<div class="empty">无数据</div>';

    const trend = DATA.trend_by_year || [];
    const tMax = Math.max(...trend.map(t => t.paper_count), 1);
    document.getElementById('trendChart').innerHTML = trend.slice().reverse().map(t => {{
      const h = Math.max(4, (t.paper_count / tMax) * 100);
      const year = esc(t.year ?? '');
      const count = t.paper_count ?? 0;
      return '<div class="trend-item">' +
               '<div class="trend-count">' + count + '</div>' +
               '<div class="trend-bar" style="height:' + h + '%"></div>' +
               '<div class="trend-year">' + year + '</div>' +
             '</div>';
    }}).join('');
    document.getElementById('trendLabels').innerHTML = '';

    const cite = DATA.citation_summary || {{}};
    document.getElementById('citationSummary').innerHTML = '总引用 <strong>' + (cite.total_citations ?? 0) + '</strong>，篇均 <strong>' + (cite.avg_citations ?? '-') + '</strong>';

    const topCited = DATA.top_cited || [];
    document.querySelector('#topCitedTable tbody').innerHTML = topCited.map(p => '<tr><td><a href="' + esc(p.openreview_url) + '" target="_blank" rel="noopener">' + esc(p.title) + '</a></td><td>' + (p.year || '') + '</td><td>' + p.citations + '</td><td><span class="pos">' + esc(posLabel[p.author_position] || p.author_position) + '</span></td></tr>').join('') || '<tr><td colspan="4" class="empty">无</td></tr>';

    const venueStats = DATA.venue_stats || [];
    document.querySelector('#venueStatsTable tbody').innerHTML = venueStats.length ? venueStats.map(v => '<tr><td>' + esc(v.venue) + '</td><td>' + v.count + '</td><td>' + (v.total_citations ?? 0) + '</td><td>' + esc(v.ccf ?? '') + '</td><td>' + esc(v.region ?? '') + '</td><td>' + (v.impact_factor != null ? v.impact_factor : '') + '</td><td>' + (v.sci ? '是' : '') + '</td></tr>').join('') : '<tr><td colspan="7" class="empty">无</td></tr>';

    const clusterStats = DATA.cluster_stats || [];
    if (clusterStats.length > 0) {{
      document.getElementById('clusterPanel').style.display = 'block';
      document.getElementById('legacyPanels').style.display = 'none';
      document.getElementById('techPanel').style.display = 'none';
      document.getElementById('topicPanel').style.display = 'none';
      const cMax = Math.max(...clusterStats.map(x => x.count), 1);
      document.getElementById('clusterStats').innerHTML = clusterStats.map((c, idx) => {{
        const w = Math.max(2, (c.count / cMax) * 100);
        // 年度趋势：按 cluster 内的论文 year 聚合
        const yc = {{}};
        (c.papers || []).forEach(p => {{
          const y = p.year;
          if (!y) return;
          yc[y] = (yc[y] || 0) + 1;
        }});
        const years = Object.keys(yc).sort((a, b) => Number(b) - Number(a));
        let trendHtml = '';
        if (years.length) {{
          const yMax = Math.max(...years.map(y => yc[y]), 1);
          trendHtml = '<div class="cluster-trend">' +
            years.map(y => {{
              const ww = Math.max(2, (yc[y] / yMax) * 100);
              return '<div class="bar-row"><span class="bar-label">' + esc(y) + '</span><div class="bar-bg"><div class="bar-fill" style="width:' + ww + '%"></div></div><span class="bar-num">' + yc[y] + '</span></div>';
            }}).join('') +
            '</div>';
        }} else {{
          trendHtml = '<div class="cluster-trend"><div class="empty" style="padding-left:0">无按年数据</div></div>';
        }}
        return '<div class="cluster-block" data-idx=\"' + idx + '\">' +
          '<div class="bar-row cluster-header"><span class="bar-label" title=\"' + esc(c.name) + '\">' + esc(c.name) + '</span><div class="bar-bg"><div class="bar-fill" style=\"width:' + w + '%\"></div></div><span class="bar-num">' + c.count + '</span></div>' +
          trendHtml +
          '</div>';
      }}).join('');
      // 点击每个方向，展开/收起年度趋势
      document.querySelectorAll('#clusterStats .cluster-header').forEach(header => {{
        header.addEventListener('click', () => {{
          const block = header.parentElement;
          if (!block) return;
          block.classList.toggle('open');
        }});
      }});
    }} else {{
      document.getElementById('clusterPanel').style.display = 'none';
    }}

    const taskStats = DATA.task_stats || [];
    const taskMax = Math.max(...taskStats.map(x => x.count), 1);
    document.getElementById('taskStats').innerHTML = taskStats.map(t => {{
      const w = Math.max(2, (t.count / taskMax) * 100);
      return '<div class="bar-row"><span class="bar-label" title="' + esc(t.name) + '">' + esc(t.name) + '</span><div class="bar-bg"><div class="bar-fill" style="width:' + w + '%"></div></div><span class="bar-num">' + t.count + '</span></div>';
    }}).join('') || '<div class="empty">无</div>';

    const techStats = DATA.technique_stats || [];
    const techMax = Math.max(...techStats.map(x => x.count), 1);
    document.getElementById('techStats').innerHTML = techStats.map(t => {{
      const w = Math.max(2, (t.count / techMax) * 100);
      return '<div class="bar-row"><span class="bar-label" title="' + esc(t.name) + '">' + esc(t.name) + '</span><div class="bar-bg"><div class="bar-fill" style="width:' + w + '%"></div></div><span class="bar-num">' + t.count + '</span></div>';
    }}).join('') || '<div class="empty">无</div>';

    const topicStats = DATA.topic_stats || [];
    const topicMax = Math.max(...topicStats.map(t => t.all || 0), 1);
    document.getElementById('topicStats').innerHTML = topicStats.map(t => {{
      const w = Math.max(2, ((t.all || 0) / topicMax) * 100);
      return '<div class="bar-row"><span class="bar-label" title="' + esc(t.keywords || '') + '">' + esc(t.name) + '</span><div class="bar-bg"><div class="bar-fill" style="width:' + w + '%"></div></div><span class="bar-num">' + (t.all || 0) + '</span></div>';
    }}).join('') || '<div class="empty">无</div>';

    const kw = DATA.keywords || [];
    document.getElementById('keywordStats').innerHTML = kw.map(k => '<span style="margin-right:10px;font-size:13px">' + esc(k.name) + ' <em>(' + k.count + ')</em></span>').join('') || '<div class="empty">无</div>';

    function renderList(q) {{
      const list = document.getElementById('paperList');
      const qq = (q || '').trim().toLowerCase();
      const rows = (DATA.all_papers || []).filter(p => !qq || (p.title + ' ' + (p.abstract||'') + ' ' + (p.venue||'')).toLowerCase().includes(qq));
      if (!rows.length) {{ list.innerHTML = '<div class="empty">没有匹配结果</div>'; return; }}
      list.innerHTML = rows.map(p => '<div class="paper-item"><a href="' + esc(p.openreview_url) + '" target="_blank" rel="noopener">' + esc(p.title) + '</a><div class="paper-meta">' + esc(p.venue || '') + (p.year ? ' · ' + p.year : '') + ' · <span class="pos">' + esc(posLabel[p.author_position] || p.author_position) + '</span> · 引用 ' + p.citations + '</div>' + (p.abstract ? '<div style="font-size:12px;color:#334155;margin-top:4px">' + esc(p.abstract) + '</div>' : '') + '</div>').join('');
    }}
    document.getElementById('searchInput').addEventListener('input', e => renderList(e.target.value));
    renderList('');
  </script>
</body>
</html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


if __name__ == "__main__":
    raise SystemExit(main())
