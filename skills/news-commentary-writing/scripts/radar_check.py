#!/usr/bin/env python3
"""Configurable commentary duplicate check, digest and local-cache workflow."""

from __future__ import annotations

import argparse
import html as htmlmod
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from html.parser import HTMLParser

from commentary_config import (
    add_config_argument,
    get_path,
    load_config,
    load_config_for_parser,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


UA = "NewsCommentarySkills/1.0 (configurable public-page checker)"
SSL_CTX = ssl.create_default_context()
CACHE_TTL_SEC = 1800

STOP_TERMS = {
    "不能", "不该", "为何", "何以", "如何", "不要", "别让", "岂能", "不是", "才是",
    "更是", "只是", "应该", "需要", "背后", "警惕", "当心", "关注", "评论", "我们",
    "他们", "自己", "一个", "一场", "一次", "一种", "这样", "这么", "还是", "没有",
    "可以", "让人", "值得", "必须", "真正", "莫让", "切莫", "到底", "究竟", "怎么",
    "什么", "为什么", "中国", "高校", "学生", "消费者", "平台", "社会", "生活", "问题",
    "现象", "治理", "边界",
}


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attributes = {key.lower(): value or "" for key, value in attrs}
        href = attributes.get("href", "").strip()
        if href:
            self._current = {
                "href": href,
                "title_attr": attributes.get("title", "").strip(),
                "text": [],
            }

    def handle_data(self, data):
        if self._current is not None:
            self._current["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._current is not None:
            self.links.append(
                {
                    "href": self._current["href"],
                    "title_attr": self._current["title_attr"],
                    "text": " ".join(self._current["text"]),
                }
            )
            self._current = None


def _deep_get(payload, dotted_path: str):
    current = payload
    for part in [item for item in str(dotted_path or "").split(".") if item]:
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _first_value(item: dict, keys: list[str]) -> str:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def clean_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value or "")
    text = htmlmod.unescape(text).replace("\u00a0", " ").replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s*20\d{2}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}(?::\d{2})?)?\s*$", "", text).strip()


ACTIVE_CONFIG = load_config()
BASE = ""
SEARCH_API = ""
SEARCH_SEEDS: list[str] = []
SOURCES: list[dict] = []
ALLOWED_HOSTS: set[str] = set()
ARTICLE_PATH_RES: list[re.Pattern] = []
ARTICLE_CONTENT_PATTERNS: list[str] = []
EXCLUDED_TITLE_KEYWORDS: list[str] = []
BOILERPLATE_MARKERS: list[str] = []
RESULT_ITEMS_PATH = "data"
RESULT_FIELDS: dict = {}
CACHE_PATH = ""
CORPUS_PATH = ""
MINIMUM_DATE = "2025-01-01"


def configure(config: dict) -> dict:
    global ACTIVE_CONFIG, BASE, SEARCH_API, SEARCH_SEEDS, SOURCES
    global ALLOWED_HOSTS, ARTICLE_PATH_RES, ARTICLE_CONTENT_PATTERNS
    global EXCLUDED_TITLE_KEYWORDS, BOILERPLATE_MARKERS
    global RESULT_ITEMS_PATH, RESULT_FIELDS, CACHE_PATH, CORPUS_PATH, MINIMUM_DATE

    ACTIVE_CONFIG = config
    site = config.get("site", {})
    BASE = str(site.get("base_url") or "").rstrip("/")
    SEARCH_API = str(site.get("search_api") or "").strip()
    SEARCH_SEEDS = [str(item) for item in site.get("search_seeds", []) if str(item).strip()]
    SOURCES = [
        item
        for item in site.get("sources", [])
        if isinstance(item, dict) and item.get("url")
    ]
    configured_hosts = [str(host).lower() for host in site.get("allowed_hosts", [])]
    base_host = urllib.parse.urlparse(BASE).hostname or ""
    ALLOWED_HOSTS = {host for host in configured_hosts if host}
    if base_host:
        ALLOWED_HOSTS.add(base_host.lower())
    ARTICLE_PATH_RES = [
        re.compile(pattern, re.I)
        for pattern in site.get("article_path_patterns", [])
        if pattern
    ]
    ARTICLE_CONTENT_PATTERNS = [
        str(pattern) for pattern in site.get("article_content_patterns", []) if pattern
    ]
    EXCLUDED_TITLE_KEYWORDS = [
        str(keyword)
        for keyword in site.get("excluded_title_keywords", [])
        if keyword
    ]
    BOILERPLATE_MARKERS = [
        str(marker) for marker in site.get("boilerplate_markers", []) if marker
    ]
    RESULT_ITEMS_PATH = str(site.get("result_items_path") or "data")
    RESULT_FIELDS = site.get("result_fields", {})
    CACHE_PATH = get_path(config, "radar_cache")
    CORPUS_PATH = get_path(config, "corpus_index")
    MINIMUM_DATE = str(
        config.get("compilation", {}).get("minimum_date", "2025-01-01")
    )
    return config


