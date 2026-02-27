"""
Shared stats and patterns for ICLR and author dashboards.
Paper dataclass, STOPWORDS, task/technique/topic patterns, tokenize, keyword_stats,
count_by_patterns, merge_compare, topic_stats, write_csv, dt_str, ensure_dir.
"""

from __future__ import annotations

import csv
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Sequence

# Re-export for callers that need asdict(Paper)
__all__ = [
    "Paper",
    "STOPWORDS",
    "TASK_PATTERNS",
    "TECHNIQUE_PATTERNS",
    "SPECIAL_TOPIC_PATTERNS",
    "tokenize",
    "keyword_stats",
    "count_by_patterns",
    "merge_compare",
    "topic_stats",
    "write_csv",
    "dt_str",
    "ensure_dir",
]

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is", "it", "its",
    "of", "on", "or", "that", "the", "their", "this", "to", "we", "with", "our", "can", "via", "using",
    "use", "used", "new", "towards", "toward", "based", "learning", "model", "models", "paper",
    "approach", "method", "methods", "study", "analysis", "results", "framework", "performance",
    "achieve", "achieves", "achieved", "improve", "improves", "improved", "state", "art", "sota",
    "show", "shows", "demonstrate", "demonstrates", "demonstrated", "propose", "proposes", "proposed",
    "present", "presents", "introduce", "introduces", "introducing", "novel", "effective", "efficient",
    "robust", "general", "generic", "across", "through", "within", "without", "toward", "towards",
    "where", "when", "what", "who", "whom", "whose", "why", "how", "while", "also", "thus", "therefore",
    "however", "moreover", "further", "furthermore", "overall", "finally", "first", "second", "third",
    "both", "either", "neither", "each", "every", "many", "most", "some", "such", "other", "others",
    "another", "various", "several", "same", "different", "existing", "recent", "previous", "prior",
    "current", "future", "large", "small", "high", "low", "higher", "lower", "better", "best", "worse",
    "worst", "significant", "simple", "comprehensive", "practical", "real", "world", "problem", "problems",
    "task", "tasks", "dataset", "datasets", "benchmark", "benchmarks", "experiment", "experiments",
    "experimental", "evaluation", "evaluate", "evaluated", "metric", "metrics", "setting", "settings",
    "ability", "capability", "capabilities", "challenging", "challenge", "challenges", "proposed",
    "proposing", "proposition", "architecture", "architectures", "algorithm", "algorithms", "technique",
    "techniques", "system", "systems", "module", "modules", "component", "components", "feature", "features",
    "objective", "objectives", "loss", "optimization", "optimize", "optimized", "training", "train",
    "trained", "inference", "input", "inputs", "output", "outputs", "representation", "representations",
    "space", "knowledge", "information", "data", "result", "results", "including", "include", "includes",
    "compared", "compare", "comparison", "gain", "gains", "baseline", "baselines", "achieving", "obtained",
    "obtain", "obtaines", "work", "works", "research", "empirical", "theoretical", "analyses", "finding",
    "findings", "newly", "ours", "their", "theirs", "they", "them", "themselves", "you", "your", "yours",
    "i", "me", "my", "mine", "he", "him", "his", "she", "her", "hers", "itself", "do", "does", "did",
    "done", "doing", "have", "has", "had", "having", "may", "might", "must", "should", "could", "would",
    "will", "shall", "than", "then", "there", "here", "these", "those", "over", "under", "before", "after",
    "during", "between", "among", "about", "around", "against", "because", "if", "else", "all", "any",
    "no", "not", "nor", "yes", "which", "more", "less", "least", "few", "very", "much", "above", "across",
    "again", "almost", "along", "already", "although", "always", "amongst", "amount", "anyhow", "anyone",
    "anything", "anyway", "anywhere", "back", "became", "become", "becomes", "becoming", "been", "beforehand",
    "behind", "being", "below", "beside", "besides", "beyond", "bill", "bottom", "call", "cannot", "co", "con",
    "couldnt", "cry", "de", "describe", "detail", "down", "due", "eg", "eight", "eleven", "elsewhere",
    "empty", "enough", "etc", "even", "ever", "everyone", "everything", "everywhere", "except", "fifteen",
    "fify", "fill", "find", "fire", "five", "former", "formerly", "forty", "found", "four", "front", "full",
    "get", "give", "go", "hence", "hereafter", "hereby", "herein", "hereupon", "hundred", "inc", "indeed",
    "interest", "keep", "last", "latter", "latterly", "ltd", "made", "make", "meanwhile", "mill", "move",
    "name", "namely", "never", "nevertheless", "next", "nine", "nobody", "none", "noone", "nothing", "now",
    "nowhere", "often", "once", "only", "onto", "otherwise", "part", "per", "perhaps", "please", "put",
    "rather", "re", "see", "seem", "seemed", "seeming", "seems", "serious", "side", "since", "sincere",
    "six", "sixty", "somehow", "someone", "something", "sometime", "sometimes", "somewhere", "still",
    "take", "ten", "thereafter", "thereby", "therein", "thereupon", "thick", "thin", "though", "three",
    "throughout", "thru", "top", "together", "too", "twelve", "twenty", "two", "un", "upon", "us", "well",
    "whatever", "whenever", "whereafter", "whereas", "whereby", "wherein", "whereupon", "wherever",
    "whether", "whither", "whoever", "whole", "state-of-the-art",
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
