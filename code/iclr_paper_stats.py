#!/usr/bin/env python3
"""
ICLR 2026 dashboard generator:
- All submissions stats
- Accepted papers stats
- Comparative visualization UI (self-contained HTML)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Sequence

OPENREVIEW_NOTES_API = "https://api2.openreview.net/notes"

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "we",
    "with",
    "our",
    "can",
    "via",
    "using",
    "use",
    "used",
    "new",
    "towards",
    "toward",
    "based",
    "learning",
    "model",
    "models",
    "paper",
    "approach",
    "method",
    "methods",
    "study",
    "analysis",
    "results",
    "framework",
    "performance",
    "achieve",
    "achieves",
    "achieved",
    "improve",
    "improves",
    "improved",
    "state",
    "art",
    "sota",
    "show",
    "shows",
    "demonstrate",
    "demonstrates",
    "demonstrated",
    "propose",
    "proposes",
    "proposed",
    "present",
    "presents",
    "introduce",
    "introduces",
    "introducing",
    "novel",
    "effective",
    "efficient",
    "robust",
    "general",
    "generic",
    "across",
    "through",
    "within",
    "without",
    "toward",
    "towards",
    "where",
    "when",
    "what",
    "who",
    "whom",
    "whose",
    "why",
    "how",
    "while",
    "also",
    "thus",
    "therefore",
    "however",
    "moreover",
    "further",
    "furthermore",
    "overall",
    "finally",
    "first",
    "second",
    "third",
    "both",
    "either",
    "neither",
    "each",
    "every",
    "many",
    "most",
    "some",
    "such",
    "other",
    "others",
    "another",
    "various",
    "several",
    "same",
    "different",
    "existing",
    "recent",
    "previous",
    "prior",
    "current",
    "future",
    "large",
    "small",
    "high",
    "low",
    "higher",
    "lower",
    "better",
    "best",
    "worse",
    "worst",
    "significant",
    "simple",
    "comprehensive",
    "practical",
    "real",
    "world",
    "problem",
    "problems",
    "task",
    "tasks",
    "dataset",
    "datasets",
    "benchmark",
    "benchmarks",
    "experiment",
    "experiments",
    "experimental",
    "evaluation",
    "evaluate",
    "evaluated",
    "metric",
    "metrics",
    "setting",
    "settings",
    "ability",
    "capability",
    "capabilities",
    "challenging",
    "challenge",
    "challenges",
    "proposed",
    "proposing",
    "proposition",
    "architecture",
    "architectures",
    "algorithm",
    "algorithms",
    "technique",
    "techniques",
    "system",
    "systems",
    "module",
    "modules",
    "component",
    "components",
    "feature",
    "features",
    "objective",
    "objectives",
    "loss",
    "optimization",
    "optimize",
    "optimized",
    "training",
    "train",
    "trained",
    "inference",
    "input",
    "inputs",
    "output",
    "outputs",
    "representation",
    "representations",
    "space",
    "knowledge",
    "information",
    "data",
    "result",
    "results",
    "including",
    "include",
    "includes",
    "compared",
    "compare",
    "comparison",
    "gain",
    "gains",
    "baseline",
    "baselines",
    "achieving",
    "obtained",
    "obtain",
    "obtaines",
    "paper",
    "work",
    "works",
    "research",
    "empirical",
    "theoretical",
    "analysis",
    "analyses",
    "finding",
    "findings",
    "newly",
    "ours",
    "our",
    "their",
    "theirs",
    "they",
    "them",
    "themselves",
    "you",
    "your",
    "yours",
    "i",
    "me",
    "my",
    "mine",
    "he",
    "him",
    "his",
    "she",
    "her",
    "hers",
    "itself",
    "themselves",
    "do",
    "does",
    "did",
    "done",
    "doing",
    "have",
    "has",
    "had",
    "having",
    "may",
    "might",
    "must",
    "should",
    "could",
    "would",
    "will",
    "shall",
    "than",
    "then",
    "there",
    "here",
    "these",
    "those",
    "this",
    "that",
    "over",
    "under",
    "before",
    "after",
    "during",
    "between",
    "among",
    "about",
    "around",
    "against",
    "because",
    "if",
    "else",
    "all",
    "any",
    "no",
    "not",
    "nor",
    "yes",
    "we",
    "which",
    "more",
    "most",
    "less",
    "least",
    "few",
    "very",
    "much",
    "many",
    "about",
    "above",
    "across",
    "after",
    "again",
    "against",
    "all",
    "almost",
    "along",
    "already",
    "although",
    "always",
    "among",
    "amongst",
    "amount",
    "another",
    "any",
    "anyhow",
    "anyone",
    "anything",
    "anyway",
    "anywhere",
    "around",
    "back",
    "became",
    "become",
    "becomes",
    "becoming",
    "been",
    "beforehand",
    "behind",
    "being",
    "below",
    "beside",
    "besides",
    "between",
    "beyond",
    "bill",
    "both",
    "bottom",
    "call",
    "cannot",
    "co",
    "con",
    "couldnt",
    "cry",
    "de",
    "describe",
    "detail",
    "down",
    "due",
    "during",
    "eg",
    "eight",
    "eleven",
    "else",
    "elsewhere",
    "empty",
    "enough",
    "etc",
    "even",
    "ever",
    "everyone",
    "everything",
    "everywhere",
    "except",
    "few",
    "fifteen",
    "fify",
    "fill",
    "find",
    "fire",
    "five",
    "former",
    "formerly",
    "forty",
    "found",
    "four",
    "front",
    "full",
    "get",
    "give",
    "go",
    "hence",
    "hereafter",
    "hereby",
    "herein",
    "hereupon",
    "hundred",
    "inc",
    "indeed",
    "interest",
    "into",
    "keep",
    "last",
    "latter",
    "latterly",
    "ltd",
    "made",
    "make",
    "meanwhile",
    "might",
    "mill",
    "mine",
    "moreover",
    "mostly",
    "move",
    "name",
    "namely",
    "neither",
    "never",
    "nevertheless",
    "next",
    "nine",
    "nobody",
    "none",
    "noone",
    "nothing",
    "now",
    "nowhere",
    "often",
    "once",
    "one",
    "only",
    "onto",
    "others",
    "otherwise",
    "part",
    "per",
    "perhaps",
    "please",
    "put",
    "rather",
    "re",
    "same",
    "see",
    "seem",
    "seemed",
    "seeming",
    "seems",
    "serious",
    "several",
    "side",
    "since",
    "sincere",
    "six",
    "sixty",
    "somehow",
    "someone",
    "something",
    "sometime",
    "sometimes",
    "somewhere",
    "still",
    "take",
    "ten",
    "than",
    "thereafter",
    "thereby",
    "therefore",
    "therein",
    "thereupon",
    "thick",
    "thin",
    "third",
    "though",
    "three",
    "throughout",
    "thru",
    "top",
    "together",
    "too",
    "twelve",
    "twenty",
    "two",
    "un",
    "upon",
    "us",
    "very",
    "via",
    "well",
    "whatever",
    "whenever",
    "whereafter",
    "whereas",
    "whereby",
    "wherein",
    "whereupon",
    "wherever",
    "whether",
    "whither",
    "whoever",
    "whole",
    "whom",
    "whose",
    "why",
    "within",
    "without",
    "would",
    "yet",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
    "address",
    "but",
    "can",
    "could",
    "should",
    "would",
    "must",
    "may",
    "might",
    "also",
    "however",
    "therefore",
    "thus",
    "overall",
    "further",
    "furthermore",
    "paper",
    "papers",
    "method",
    "methods",
    "approach",
    "approaches",
    "framework",
    "frameworks",
    "model",
    "models",
    "training",
    "result",
    "results",
    "performance",
    "data",
    "study",
    "studies",
    "analysis",
    "novel",
    "effective",
    "efficient",
    "robust",
    "state-of-the-art",
}

TASK_PATTERNS: Dict[str, Sequence[str]] = {
    "Vision-Language / VLM": [r"\bvlm\b", r"\bvision[- ]language\b", r"\bmultimodal\b", r"\bimage[- ]text\b"],
    "Retrieval": [r"\bretrieval\b", r"\bdense retrieval\b", r"\bnearest neighbor\b", r"\brag\b"],
    "Segmentation": [r"\bsegmentation\b", r"\bsemantic segmentation\b", r"\binstance segmentation\b", r"\bpanoptic\b"],
    "Detection": [r"\bdetection\b", r"\bobject detection\b"],
    "Classification": [r"\bclassification\b", r"\bclassifier\b"],
    "Generation": [r"\bgeneration\b", r"\bgenerative\b", r"\btext-to-image\b", r"\bdiffusion\b"],
    "Reasoning": [r"\breasoning\b", r"\bchain of thought\b", r"\bcot\b"],
    "Planning / Decision": [r"\bplanning\b", r"\bdecision[- ]making\b", r"\breinforcement learning\b", r"\brl\b"],
    "Recommendation": [r"\brecommendation\b", r"\brecommender\b"],
    "Time Series": [r"\btime series\b", r"\bforecasting\b"],
    "Graph Learning": [r"\bgraph neural network\b", r"\bgnn\b", r"\bgraph learning\b"],
    "Speech / Audio": [r"\bspeech\b", r"\baudio\b", r"\basr\b", r"\btts\b"],
    "Robotics": [r"\brobot\b", r"\brobotics\b", r"\bmanipulation\b"],
}

TECHNIQUE_PATTERNS: Dict[str, Sequence[str]] = {
    "Transformer": [r"\btransformer\b", r"\battention\b"],
    "MoE": [r"\bmoe\b", r"\bmixture of experts\b"],
    "Diffusion": [r"\bdiffusion\b", r"\bddpm\b", r"\bscore[- ]based\b"],
    "Contrastive Learning": [r"\bcontrastive\b", r"\binfonce\b"],
    "RLHF / Preference Opt": [r"\brlhf\b", r"\bdpo\b", r"\bpreference optimization\b"],
    "RAG": [r"\brag\b", r"\bretrieval[- ]augmented\b"],
    "LoRA / PEFT": [r"\blora\b", r"\bpeft\b", r"\badapter\b"],
    "Distillation": [r"\bdistillation\b", r"\bteacher[- ]student\b"],
    "Quantization": [r"\bquantization\b", r"\b4-bit\b", r"\b8-bit\b"],
    "Pruning / Sparsity": [r"\bpruning\b", r"\bsparse\b", r"\bsparsity\b"],
    "Self-Supervised": [r"\bself-supervised\b", r"\bssl\b", r"\bmasked\b"],
    "GNN": [r"\bgnn\b", r"\bgraph neural network\b"],
    "Federated": [r"\bfederated\b"],
    "Bayesian / Probabilistic": [r"\bbayesian\b", r"\bprobabilistic\b"],
    "Test-Time Adaptation": [r"\btest[- ]time\b", r"\btta\b", r"\badaptation\b"],
}

SPECIAL_TOPIC_PATTERNS: Dict[str, Sequence[str]] = {
    "LLM 安全可信": [r"\bsafety\b", r"\balignment\b", r"\bjailbreak\b", r"\btrustworthy\b"],
    "医学大模型 / 多模态": [r"\bmedical\b", r"\bclinical\b", r"\bmultimodal\b"],
    "脑解码": [r"\bbrain decoding\b", r"\bbci\b", r"\beeg\b", r"\bfmri\b"],
}


@dataclass
class Paper:
    paper_id: str
    forum: str
    title: str
    abstract: str
    venue: str
    decision: str
    cdate: int
    openreview_url: str
    accepted: bool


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


def tokenize(text: str) -> List[str]:
    s = re.sub(r"[^a-z0-9\s\-]", " ", text.lower())
    s = re.sub(r"\s+", " ", s).strip()
    toks: List[str] = []
    for t in s.split(" "):
        if not t or t in STOPWORDS or t.isdigit() or len(t) < 3:
            continue
        toks.append(t)
    return toks


def keyword_stats(texts: Iterable[str], top_k: int) -> List[tuple[str, int]]:
    uni = Counter()
    bi = Counter()
    for txt in texts:
        toks = tokenize(txt)
        uni.update(toks)
        for i in range(len(toks) - 1):
            bi[f"{toks[i]} {toks[i + 1]}"] += 1
    mixed = Counter(uni)
    for k, v in bi.items():
        if v >= 2:
            mixed[k] = v
    return mixed.most_common(top_k)


def count_by_patterns(texts: Iterable[str], patterns_map: Dict[str, Sequence[str]]) -> List[tuple[str, int]]:
    c = Counter()
    for txt in texts:
        low = txt.lower()
        for name, pats in patterns_map.items():
            if any(re.search(p, low) for p in pats):
                c[name] += 1
    return c.most_common()


def write_csv(path: str, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(list(header))
        for row in rows:
            w.writerow(list(row))


def dt_str(ms: int) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def merge_compare(all_rows: List[tuple[str, int]], acc_rows: List[tuple[str, int]], top_k: int) -> List[dict]:
    all_map = dict(all_rows)
    acc_map = dict(acc_rows)
    keys = set(all_map) | set(acc_map)
    sorted_keys = sorted(keys, key=lambda k: all_map.get(k, 0), reverse=True)[:top_k]
    out = []
    for k in sorted_keys:
        n_all = int(all_map.get(k, 0))
        n_acc = int(acc_map.get(k, 0))
        out.append(
            {
                "name": k,
                "all": n_all,
                "accepted": n_acc,
                "accept_rate": (n_acc / n_all * 100.0) if n_all else 0.0,
            }
        )
    return out


def topic_stats(papers: List[Paper], topic_patterns: Dict[str, Sequence[str]]) -> List[dict]:
    out: List[dict] = []
    for name, patterns in topic_patterns.items():
        def hit(p: Paper) -> bool:
            t = f"{p.title} {p.abstract}".lower()
            return any(re.search(pat, t) for pat in patterns)

        matched = [p for p in papers if hit(p)]
        matched_sorted = sorted(matched, key=lambda x: x.cdate, reverse=True)
        acc = [p for p in matched if p.accepted]
        rej = [p for p in matched if not p.accepted]

        out.append(
            {
                "name": name,
                "keywords": ", ".join(patterns),
                "all": len(matched),
                "accepted": len(acc),
                "rejected": len(rej),
                "accept_rate": (len(acc) / len(matched) * 100.0) if matched else 0.0,
                "accepted_papers": [
                    {"title": p.title, "url": p.openreview_url, "cdate_str": dt_str(p.cdate)} for p in sorted(acc, key=lambda x: x.cdate, reverse=True)
                ],
                "not_accepted_papers": [
                    {"title": p.title, "url": p.openreview_url, "cdate_str": dt_str(p.cdate)} for p in sorted(rej, key=lambda x: x.cdate, reverse=True)
                ],
                "all_papers": [
                    {"title": p.title, "url": p.openreview_url, "cdate_str": dt_str(p.cdate)} for p in matched_sorted
                ],
            }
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