configure(ACTIVE_CONFIG)


def fetch_url(url: str, timeout: int = 10) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json,text/html,application/xhtml+xml,*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout, context=SSL_CTX) as response:
        raw = response.read()
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def _host_allowed(host: str) -> bool:
    host = (host or "").lower()
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)


def _resolve_url(raw_url: str, reference: str = "") -> str:
    return urllib.parse.urljoin(reference or (BASE + "/"), raw_url.strip())


def _is_article_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    if ALLOWED_HOSTS and not _host_allowed(parsed.hostname or ""):
        return False
    if not ARTICLE_PATH_RES:
        return bool(parsed.path and parsed.path != "/")
    return any(pattern.search(parsed.path) for pattern in ARTICLE_PATH_RES)


def _cid_from_url(url: str) -> str:
    path = urllib.parse.urlparse(url).path.rstrip("/")
    matches = re.findall(r"\d+", path)
    return matches[-1] if matches else re.sub(r"[^A-Za-z0-9_-]+", "-", path.rsplit("/", 1)[-1])[:24]


def fetch_article_editor(url: str):
    try:
        raw = fetch_url(url, timeout=8)
        editor_match = re.search(
            r"(?:责编|责任编辑|编辑)[：:]\s*([\u4e00-\u9fff]{2,4})",
            raw,
        )
        time_match = re.search(
            r"(20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})",
            raw,
        )
        return (
            editor_match.group(1).strip() if editor_match else "",
            time_match.group(1).strip() if time_match else "",
        )
    except Exception:
        return "", ""


def fetch_article_digest(url: str) -> str:
    if not url:
        return ""
    try:
        html = fetch_url(url, timeout=8)
        chunk = html
        for pattern in ARTICLE_CONTENT_PATTERNS:
            match = re.search(pattern, html, re.S | re.I)
            if match:
                chunk = match.group(1) if match.lastindex else match.group(0)
                break
        paragraphs = [
            clean_text(value)
            for value in re.findall(r"<p[^>]*>(.*?)</p>", chunk, re.S | re.I)
        ]
        paragraphs = [
            paragraph
            for paragraph in paragraphs
            if paragraph
            and not paragraph.startswith("□")
            and not any(marker in paragraph for marker in BOILERPLATE_MARKERS)
        ]
        if not paragraphs:
            return ""
        lead = paragraphs[0][:95]
        mid_points = []
        for paragraph in paragraphs[1:-1]:
            first_sentence = re.split(r"[。！？!?]", paragraph)[0].strip()
            if len(first_sentence) >= 10:
                mid_points.append(first_sentence[:45])
            if len(mid_points) >= 4:
                break
        tail = paragraphs[-1][:75] if len(paragraphs) > 1 else ""
        return f"首段:{lead}… | 已占论点:{'；'.join(mid_points)} | 尾句:{tail}"
    except Exception:
        return ""


