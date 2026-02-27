"""
Fetch and parse Google Scholar profile page to extract publication list.
No official API; parses HTML. Use sparingly to avoid rate limits.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Tuple
from urllib.parse import urljoin, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
    from requests.exceptions import HTTPError, RequestException
except ImportError as e:
    raise ImportError("author dashboard requires: pip install requests beautifulsoup4") from e

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
REQUEST_DELAY_SEC = 1.5
SCHOLAR_BASE = "https://scholar.google.com"

# Author position labels for dashboard
POSITION_FIRST = "first"
POSITION_SECOND = "second"
POSITION_LAST = "last"
POSITION_OTHER = "other"


@dataclass
class ScholarPaper:
    """Single paper from Scholar with author position and citation count."""
    paper_id: str
    forum: str
    title: str
    abstract: str
    venue: str
    decision: str
    cdate: int
    openreview_url: str
    accepted: bool
    authors: str
    citations: int
    author_position: str  # first | second | last | other
    year: int  # publication year for trend


def _year_to_cdate(year: int) -> int:
    """Convert year to milliseconds since epoch (Jan 1 UTC)."""
    if not year or year < 1900 or year > 2100:
        return 0
    dt = datetime(year, 1, 1, tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _normalize_name(s: str) -> str:
    """Lowercase and collapse whitespace for matching."""
    return re.sub(r"\s+", " ", (s or "").lower().strip())


def _profile_name_variants(profile_name: str) -> List[str]:
    """
    Return normalized forms to try when matching: e.g. "Angus Du" -> ["angus du", "du angus"].
    Handles "Angus Du" (profile) vs "Du Angus" (paper list) and vice versa.
    """
    norm = _normalize_name(profile_name)
    if not norm:
        return []
    parts = [p for p in norm.split() if p]
    if not parts:
        return [norm]
    variants = [norm]
    if len(parts) >= 2:
        reversed_order = " ".join(reversed(parts))
        if reversed_order != norm:
            variants.append(reversed_order)
    return variants


def _parse_profile_name(soup: BeautifulSoup) -> str:
    """Extract profile owner name from page: #gsc_prf_in or <title> 'XXX - Google Scholar'."""
    name_el = soup.find("div", id="gsc_prf_in")
    if name_el:
        raw = (name_el.get_text() or "").strip()
        if raw:
            return raw
    title_el = soup.find("title")
    if title_el:
        raw = (title_el.get_text() or "").strip()
        m = re.match(r"^(.+?)\s*[-–—]\s*Google Scholar", raw, re.I)
        if m:
            return m.group(1).strip()
    return ""


def _compute_author_position(profile_name: str, authors_str: str) -> str:
    """
    Determine position of profile owner in author list: first, second, last, other.
    Splits by comma or ' and ', then matches profile_name (normalized) to find index.
    Supports name order variants: e.g. profile "Angus Du" matches paper author "Du Angus".
    """
    if not (profile_name and authors_str):
        return POSITION_OTHER
    variants = _profile_name_variants(profile_name)
    if not variants:
        return POSITION_OTHER
    # Split: "A, B, C" or "A and B and C"
    parts = re.split(r",\s*|\s+and\s+", authors_str)
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return POSITION_OTHER
    idx = -1
    for i, author in enumerate(parts):
        anorm = _normalize_name(author)
        if not anorm:
            continue
        for profile_norm in variants:
            if profile_norm in anorm or anorm in profile_norm:
                idx = i
                break
            if profile_norm.split() and anorm.split():
                if profile_norm.split()[-1] == anorm.split()[-1]:
                    idx = i
                    break
        if idx >= 0:
            break
    if idx < 0:
        return POSITION_OTHER
    n = len(parts)
    if idx == 0:
        return POSITION_FIRST
    if idx == 1:
        return POSITION_SECOND
    if n > 1 and idx == n - 1:
        return POSITION_LAST
    return POSITION_OTHER


def _fetch_html(url: str, timeout: int = 25) -> str:
    parsed = urlparse(url)
    if parsed.netloc and "google.com" not in parsed.netloc:
        raise ValueError("Only scholar.google.com URLs are supported")
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.text
    except HTTPError as e:
        print(f"[scholar_fetch] HTTP error: {e.response.status_code} for {url}", flush=True)
        raise
    except RequestException as e:
        print(f"[scholar_fetch] Request failed: {e}", flush=True)
        raise


