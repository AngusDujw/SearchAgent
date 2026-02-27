"""
Unsupervised clustering of papers by title+abstract using Gemini (LLM-only).
All papers (title+abstract) are sent to Gemini; Gemini directly returns clusters
and paper-to-cluster assignments. No local KMeans / TF-IDF is used.
"""

from __future__ import annotations

import os
import re
import json
from typing import Any, List, Dict

try:
    # Gemini / Google GenAI Python SDK
    from google import genai
except ImportError:
    genai = None


def _extract_yaml_block(content: str) -> str:
    pattern = r"```yaml\s*\n(.*?)```"
    m = re.search(pattern, content, re.DOTALL)
    if m:
        return m.group(1).strip()
    m = re.search(r"```\s*\n(.*?)```", content, re.DOTALL)
    if m:
        return m.group(1).strip()
    return ""


def load_clustering_config(path: str) -> Dict[str, Any]:
    """Load clustering parameters from MD file (YAML block). Returns dict with method, n_clusters, etc."""
    try:
        import yaml
    except ImportError:
        return {}
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    yaml_str = _extract_yaml_block(content)
    if not yaml_str:
        return {}
    data = yaml.safe_load(yaml_str)
    if not isinstance(data, dict):
        return {}
    # support top-level "clustering:" or direct keys
    cfg = data.get("clustering", data)
    if not isinstance(cfg, dict):
        return {}
    return cfg


def _dt_str(ms: int) -> str:
    if not ms:
        return ""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def _build_texts(
    papers: List[Any],
    title_attr: str,
    abstract_attr: str,
) -> List[str]:
    texts: List[str] = []
    for p in papers:
        t = getattr(p, title_attr, "") or ""
        a = getattr(p, abstract_attr, "") or ""
        txt = f"{t} {a}".strip()
        texts.append(txt or "(no text)")
    return texts


def _cluster_with_gemini_generative(
    texts: List[str],
    config: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Ask Gemini to directly cluster texts.

    Returns list of clusters in the form:
    [
      {"id": "c1", "name": "...", "paper_indices": [0, 2, 5]},
      ...
    ]
    or [] on failure.
    """
    if genai is None:
        return []

    api_key = os.environ.get("GOOGLE_API_KEY") or config.get("google_api_key")
    if not api_key:
        return []

    n = len(texts)
    if n < 2:
        return []

    max_clusters = int(config.get("max_clusters", config.get("n_clusters", 10)) or 10)
    max_clusters = max(2, min(max_clusters, n))
    llm_model = config.get("llm_model", "gemini-2.5-flash")

    # Build compact JSON of items to reduce token usage
    items = [
        {
            "index": i,
            "title": texts[i][:300],
        }
        for i in range(n)
    ]
    items_json = json.dumps(items, ensure_ascii=False)

    prompt = f"""
You are a research topic clustering assistant.

You will receive a JSON array of papers, each with:
- index: integer
- title: paper title (may be truncated)

Goal: cluster these papers into coherent research directions/topics.

Constraints:
- Use AT MOST {max_clusters} clusters.
- Every index from 0 to {n-1} must appear in at least one cluster.
- Indices must be integers that refer to the given papers.
- Output MUST be valid JSON, with no extra text.

Input papers (JSON):
{items_json}

Now respond ONLY with JSON in the following exact schema:
{{
  "clusters": [
    {{
      "id": "c1",
      "name": "short topic name (<= 30 chars, Chinese or English both ok)",
      "paper_indices": [0, 3, 5]
    }},
    {{
      "id": "c2",
      "name": "...",
      "paper_indices": [1, 2]
    }}
  ]
}}
"""

    try:
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=llm_model,
            contents=prompt,
            config={"response_modalities": ["TEXT"]},
        )
    except Exception as e:
        print(f"[Clusters][Gemini] API error: {e}", flush=True)
        return []

    try:
        text = resp.candidates[0].content.parts[0].text  # type: ignore[assignment]
    except Exception as e:
        print(f"[Clusters][Gemini] missing text in response: {e}", flush=True)
        return []

    raw = (text or "").strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        lines = raw.splitlines()
        if len(lines) >= 2 and "```" in lines[0] and "```" in lines[-1]:
            raw = "\n".join(lines[1:-1]).strip()
    # Fallback: take substring between first { and last }
    json_str = raw
    if not (json_str.startswith("{") and json_str.endswith("}")):
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            json_str = raw[start : end + 1]
    try:
        data = json.loads(json_str)
    except Exception as e:
        print(f"[Clusters][Gemini] JSON parse failed: {e}", flush=True)
        print(f"[Clusters][Gemini] raw text (truncated): {raw[:200]!r}", flush=True)
        return []

    clusters = data.get("clusters")
    if not isinstance(clusters, list):
        return []

    norm_clusters: List[Dict[str, Any]] = []
    for idx, c in enumerate(clusters):
        if not isinstance(c, dict):
            continue
        cid = c.get("id") or f"c{idx+1}"
        name = c.get("name") or f"Cluster {idx+1}"
        papers_raw = c.get("paper_indices") or c.get("papers") or []
        if not isinstance(papers_raw, list):
            continue
        paper_indices: List[int] = []
        for v in papers_raw:
            try:
                iv = int(v)
            except Exception:
                continue
            if 0 <= iv < n:
                paper_indices.append(iv)
        if not paper_indices:
            continue
        norm_clusters.append(
            {
                "id": str(cid),
                "name": str(name),
                "paper_indices": paper_indices,
            }
        )
    return norm_clusters


def cluster_papers_unsupervised(
    papers: List[Any],
    config: Dict[str, Any],
    title_attr: str = "title",
    abstract_attr: str = "abstract",
) -> List[Dict[str, Any]]:
    """
    Cluster all papers by title+abstract using Gemini (LLM-only, no local KMeans).
    Returns list of {id, name, count, papers}.
    """
    texts = _build_texts(papers, title_attr, abstract_attr)
    if len(texts) < 2:
        return []

    clusters = _cluster_with_gemini_generative(texts, config)
    if not clusters:
        return []

    n = len(papers)
    out: List[Dict[str, Any]] = []
    for c in clusters:
        cid = c.get("id", "")
        name = c.get("name", "")
        indices = c.get("paper_indices") or []
        if not indices:
            continue
        # Deduplicate & sort indices, filter invalid
        uniq_indices = sorted({i for i in indices if isinstance(i, int) and 0 <= i < n})
        if not uniq_indices:
            continue
        cluster_papers = []
        for i in uniq_indices:
            p = papers[i]
            title = getattr(p, title_attr, "") or ""
            cluster_papers.append({
                "title": title,
                "url": getattr(p, "openreview_url", ""),
                "year": getattr(p, "year", None),
                "citations": getattr(p, "citations", 0),
                "cdate_str": _dt_str(getattr(p, "cdate", 0)) if getattr(p, "cdate", 0) else "",
            })
        out.append(
            {
                "id": str(cid) or f"c{len(out)+1}",
                "name": str(name) or (texts[uniq_indices[0]][:80] if texts[uniq_indices[0]] else f"Cluster {len(out)+1}"),
                "count": len(cluster_papers),
                "papers": cluster_papers,
            }
        )
    return sorted(out, key=lambda x: -x["count"])