def enrich_recent_editors(articles: list, top_n: int = 35) -> int:
    needed = [
        article
        for article in articles[:top_n]
        if article.get("url") and (not article.get("editor") or not article.get("pub_time"))
    ]
    if not needed:
        return 0
    updated = 0
    with ThreadPoolExecutor(max_workers=min(8, len(needed))) as executor:
        future_map = {
            executor.submit(fetch_article_editor, article["url"]): article
            for article in needed
        }
        for future in as_completed(future_map):
            article = future_map[future]
            editor, pub_time = future.result()
            if editor:
                article["editor"] = editor
                updated += 1
            if pub_time:
                article["pub_time"] = pub_time
                if not article.get("date"):
                    article["date"] = pub_time[:10]
    return updated


def _build_search_url(query: str, page: int) -> str:
    encoded_query = urllib.parse.quote_plus(query)
    if not SEARCH_API:
        return ""
    if "{query}" in SEARCH_API or "{page}" in SEARCH_API:
        return (
            SEARCH_API.replace("{query}", encoded_query).replace("{page}", str(page))
        )
    separator = "&" if "?" in SEARCH_API else "?"
    return f"{SEARCH_API}{separator}q={encoded_query}&page={page}"


def search_site_api_with_status(
    query: str,
    max_pages: int = 2,
    recent_days: int = 60,
):
    if not SEARCH_API:
        return [], "disabled"
    items = []
    status = "ok"
    cutoff = (
        (datetime.now() - timedelta(days=recent_days)).strftime("%Y-%m-%d")
        if recent_days > 0
        else ""
    )
    for page in range(1, max_pages + 1):
        url = _build_search_url(query, page)
        raw = None
        last_error = ""
        for _ in range(2):
            try:
                raw = fetch_url(url, timeout=10)
                break
            except urllib.error.HTTPError as exc:
                last_error = f"HTTP_{exc.code}"
                time.sleep(0.2)
            except Exception as exc:
                last_error = type(exc).__name__
                time.sleep(0.2)
        if not raw:
            status = f"err:{last_error or 'empty_response'}"
            break
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            if any(marker in raw.lower() for marker in ("captcha", "verify", "安全验证", "验证码", "<html")):
                status = "err:captcha_or_html"
            else:
                status = "err:invalid_json"
            break
        rows = _deep_get(payload, RESULT_ITEMS_PATH)
        if rows is None and isinstance(payload, dict):
            rows = payload.get("items")
        if rows is None and isinstance(payload, dict):
            rows = payload.get("results")
        if isinstance(rows, dict):
            rows = rows.get("list") or rows.get("records") or rows.get("items") or []
        if not isinstance(rows, list):
            status = "err:unexpected_payload"
            break
        if not rows:
            break
        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_url = _first_value(row, RESULT_FIELDS.get("url", ["url"]))
            if not raw_url:
                continue
            absolute_url = _resolve_url(raw_url)
            if not _is_article_url(absolute_url):
                continue
            cid = _first_value(row, RESULT_FIELDS.get("cid", ["cid", "id"])) or _cid_from_url(
                absolute_url
            )
            title = clean_text(_first_value(row, RESULT_FIELDS.get("title", ["title"])))
            if (
                not cid
                or not title
                or len(title) < 6
                or any(keyword in title for keyword in EXCLUDED_TITLE_KEYWORDS)
            ):
                continue
            published = _first_value(
                row,
                RESULT_FIELDS.get("time", ["publishTime", "pubDate"]),
            )
            date_match = re.search(r"(20\d{2}-\d{2}-\d{2})", published)
            date_value = date_match.group(1) if date_match else ""
            if cutoff and date_value and date_value < cutoff:
                continue
            channel = clean_text(
                _first_value(row, RESULT_FIELDS.get("channel", ["channelName", "source"]))
            ) or str(ACTIVE_CONFIG.get("site", {}).get("name", "站内"))
            items.append(
                {
                    "cid": cid,
                    "title": title,
                    "url": absolute_url,
                    "channel": channel,
                    "date": date_value,
                }
            )
    return items, status


