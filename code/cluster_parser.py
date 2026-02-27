"""
Parse scholar_clusters.md and match papers (title+abstract) to clusters.
Generic: clusters are defined in YAML inside the MD file; any discipline.
"""

from __future__ import annotations

import re
from typing import Any, List, Dict

DEFAULT_CLUSTERS_PATH = "scholar_clusters.md"


def _extract_yaml_block(content: str) -> str:
    """Extract first fenced ```yaml ... ``` block from markdown."""
    pattern = r"```yaml\s*\n(.*?)```"
    m = re.search(pattern, content, re.DOTALL)
    if m:
        return m.group(1).strip()
    pattern = r"```\s*\n(.*?)```"
    m = re.search(pattern, content, re.DOTALL)
    if m:
        return m.group(1).strip()
    return ""


def load_clusters(path: str) -> List[Dict[str, Any]]:
    """
    Load cluster definitions from a markdown file containing a YAML block.
    Returns list of dicts: id, name, keywords_any (list), regex_any (list, optional).
    """
    try:
        import yaml
    except ImportError:
        return []
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    yaml_str = _extract_yaml_block(content)
    if not yaml_str:
        return []
    data = yaml.safe_load(yaml_str)
    if not isinstance(data, dict) or "clusters" not in data:
        return []
    raw = data["clusters"]
    if not isinstance(raw, list):
        return []
    clusters: List[Dict[str, Any]] = []
    for c in raw:
        if not isinstance(c, dict):
            continue
        cid = c.get("id") or c.get("id_")
        name = c.get("name") or c.get("label") or str(cid) or "?"
        kw = c.get("keywords_any")
        if isinstance(kw, str):
            kw = [kw]
        if not isinstance(kw, list):
            kw = []
        rx = c.get("regex_any")
        if isinstance(rx, str):
            rx = [rx]
        if not isinstance(rx, list):
            rx = []
        clusters.append({
            "id": str(cid),
            "name": str(name),
            "keywords_any": [str(k).strip() for k in kw if k],
            "regex_any": [str(r).strip() for r in rx if r],
        })
    return clusters


def _match_text(text: str, cluster: Dict[str, Any]) -> bool:
    """Return True if text matches cluster (any keyword or any regex)."""
    low = (text or "").lower()
    for kw in cluster.get("keywords_any") or []:
        if kw and kw.lower() in low:
            return True
    for pat in cluster.get("regex_any") or []:
        if pat and re.search(pat, low):
            return True
    return False


def compute_cluster_stats(
    papers: List[Any],
    clusters: List[Dict[str, Any]],
    title_attr: str = "title",
    abstract_attr: str = "abstract",
) -> List[Dict[str, Any]]:
    """
    For each cluster, count papers whose title+abstract match (multi-label).
    papers: list of objects with .title and .abstract (or use attr names).
    Returns list of {id, name, count, papers: [...]} for dashboard.
    """
    out: List[Dict[str, Any]] = []
    for cl in clusters:
        matched: List[Dict[str, Any]] = []
        for p in papers:
            title = getattr(p, title_attr, "") or ""
            abstract = getattr(p, abstract_attr, "") or ""
            text = f"{title} {abstract}"
            if _match_text(text, cl):
                cdate = getattr(p, "cdate", 0)
                matched.append({
                    "title": title,
                    "url": getattr(p, "openreview_url", ""),
                    "year": getattr(p, "year", None),
                    "citations": getattr(p, "citations", 0),
                    "cdate_str": _dt_str(cdate) if cdate else "",
                })
        out.append({
            "id": cl["id"],
            "name": cl["name"],
            "count": len(matched),
            "papers": matched,
        })
    return sorted(out, key=lambda x: -x["count"])


def _dt_str(ms: int) -> str:
    if not ms:
        return ""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