def _parse_page(html: str, base_url: str) -> List[dict]:
    """Parse one page of publications; return list of raw dicts (title, authors, venue, year, link, snippet, citations)."""
    soup = BeautifulSoup(html, "html.parser")
    out: List[dict] = []

    table = soup.find("table", id="gsc_a_t")
    if not table:
        table = soup.find("table", class_=lambda c: c and "gsc_a" in str(c))
    if not table:
        return out

    rows = table.find_all("tr", class_=lambda c: c and "gsc_a_tr" in str(c)) if table else []
    if not rows:
        rows = table.find_all("tr") if table else []
    for tr in rows:
        title_cell = tr.find("td", class_=lambda c: c and "gsc_a_t" in str(c))
        if not title_cell:
            first_td = tr.find("td")
            if first_td:
                title_cell = first_td
        if not title_cell:
            continue
        a = title_cell.find("a")
        if not a:
            continue
        title = (a.get_text() or "").strip()
        if not title or len(title) < 3:
            continue
        href = a.get("href") or ""
        if href and not href.startswith("http"):
            href = urljoin(SCHOLAR_BASE, href)

        year = 0
        second_cell = tr.find("td", class_=lambda c: c and "gsc_a_y" in str(c))
        if second_cell:
            ytext = (second_cell.get_text() or "").strip()
            if ytext.isdigit() and len(ytext) == 4:
                year = int(ytext)
        if not year:
            for td in tr.find_all("td"):
                t = (td.get_text() or "").strip()
                if t.isdigit() and len(t) == 4 and 1900 <= int(t) <= 2100:
                    year = int(t)
                    break

        authors = ""
        venue = ""
        gray_divs = tr.find_all("div", class_=lambda c: c and "gs_gray" in str(c))
        if len(gray_divs) >= 2:
            authors = (gray_divs[0].get_text() or "").strip()
            venue = (gray_divs[1].get_text() or "").strip()
        elif gray_divs:
            venue = (gray_divs[0].get_text() or "").strip()

        snippet = ""
        abs_div = tr.find("div", class_=lambda c: c and "gs_rs" in str(c))
        if abs_div:
            snippet = (abs_div.get_text() or "").strip()

        citations = 0
        cited_link = tr.find("a", class_=lambda c: c and "gsc_a_ac" in str(c))
        if cited_link:
            text = (cited_link.get_text() or "").strip()
            m = re.search(r"(\d+)", text.replace(",", ""))
            if m:
                citations = int(m.group(1))
        if not citations:
            for link in tr.find_all("a", href=True):
                t = (link.get_text() or "").strip()
                if "cited by" in t.lower() or "引用" in t:
                    m = re.search(r"(\d+)", t.replace(",", ""))
                    if m:
                        citations = int(m.group(1))
                        break

        out.append({
            "title": title,
            "authors": authors,
            "venue": venue,
            "year": year,
            "link": href or "",
            "snippet": snippet,
            "citations": citations,
        })
    return out


def _next_page_url(soup: BeautifulSoup, current_url: str) -> str | None:
    btn = soup.find("button", id="gsc_bpf_next")
    if not btn or btn.get("disabled"):
        return None
    parsed = urlparse(current_url)
    q = parsed.query
    match = re.search(r"cstart=(\d+)", q)
    if match:
        start = int(match.group(1)) + 100
    else:
        start = 100
    if "cstart=" in q:
        new_q = re.sub(r"cstart=\d+", f"cstart={start}", q)
    else:
        new_q = f"{q}&cstart={start}&pagesize=100" if q else f"cstart={start}&pagesize=100"
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{new_q}"


def _ensure_pagesize_100(url: str) -> str:
    """Ensure the initial profile URL requests 100 entries per page.

    Google Scholar 默认每页 20 条；如果不加 pagesize 参数，只会拿到 20 条。
    这里在首次请求时强制加上 pagesize=100，后续分页逻辑使用 cstart 步长 100。
    """
    parsed = urlparse(url)
    if "pagesize=" in parsed.query:
        return url
    if parsed.query:
        new_q = parsed.query + "&pagesize=100"
    else:
        new_q = "pagesize=100"
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{new_q}"


def fetch_papers_from_scholar_url(
    url: str,
    limit: int | None = None,
    delay_sec: float = REQUEST_DELAY_SEC,
) -> Tuple[str, List[ScholarPaper]]:
    """
    Fetch all publications from a Google Scholar profile URL.
    Returns (profile_name, list of ScholarPaper with authors, citations, author_position).
    """
    profile_name = ""
    all_raw: List[dict] = []
    # 确保第一页就是 pagesize=100，而不是默认的 20 条
    page_url = _ensure_pagesize_100(url)
    page_index = 0
    try:
        while page_url:
            time.sleep(delay_sec)
            html = _fetch_html(page_url)
            soup = BeautifulSoup(html, "html.parser")
            if page_index == 0:
                profile_name = _parse_profile_name(soup)
            batch = _parse_page(html, page_url)
            if not batch and page_index == 0:
                break
            all_raw.extend(batch)
            if limit and len(all_raw) >= limit:
                all_raw = all_raw[:limit]
                break
            page_url = _next_page_url(soup, page_url)
            page_index += 1
            if not batch:
                break
    except (HTTPError, RequestException, ValueError):
        pass
    except Exception as e:
        print(f"[scholar_fetch] Parse/fetch error: {e}", flush=True)

    papers: List[ScholarPaper] = []
    seen_titles: set[str] = set()
    for i, r in enumerate(all_raw):
        title = (r.get("title") or "").strip()
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)
        venue = (r.get("venue") or "").strip()
        year = int(r.get("year") or 0)
        link = (r.get("link") or "").strip()
        snippet = (r.get("snippet") or "").strip()
        authors = (r.get("authors") or "").strip()
        citations = int(r.get("citations") or 0)
        paper_id = str(i) if not link else str(abs(hash(link)) % (2**32))
        cdate = _year_to_cdate(year) if year else 0
        position = _compute_author_position(profile_name, authors)
        papers.append(
            ScholarPaper(
                paper_id=paper_id,
                forum="",
                title=title,
                abstract=snippet,
                venue=venue,
                decision="",
                cdate=cdate,
                openreview_url=link or f"#{paper_id}",
                accepted=False,
                authors=authors,
                citations=citations,
                author_position=position,
                year=year,
            )
        )
    return (profile_name, papers)