def scrape_source(label: str, url: str):
    items = []
    error = None
    try:
        html = fetch_url(url)
    except urllib.error.HTTPError as exc:
        return items, f"HTTP_{exc.code}"
    except Exception as exc:
        return items, type(exc).__name__
    parser = _AnchorParser()
    parser.feed(html)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    channel = clean_text(title_match.group(1)) if title_match else label
    for link in parser.links:
        absolute_url = _resolve_url(link["href"], url)
        if not _is_article_url(absolute_url):
            continue
        title = clean_text(link["title_attr"] or link["text"])
        if not title or len(title) < 6 or len(title) > 80:
            continue
        if any(keyword in title for keyword in EXCLUDED_TITLE_KEYWORDS):
            continue
        cid = _cid_from_url(absolute_url)
        if not cid:
            continue
        items.append(
            {
                "cid": cid,
                "title": title,
                "url": absolute_url,
                "channel": channel or label,
                "date": "",
            }
        )
    return items, error


def merge_item(by_cid: dict, item: dict) -> None:
    cid = str(item["cid"])
    if cid not in by_cid:
        by_cid[cid] = dict(item, cid=cid)
        return
    current = by_cid[cid]
    if not current.get("date") and item.get("date"):
        current["date"] = item["date"]
    if len(item.get("title", "")) > len(current.get("title", "")):
        current["title"] = item["title"]
    if item.get("url") and not current.get("url"):
        current["url"] = item["url"]
    if not current.get("editor") and item.get("editor"):
        current["editor"] = item["editor"]
    if not current.get("pub_time") and item.get("pub_time"):
        current["pub_time"] = item["pub_time"]


def load_historical_corpus() -> list:
    if not os.path.exists(CORPUS_PATH):
        return []
    try:
        with open(CORPUS_PATH, "r", encoding="utf-8") as handle:
            records = json.load(handle)
        if not isinstance(records, list):
            return []
        output = []
        for record in records:
            if (
                str(record.get("date", "")) >= MINIMUM_DATE
                and record.get("cid")
                and record.get("title")
            ):
                output.append(
                    {
                        "cid": str(record["cid"]),
                        "title": record["title"],
                        "url": record.get("url", ""),
                        "channel": record.get("channel")
                        or record.get("column")
                        or "本地语料",
                        "date": record.get("date", ""),
                        "editor": record.get("editor", ""),
                    }
                )
        return output
    except Exception:
        return []


