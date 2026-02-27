#!/usr/bin/env python3
"""
ICLR 2026 dashboard generator:
- All submissions stats
- Accepted papers stats
- Comparative visualization UI (self-contained HTML)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Iterable, List

# Ensure code directory is on path when run from repo root
_code_dir = os.path.dirname(os.path.abspath(__file__))
if _code_dir not in sys.path:
    sys.path.insert(0, _code_dir)

from stats_common import (
    Paper,
    TASK_PATTERNS,
    TECHNIQUE_PATTERNS,
    SPECIAL_TOPIC_PATTERNS,
    tokenize,
    keyword_stats,
    count_by_patterns,
    merge_compare,
    topic_stats,
    write_csv,
    dt_str,
    ensure_dir,
)

OPENREVIEW_NOTES_API = "https://api2.openreview.net/notes"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate ICLR submission vs accepted dashboard")
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--venue", type=str, default="ICLR")
    p.add_argument("--top-k", type=int, default=20)
    p.add_argument("--limit", type=int, default=None, help="Debug subset")
    p.add_argument("--outdir", type=str, default="output/iclr2026_dashboard")
    p.add_argument("--invitation", type=str, default=None)
    return p.parse_args()


def fetch_json(url: str, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "iclr-compare-dashboard/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def content_value(content_obj, key: str) -> str:
    if not isinstance(content_obj, dict):
        return ""
    v = content_obj.get(key, "")
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    if v is None:
        return ""
    if isinstance(v, list):
        return " ".join(str(x) for x in v if x is not None)
    return str(v)


def fetch_all_notes(invitation: str, debug_limit: int | None = None) -> List[dict]:
    notes: List[dict] = []
    offset = 0
    limit = 1000
    seen = set()
    print(f"[Fetch] invitation={invitation}", flush=True)
    while True:
        query = urllib.parse.urlencode({"invitation": invitation, "limit": limit, "offset": offset})
        url = f"{OPENREVIEW_NOTES_API}?{query}"
        payload = fetch_json(url)
        batch = payload.get("notes", [])
        print(f"[Fetch] offset={offset} got={len(batch)} total={len(notes) + len(batch)}", flush=True)
        if not batch:
            break
        first_id = batch[0].get("id")
        if first_id and first_id in seen:
            break
        if first_id:
            seen.add(first_id)
        notes.extend(batch)
        offset += len(batch)
        if debug_limit and len(notes) >= debug_limit:
            return notes[:debug_limit]
        if len(batch) < limit:
            break
        time.sleep(0.05)
    return notes


def looks_accepted(venue_value: str, decision_value: str, venue: str, year: int) -> bool:
    v = (venue_value or "").strip().lower()
    d = (decision_value or "").strip().lower()
    negative = ["withdrawn", "submitted to", "desk rejected", "rejected", "declined"]
    if any(x in v for x in negative) or any(x in d for x in negative):
        return False
    # ICLR convention: "ICLR 2026 Poster" / "ICLR 2026 Oral" are accepted.
    if any(x in d for x in ["accept", "oral", "spotlight", "poster"]):
        return True
    if any(x in v for x in ["accept", "oral", "spotlight", "poster"]):
        return True
    conference_tag = f"{venue.lower()} {year} conference"
    return conference_tag in v and "submitted to" not in v and "rejected" not in v and "withdrawn" not in v


def to_papers(notes: Iterable[dict], venue: str, year: int) -> List[Paper]:
    out: List[Paper] = []
    for n in notes:
        c = n.get("content", {})
        title = content_value(c, "title").strip()
        abstract = content_value(c, "abstract").strip()
        if not title or not abstract:
            continue
        paper_id = str(n.get("id") or "")
        forum = str(n.get("forum") or paper_id)
        venue_value = content_value(c, "venue")
        decision_value = content_value(c, "decision")
        out.append(
            Paper(
                paper_id=paper_id,
                forum=forum,
                title=title,
                abstract=abstract,
                venue=venue_value,
                decision=decision_value,
                cdate=int(n.get("cdate") or 0),
                openreview_url=f"https://openreview.net/forum?id={forum}",
                accepted=looks_accepted(venue_value, decision_value, venue=venue, year=year),
            )
        )
    return out


def build_html(path: str, dashboard: dict) -> None:
    payload = json.dumps(dashboard, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>投稿 vs 接收 对比</title>
  <style>
    :root {{
      --bg: #f6fafc;
      --card: #fff;
      --ink: #0f172a;
      --muted: #64748b;
      --line: #d8e3ef;
      --all: #0ea5e9;
      --acc: #16a34a;
      --hl: #f0f9ff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      background: radial-gradient(circle at 0% 0%, #e8fff7 0%, transparent 30%), var(--bg);
      font-family: "Avenir Next", "PingFang SC", "Noto Sans SC", "Segoe UI", sans-serif;
    }}
    .wrap {{ max-width: 1280px; margin: 0 auto; padding: 20px; }}
    h1 {{ margin: 0 0 8px; font-size: 34px; letter-spacing: .5px; }}
    .sub {{ color: var(--muted); margin-bottom: 16px; }}
    .stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px;
    }}
    .k {{ color: var(--muted); font-size: 12px; }}
    .v {{ font-size: 28px; font-weight: 800; margin-top: 6px; }}
    .grid {{ margin-top: 12px; display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px;
      min-height: 280px;
    }}
    .panel h3 {{ margin: 0 0 10px; font-size: 16px; }}
    .legend {{ display: flex; gap: 12px; margin-bottom: 8px; color: var(--muted); font-size: 12px; }}
    .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; margin-right: 4px; }}
    .rows {{ display: flex; flex-direction: column; gap: 8px; }}
    .row-title {{ font-size: 12px; font-weight: 700; color: #334155; margin-bottom: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .bar-wrap {{ position: relative; height: 10px; background: #edf4fb; border-radius: 10px; overflow: hidden; }}
    .bar-all {{ position: absolute; left: 0; top: 0; bottom: 0; background: var(--all); opacity: .55; }}
    .bar-acc {{ position: absolute; left: 0; top: 0; bottom: 0; background: var(--acc); opacity: .9; }}
    .counts {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
    .topic-grid {{
      margin-top: 12px;
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 12px;
    }}
    .topic h4 {{ margin: 0 0 6px; font-size: 16px; }}
    .topic .kws {{ color: var(--muted); font-size: 12px; margin-bottom: 6px; }}
    .topic .nums {{ font-size: 13px; margin-bottom: 6px; }}
    .topic .block-title {{ font-size: 12px; font-weight: 700; margin-top: 8px; }}
    .topic .listbox {{
      max-height: 220px;
      overflow: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 6px;
      background: #fcfdff;
    }}
    .topic ul {{ margin: 4px 0 0; padding-left: 16px; }}
    .topic li {{ margin: 2px 0; font-size: 12px; }}
    .topic a {{ color: #0b63b6; text-decoration: none; }}
    .topic a:hover {{ text-decoration: underline; }}
    .tables {{
      margin-top: 12px;
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }}
    .paper-panel {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px;
      min-height: 460px;
    }}
    .tabs {{ display: flex; gap: 8px; margin-bottom: 8px; }}
    button.tab {{
      border: 1px solid var(--line);
      background: #f8fbff;
      border-radius: 9px;
      padding: 6px 10px;
      cursor: pointer;
      font-weight: 700;
    }}
    button.tab.active {{ background: var(--hl); border-color: #97cbff; color: #0b63b6; }}
    input[type=search] {{
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 10px 11px;
      margin-bottom: 8px;
      font-size: 14px;
    }}
    .list {{ max-height: 640px; overflow: auto; display: grid; gap: 8px; }}
    .paper {{
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 10px;
      background: #fcfdff;
    }}
    .paper a {{ color: #0b63b6; font-weight: 700; text-decoration: none; }}
    .paper a:hover {{ text-decoration: underline; }}
    .meta {{ color: var(--muted); font-size: 12px; margin-top: 3px; }}
    .abs {{ margin-top: 6px; color: #334155; font-size: 13px; line-height: 1.45; }}
    .empty {{ color: var(--muted); padding: 20px; text-align: center; }}
    @media (max-width: 1050px) {{
      .stats {{ grid-template-columns: repeat(2, 1fr); }}
      .grid {{ grid-template-columns: 1fr; }}
      .topic-grid {{ grid-template-columns: 1fr; }}
      .tables {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1 id="mainTitle">投稿 vs 接收 对比面板</h1>
    <div class="sub" id="sub"></div>
    <div class="stats">
      <div class="card"><div class="k">所有投稿</div><div class="v" id="nAll">-</div></div>
      <div class="card"><div class="k">已接收</div><div class="v" id="nAcc">-</div></div>
      <div class="card"><div class="k">接收率（当前公开）</div><div class="v" id="accRate">-</div></div>
      <div class="card"><div class="k">生成时间</div><div class="v" id="genAt" style="font-size:16px;line-height:1.3;">-</div></div>
    </div>
    <div class="grid">
      <div class="panel">
        <h3>关键词对比 Top 20</h3>
        <div class="legend"><span><i class="dot" style="background:var(--all)"></i>All</span><span><i class="dot" style="background:var(--acc)"></i>Accepted</span></div>
        <div class="rows" id="kwRows"></div>
      </div>
      <div class="panel">
        <h3>任务对比</h3>
        <div class="legend"><span><i class="dot" style="background:var(--all)"></i>All</span><span><i class="dot" style="background:var(--acc)"></i>Accepted</span></div>
        <div class="rows" id="taskRows"></div>
      </div>
      <div class="panel">
        <h3>技术对比</h3>
        <div class="legend"><span><i class="dot" style="background:var(--all)"></i>All</span><span><i class="dot" style="background:var(--acc)"></i>Accepted</span></div>
        <div class="rows" id="techRows"></div>
      </div>
    </div>
    <div class="topic-grid" id="topicGrid"></div>
    <div class="tables">
      <div class="paper-panel">
        <h3>论文列表（可跳转 OpenReview）</h3>
        <div class="tabs">
          <button class="tab active" id="tabAll">所有投稿</button>
          <button class="tab" id="tabAcc">已接收</button>
        </div>
        <input id="q" type="search" placeholder="搜索标题/摘要/venue..." />
        <div class="list" id="list"></div>
      </div>
      <div class="paper-panel">
        <h3>说明</h3>
        <p>1) 当前“已接收”由 OpenReview 的 <code>venue/decision</code> 字段判定。</p>
        <p>2) 若会期尚未公开最终录用，已接收可能为 0（这是数据源状态，不是脚本错误）。</p>
        <p>3) 每条论文可直接点击跳转到 OpenReview 对应页面。</p>
      </div>
    </div>
  </div>
  <script>
    const DATA = {payload};
    const fmtPct = (a, b) => b ? ((a / b) * 100).toFixed(2) + '%' : '0%';
    function esc(s) {{
      return String(s || '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
    }}
    function renderCompare(rows, id) {{
      const root = document.getElementById(id);
      if (!rows.length) {{
        root.innerHTML = '<div class="empty">无数据</div>'; return;
      }}
      const max = Math.max(...rows.map(x => Math.max(x.all, x.accepted)), 1);
      root.innerHTML = rows.map(r => {{
        const wAll = Math.max(2, Math.round(r.all / max * 100));
        const wAcc = Math.max(2, Math.round(r.accepted / max * 100));
        return `<div>
          <div class="row-title" title="${{esc(r.name)}}">${{esc(r.name)}}</div>
          <div class="bar-wrap"><div class="bar-all" style="width:${{wAll}}%"></div><div class="bar-acc" style="width:${{wAcc}}%"></div></div>
          <div class="counts">All: ${{r.all}} · Accepted: ${{r.accepted}} · Rate: ${{fmtPct(r.accepted, r.all)}}</div>
        </div>`;
      }}).join('');
    }}
    function renderTopics(rows, id) {{
      const root = document.getElementById(id);
      if (!rows.length) {{
        root.innerHTML = '<div class="empty">无专题数据</div>'; return;
      }}
      const listHtml = (arr) => {{
        if (!arr.length) return '<div class="empty" style="padding:4px 0;">无</div>';
        return `<ul>${{arr.map(x => `<li><a href="${{x.url}}" target="_blank" rel="noopener noreferrer">${{esc(x.title)}}</a>${{x.cdate_str ? ' <span class="meta">(' + esc(x.cdate_str) + ')</span>' : ''}}</li>`).join('')}}</ul>`;
      }};
      root.innerHTML = rows.map(t => `<div class="panel topic">
        <h4>${{esc(t.name)}}</h4>
        <div class="kws">关键词：${{esc(t.keywords)}}</div>
        <div class="nums">All: <b>${{t.all}}</b> · Accepted: <b>${{t.accepted}}</b> · 接受率: <b>${{fmtPct(t.accepted, t.all)}}</b></div>
        <div class="block-title">所有投稿（全部，${{t.all}}）</div>
        <div class="listbox">${{listHtml(t.all_papers)}}</div>
        <div class="block-title">已接受论文（全部，${{t.accepted}}）</div>
        <div class="listbox">${{listHtml(t.accepted_papers)}}</div>
      </div>`).join('');
    }}
    function renderList(mode, query) {{
      const root = document.getElementById('list');
      const bag = mode === 'accepted' ? DATA.accepted_papers : DATA.all_papers;
      const q = (query || '').trim().toLowerCase();
      const rows = bag.filter(p => {{
        if (!q) return true;
        return `${{p.title}} ${{p.abstract}} ${{p.venue}}`.toLowerCase().includes(q);
      }});
      if (!rows.length) {{
        root.innerHTML = '<div class="empty">没有匹配结果</div>'; return;
      }}
      root.innerHTML = rows.map(p => `<div class="paper">
        <a href="${{p.openreview_url}}" target="_blank" rel="noopener noreferrer">${{esc(p.title)}}</a>
        <div class="meta">${{esc(p.venue)}}${{p.cdate_str ? ' · ' + p.cdate_str : ''}}</div>
        <div class="abs">${{esc(p.abstract)}}</div>
      </div>`).join('');
    }}
    let mode = 'all';
    function activateTabs() {{
      document.getElementById('tabAll').classList.toggle('active', mode === 'all');
      document.getElementById('tabAcc').classList.toggle('active', mode === 'accepted');
    }}
    document.getElementById('tabAll').onclick = () => {{
      mode = 'all'; activateTabs(); renderList(mode, document.getElementById('q').value);
    }};
    document.getElementById('tabAcc').onclick = () => {{
      mode = 'accepted'; activateTabs(); renderList(mode, document.getElementById('q').value);
    }};
    document.getElementById('q').addEventListener('input', (e) => renderList(mode, e.target.value));

    document.getElementById('nAll').textContent = DATA.meta.total_all;
    document.getElementById('nAcc').textContent = DATA.meta.total_accepted;
    document.getElementById('accRate').textContent = fmtPct(DATA.meta.total_accepted, DATA.meta.total_all);
    document.getElementById('genAt').textContent = DATA.meta.generated_at_iso;
    document.getElementById('mainTitle').textContent = `${{DATA.meta.venue}} ${{DATA.meta.year}}：投稿 vs 接收 对比面板`;
    document.getElementById('sub').textContent = `来源: ${{DATA.meta.venue}} ${{DATA.meta.year}} · invitation: ${{DATA.meta.invitation}}`;

    renderCompare(DATA.compare_keywords, 'kwRows');
    renderCompare(DATA.compare_tasks, 'taskRows');
    renderCompare(DATA.compare_techniques, 'techRows');
    renderTopics(DATA.topic_stats || [], 'topicGrid');
    activateTabs();
    renderList(mode, '');
  </script>
</body>
</html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def main() -> int:
    args = parse_args()
    invitation = args.invitation or f"{args.venue}.cc/{args.year}/Conference/-/Submission"
    notes = fetch_all_notes(invitation, debug_limit=args.limit)
    papers = to_papers(notes, venue=args.venue, year=args.year)
    if args.limit:
        papers = papers[: args.limit]

    all_papers = papers
    accepted_papers = [p for p in papers if p.accepted]

    all_corpus = [f"{p.title} {p.abstract}" for p in all_papers]
    acc_corpus = [f"{p.title} {p.abstract}" for p in accepted_papers]

    all_kw = keyword_stats(all_corpus, args.top_k)
    acc_kw = keyword_stats(acc_corpus, args.top_k)
    all_task = count_by_patterns(all_corpus, TASK_PATTERNS)
    acc_task = count_by_patterns(acc_corpus, TASK_PATTERNS)
    all_tech = count_by_patterns(all_corpus, TECHNIQUE_PATTERNS)
    acc_tech = count_by_patterns(acc_corpus, TECHNIQUE_PATTERNS)

    compare_keywords = merge_compare(all_kw, acc_kw, args.top_k)
    compare_tasks = merge_compare(all_task, acc_task, max(args.top_k, 20))
    compare_techniques = merge_compare(all_tech, acc_tech, max(args.top_k, 20))
    special_topics = topic_stats(all_papers, SPECIAL_TOPIC_PATTERNS)

    ensure_dir(args.outdir)
    all_csv = os.path.join(args.outdir, "papers_all.csv")
    acc_csv = os.path.join(args.outdir, "papers_accepted.csv")
    all_jsonl = os.path.join(args.outdir, "papers_all.jsonl")
    acc_jsonl = os.path.join(args.outdir, "papers_accepted.jsonl")
    compare_json = os.path.join(args.outdir, "dashboard_data.json")
    index_html = os.path.join(args.outdir, "index.html")
    meta_json = os.path.join(args.outdir, "meta.json")
    compare_kw_csv = os.path.join(args.outdir, "compare_keywords.csv")
    compare_task_csv = os.path.join(args.outdir, "compare_tasks.csv")
    compare_tech_csv = os.path.join(args.outdir, "compare_techniques.csv")

    write_csv(
        all_csv,
        ["id", "title", "abstract", "venue", "decision", "accepted", "openreview_url", "cdate"],
        [[p.paper_id, p.title, p.abstract, p.venue, p.decision, p.accepted, p.openreview_url, p.cdate] for p in all_papers],
    )
    write_csv(
        acc_csv,
        ["id", "title", "abstract", "venue", "decision", "accepted", "openreview_url", "cdate"],
        [[p.paper_id, p.title, p.abstract, p.venue, p.decision, p.accepted, p.openreview_url, p.cdate] for p in accepted_papers],
    )
    with open(all_jsonl, "w", encoding="utf-8") as f:
        for p in all_papers:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")
    with open(acc_jsonl, "w", encoding="utf-8") as f:
        for p in accepted_papers:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")

    write_csv(
        compare_kw_csv,
        ["name", "all", "accepted", "accept_rate_pct"],
        [[x["name"], x["all"], x["accepted"], f'{x["accept_rate"]:.2f}'] for x in compare_keywords],
    )
    write_csv(
        compare_task_csv,
        ["name", "all", "accepted", "accept_rate_pct"],
        [[x["name"], x["all"], x["accepted"], f'{x["accept_rate"]:.2f}'] for x in compare_tasks],
    )
    write_csv(
        compare_tech_csv,
        ["name", "all", "accepted", "accept_rate_pct"],
        [[x["name"], x["all"], x["accepted"], f'{x["accept_rate"]:.2f}'] for x in compare_techniques],
    )

    meta = {
        "venue": args.venue,
        "year": args.year,
        "invitation": invitation,
        "total_fetched_notes": len(notes),
        "total_all": len(all_papers),
        "total_accepted": len(accepted_papers),
        "generated_at_unix": int(time.time()),
        "generated_at_iso": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    with open(meta_json, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    dashboard = {
        "meta": meta,
        "compare_keywords": compare_keywords,
        "compare_tasks": compare_tasks,
        "compare_techniques": compare_techniques,
        "topic_stats": special_topics,
        "all_papers": [
            {
                "id": p.paper_id,
                "title": p.title,
                "abstract": p.abstract,
                "venue": p.venue,
                "decision": p.decision,
                "accepted": p.accepted,
                "openreview_url": p.openreview_url,
                "cdate": p.cdate,
                "cdate_str": dt_str(p.cdate),
            }
            for p in all_papers
        ],
        "accepted_papers": [
            {
                "id": p.paper_id,
                "title": p.title,
                "abstract": p.abstract,
                "venue": p.venue,
                "decision": p.decision,
                "accepted": p.accepted,
                "openreview_url": p.openreview_url,
                "cdate": p.cdate,
                "cdate_str": dt_str(p.cdate),
            }
            for p in accepted_papers
        ],
    }
    with open(compare_json, "w", encoding="utf-8") as f:
        json.dump(dashboard, f, ensure_ascii=False)

    build_html(index_html, dashboard)

    print(f"Saved: {all_csv}")
    print(f"Saved: {acc_csv}")
    print(f"Saved: {all_jsonl}")
    print(f"Saved: {acc_jsonl}")
    print(f"Saved: {compare_kw_csv}")
    print(f"Saved: {compare_task_csv}")
    print(f"Saved: {compare_tech_csv}")
    print(f"Saved: {compare_json}")
    print(f"Saved: {index_html}")
    print(f"Saved: {meta_json}")
    print(f"All submissions: {len(all_papers)}")
    print(f"Accepted papers: {len(accepted_papers)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