def load_recent_articles(
    refresh: bool = False,
    probe_editors: bool = True,
    offline: bool = False,
):
    old_meta = {}
    cached_payload = {}
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as handle:
                cached_payload = json.load(handle)
            for article in cached_payload.get("articles", []):
                if article.get("editor") or article.get("pub_time"):
                    old_meta[str(article.get("cid", ""))] = (
                        article.get("editor", ""),
                        article.get("pub_time", ""),
                    )
            if (
                not refresh
                and cached_payload.get("articles")
                and time.time() - cached_payload.get("fetched_ts", 0) <= CACHE_TTL_SEC
            ):
                if probe_editors and not offline:
                    updated = enrich_recent_editors(cached_payload["articles"], top_n=35)
                    if updated > 0:
                        with open(CACHE_PATH, "w", encoding="utf-8") as handle:
                            json.dump(cached_payload, handle, ensure_ascii=False, indent=2)
                            handle.write("\n")
                cached_payload["cache_fallback"] = False
                return cached_payload
        except Exception:
            cached_payload = {}

    if offline:
        articles = load_historical_corpus()
        return {
            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "fetched_ts": time.time(),
            "count": len(articles),
            "articles": articles,
            "cache_fallback": True,
            "fetch_errors": {"offline": 1},
            "channel_total": 0,
        }

    by_cid = {}
    for article in cached_payload.get("articles", []):
        if article.get("cid") and article.get("title"):
            merge_item(by_cid, article)

    errors = Counter()
    api_added = 0
    with ThreadPoolExecutor(max_workers=max(1, min(10, len(SOURCES) + 4))) as executor:
        source_futures = [
            executor.submit(scrape_source, str(source.get("name", "source")), str(source["url"]))
            for source in SOURCES
        ]
        api_futures = [
            executor.submit(search_site_api_with_status, seed, 2, 21)
            for seed in SEARCH_SEEDS
        ]
        for future in as_completed(source_futures):
            items, error = future.result()
            if error:
                errors[error] += 1
            for item in items:
                merge_item(by_cid, item)
        for future in as_completed(api_futures):
            items, status = future.result()
            if status not in ("ok", "disabled"):
                errors[f"API_{status}"] += 1
            for item in items:
                if str(item["cid"]) not in by_cid:
                    api_added += 1
                merge_item(by_cid, item)

    for cid, article in by_cid.items():
        if cid in old_meta:
            editor, pub_time = old_meta[cid]
            if editor and not article.get("editor"):
                article["editor"] = editor
            if pub_time and not article.get("pub_time"):
                article["pub_time"] = pub_time

    articles = sorted(
        by_cid.values(),
        key=lambda article: int(article["cid"]) if str(article["cid"]).isdigit() else 0,
        reverse=True,
    )
    if probe_editors and articles:
        enrich_recent_editors(articles, top_n=35)

    payload = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "fetched_ts": time.time(),
        "count": len(articles),
        "api_added": api_added,
        "articles": articles,
        "cache_fallback": not bool(articles),
        "fetch_errors": dict(errors),
        "channel_total": len(SOURCES),
    }
    if articles:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        saved = {
            key: payload[key]
            for key in ("fetched_at", "fetched_ts", "count", "articles")
        }
        with open(CACHE_PATH, "w", encoding="utf-8") as handle:
            json.dump(saved, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    return payload


def print_camp_panel(articles: list) -> None:
    by_day = defaultdict(Counter)
    for article in articles[:60]:
        editor = str(article.get("editor", "")).strip()
        date_value = str(
            article.get("pub_time", "")[:10] or article.get("date", "")
        ).strip()
        if editor and re.match(r"20\d{2}-\d{2}-\d{2}", date_value):
            by_day[date_value][editor] += 1
    recent_days = sorted(by_day.keys(), reverse=True)[:3]
    print("【近 3 日公开出稿与编辑参考（不设固定段数或投稿硬截止）】")
    if recent_days:
        trajectory = []
        for date_value in reversed(recent_days):
            weekday = datetime.strptime(date_value, "%Y-%m-%d").strftime("%a")
            editor, count = by_day[date_value].most_common(1)[0]
            trajectory.append(f"{date_value}({weekday}): {editor}{count}篇")
        print("  近 3 日记录：" + "  →  ".join(trajectory))
    today = datetime.now().strftime("%Y-%m-%d")
    if today in by_day:
        editor, count = by_day[today].most_common(1)[0]
        print(f"  ▶ 今日已记录编辑：{editor}（{count} 篇）\n")
    else:
        print("  ▶ 今日尚未检出新出稿记录\n")


def extract_terms(text: str) -> set[str]:
    terms = set()
    for quoted in re.findall(r"[“\"]([^”\"]{2,10})[”\"]", text):
        if quoted not in STOP_TERMS:
            terms.add(quoted)
    for token in re.findall(r"[A-Za-z0-9]{2,12}", text):
        terms.add(token.upper())
    for chunk in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        if len(chunk) <= 6 and chunk not in STOP_TERMS:
            terms.add(chunk)
        if len(chunk) >= 3:
            for width in (2, 3):
                for index in range(len(chunk) - width + 1):
                    term = chunk[index : index + width]
                    if term not in STOP_TERMS:
                        terms.add(term)
    return terms


def _distinct_overlap(overlap_sorted: list) -> list:
    chosen = []
    for term in overlap_sorted:
        if any(term in existing for existing in chosen):
            continue
        chosen.append(term)
    return chosen


def check_topic(
    query: str,
    articles: list,
    recent_limit: int = 1000,
    live_api: bool = True,
    offline: bool = False,
):
    by_cid = {}
    for article in load_historical_corpus():
        by_cid[str(article["cid"])] = article
    for article in articles[: max(recent_limit, len(articles))]:
        merge_item(by_cid, article)

    api_added = 0
    api_errors = []
    raw_keywords = [
        word.strip()
        for word in re.split(r"[\s,，、/|]+", query.strip())
        if len(word.strip()) >= 2
    ]
    if live_api and not offline and SEARCH_API:
        for api_query in dict.fromkeys([query.strip()] + raw_keywords[:3]):
            if not api_query:
                continue
            items, status = search_site_api_with_status(
                api_query,
                max_pages=1,
                recent_days=60,
            )
            if status != "ok":
                api_errors.append(status)
            for item in items:
                if str(item["cid"]) not in by_cid:
                    api_added += 1
                merge_item(by_cid, item)

    pool = sorted(
        by_cid.values(),
        key=lambda article: int(article["cid"])
        if str(article["cid"]).isdigit()
        else 0,
        reverse=True,
    )
    if not raw_keywords:
        raw_keywords = [query.strip()]
    keyword_term_groups = [extract_terms(keyword) for keyword in raw_keywords]
    query_terms = extract_terms(query)

    hits = []
    for article in pool:
        title = str(article.get("title", ""))
        title_upper = title.upper()
        matched_keywords = [
            keyword for keyword in raw_keywords if keyword.upper() in title_upper
        ]
        if len(raw_keywords) >= 2 and len(matched_keywords) >= 2:
            hits.append((len(matched_keywords) + 2.0, matched_keywords, article))
            continue
        if len(raw_keywords) == 1 and matched_keywords:
            hits.append((2.0, matched_keywords, article))
            continue
        title_terms = extract_terms(title)
        matched_groups = sum(
            1
            for group in keyword_term_groups
            if group and (group & title_terms)
        )
        overlap = _distinct_overlap(
            sorted(query_terms & title_terms, key=len, reverse=True)
        )
        if matched_keywords:
            if matched_groups >= 2 or len(overlap) >= 2:
                hits.append(
                    (
                        1.6 + len(overlap) * 0.2,
                        list(dict.fromkeys(matched_keywords + overlap[:2])),
                        article,
                    )
                )
            else:
                hits.append((1.2, matched_keywords, article))
            continue
        if len(raw_keywords) >= 2 and matched_groups >= 2 and len(overlap) >= 2:
            hits.append((1.0 + len(overlap) * 0.3, overlap[:3], article))
            continue
        if len(overlap) >= 2 or any(len(term) >= 3 for term in overlap):
            hits.append((len(overlap) * 0.6, overlap[:3], article))

    hits.sort(
        key=lambda hit: (
            -hit[0],
            -(int(hit[2]["cid"]) if str(hit[2]["cid"]).isdigit() else 0),
        )
    )
    count = len(hits)
    today = datetime.now()
    old_hits = []
    recent_hits = []
    for hit in hits:
        date_text = str(hit[2].get("pub_time") or hit[2].get("date") or "")[:10]
        try:
            age_days = (today - datetime.strptime(date_text, "%Y-%m-%d")).days
        except Exception:
            age_days = 0
        if age_days >= 4:
            old_hits.append(hit)
        else:
            recent_hits.append(hit)

    api_note = (
        "" if not api_errors else f"｜⚠️配置检索接口不可用({api_errors[0]})，仅本地库覆盖"
    )
    if count == 0:
        tier = f"⚪ 本地未检出同题（覆盖情况未知{api_note}）"
    elif old_hits and not recent_hits:
        tier = (
            f"🕒 历史已发 {len(old_hits)} 篇（最近 {old_hits[0][2].get('date', '')}"
            f"｜核对新进展或独立新事件{api_note}）"
        )
    elif len(recent_hits) == 1:
        tier = f"📌 近 3 日已有 1 篇（阅读全文，判断是否仍有独立切口{api_note}）"
    else:
        tier = f"📌 近 3 日已有 {len(recent_hits)} 篇（核对剩余争点与报道新进展{api_note}）"
    return tier, count, hits, api_added


def print_digest(payload: dict, top_n: int = 20, show_camp: bool = True) -> None:
    articles = payload["articles"]
    historical_count = len(load_historical_corpus())
    print(
        f"=== 通用评论查重与公开出稿参考｜时间：{payload['fetched_at']}｜"
        f"本地池：{len(articles)} 篇 + 历史库 {historical_count} 篇 ===\n"
    )
    if show_camp:
        print_camp_panel(articles)
    print(f"【最新公开文章前 {min(top_n, len(articles))} 篇快照】")
    for index, article in enumerate(articles[:top_n], 1):
        date_text = (article.get("pub_time") or article.get("date") or "最新")[:16]
        editor = f" | 编辑:{article['editor']}" if article.get("editor") else ""
        channel = article.get("channel", "")
        print(
            f"  {index:2d}. [{date_text}{editor} | {channel}] 《{article['title']}》"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="中文新闻评论配置化查重、论点摘要与公开出稿参考"
    )
    add_config_argument(parser)
    parser.add_argument("--digest", action="store_true", help="输出公开文章快照")
    parser.add_argument("--camp-only", action="store_true", help="仅输出近 3 日编辑参考")
    parser.add_argument("--no-editors", action="store_true", help="关闭实时编辑信息探测")
    parser.add_argument("--check", nargs="+", help="批量检查候选选题关键词")
    parser.add_argument("--no-inspect", action="store_true", help="关闭已刊稿摘要抓取")
    parser.add_argument("--refresh", action="store_true", help="强制刷新配置中的来源")
    parser.add_argument("--no-api", action="store_true", help="关闭配置中的检索接口")
    parser.add_argument("--offline", action="store_true", help="仅使用本地索引与缓存")
    parser.add_argument("--limit", type=int, default=1000, help="本地缓存比对篇数")
    args = parser.parse_args()

    config = load_config_for_parser(parser, args.config)
    configure(config)
    probe_editors = (
        not args.no_editors
        and not args.offline
        and (args.digest or args.camp_only or not args.check)
    )
    payload = load_recent_articles(
        refresh=args.refresh and not args.offline,
        probe_editors=probe_editors,
        offline=args.offline,
    )

    if args.camp_only:
        print_camp_panel(payload["articles"])
        return
    if args.digest or not args.check:
        print_digest(payload, show_camp=not args.no_editors)
    if args.check:
        historical_count = len(load_historical_corpus())
        api_label = (
            "离线模式"
            if args.offline or args.no_api
            else "配置检索接口"
        )
        print(
            f"\n=== 候选选题穿透查重（实时池 {len(payload['articles'])} 篇 + "
            f"历史库 {historical_count} 篇 + {api_label}）==="
        )
        for query in args.check:
            tier, _, hits, api_extra = check_topic(
                query,
                payload["articles"],
                args.limit,
                live_api=not args.no_api,
                offline=args.offline,
            )
            print(f"\n选题【{query}】→ {tier}（接口新增 {api_extra} 篇）")
            for index, (_, keywords, article) in enumerate(hits[:4]):
                date_text = (article.get("pub_time") or article.get("date") or "最新")[:16]
                editor = (
                    f" | 编辑:{article['editor']}" if article.get("editor") else ""
                )
                print(
                    f"   - [{date_text}{editor}] 《{article['title']}》"
                    f"（命中:{','.join(keywords)} | {article.get('url', '')}）"
                )
                if not args.no_inspect and not args.offline and index < 2 and article.get("url"):
                    digest = fetch_article_digest(article["url"])
                    if digest:
                        print(f"     └─ 【已刊论点摘要】{digest}")


if __name__ == "__main__":
    main()
