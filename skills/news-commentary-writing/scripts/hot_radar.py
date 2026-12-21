#!/usr/bin/env python3
"""Configurable multi-source radar for Chinese news commentary candidates."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime

from commentary_config import add_config_argument, load_config_for_parser
import radar_check

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


NUMBER_HOOK_PAT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:元|块|万元|万|小时|分钟|秒|天|公里|碗|杯|次|倍|折|个)"
)
NUM_UNIT_PAT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:亿元|万元|元|块|万|千|百|个|条|名|家|位|次|岁|年|月|日|天|"
    r"小时|分钟|秒|辆|起|份|盒|杯|碗|斤|两|公里|米|%|％|点)?"
)


def _items_from_json(payload, source: dict) -> list[dict]:
    items = radar_check._deep_get(payload, source.get("items_path", ""))
    if items is None and isinstance(payload, list):
        items = payload
    if isinstance(items, dict):
        items = items.get("items") or items.get("list") or items.get("records") or []
    if not isinstance(items, list):
        return []
    fields = source.get("fields", {})
    output = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            continue
        title = radar_check.clean_text(
            radar_check._first_value(item, fields.get("title", ["title"]))
        )
        if not title:
            continue
        raw_url = radar_check._first_value(item, fields.get("url", ["url"]))
        output.append(
            {
                "source": str(source.get("name") or "JSON 来源"),
                "rank": index,
                "title": title,
                "desc": radar_check.clean_text(
                    radar_check._first_value(item, fields.get("desc", ["desc", "summary"]))
                )[:180],
                "url": raw_url,
                "is_primary": bool(source.get("is_primary", bool(raw_url))),
                "pub_time": radar_check._first_value(
                    item,
                    fields.get("pub_time", ["pub_time", "time", "date"]),
                ),
            }
        )
    return output


def _items_from_html(html: str, source: dict) -> list[dict]:
    parser = radar_check._AnchorParser()
    parser.feed(html)
    source_url = str(source.get("url") or "")
    include = [str(value) for value in source.get("link_include", []) if value]
    exclude = [str(value) for value in source.get("link_exclude", []) if value]
    title_min = int(source.get("title_min_length", 6))
    title_max = int(source.get("title_max_length", 80))
    output = []
    for link in parser.links:
        href = link["href"]
        if include and not any(marker in href for marker in include):
            continue
        if any(marker in href for marker in exclude):
            continue
        title = radar_check.clean_text(link["title_attr"] or link["text"])
        if not title or len(title) < title_min or len(title) > title_max:
            continue
        absolute_url = urllib.parse.urljoin(source_url, href)
        output.append(
            {
                "source": str(source.get("name") or "HTML 来源"),
                "rank": len(output) + 1,
                "title": title,
                "desc": "",
                "url": absolute_url,
                "is_primary": bool(source.get("is_primary", True)),
                "pub_time": "",
            }
        )
    return output


def fetch_source(source: dict) -> list[dict]:
    url = str(source.get("url") or "").strip()
    if not url:
        return []
    raw = radar_check.fetch_url(url)
    source_format = str(source.get("format") or "html").lower()
    if source_format == "json":
        return _items_from_json(json.loads(raw), source)
    return _items_from_html(raw, source)


def extract_cluster_tokens(text: str) -> set[str]:
    return {
        token.upper()
        for token in radar_check.extract_terms(text or "")
        if len(token) >= 2
    }


def cluster_items(items: list[dict]) -> list[dict]:
    clusters = []
    for item in items:
        tokens = extract_cluster_tokens(item["title"])
        best_cluster = None
        best_similarity = 0.0
        for cluster in clusters:
            intersection = tokens & cluster["core_tokens"]
            if not intersection:
                continue
            denominator = min(len(tokens), len(cluster["core_tokens"])) or 1
            similarity = len(intersection) / denominator
            if (len(intersection) >= 3 and similarity >= 0.42) or (
                len(intersection) >= 2 and similarity >= 0.55
            ):
                if similarity > best_similarity:
                    best_similarity = similarity
                    best_cluster = cluster
        if best_cluster is not None:
            best_cluster["items"].append(item)
            if item["source"] not in best_cluster["sources"]:
                best_cluster["sources"].append(item["source"])
            if item["is_primary"] and not best_cluster["primary_url"]:
                best_cluster["primary_url"] = item["url"]
            if len(item["desc"]) > len(best_cluster["desc"]):
                best_cluster["desc"] = item["desc"]
            if len(item["title"]) > len(best_cluster["title"]) and len(item["title"]) <= 52:
                best_cluster["title"] = item["title"]
        else:
            clusters.append(
                {
                    "title": item["title"],
                    "desc": item["desc"],
                    "lead_source": item["source"],
                    "sources": [item["source"]],
                    "items": [item],
                    "core_tokens": set(tokens),
                    "primary_url": item["url"] if item["is_primary"] else "",
                }
            )
    return clusters


def score_cluster(cluster: dict, config: dict):
    scoring = config.get("scoring", {})
    redlines = config.get("redlines", {})
    text = f"{cluster['title']} {cluster['desc']}"
    if any(keyword in cluster["title"] for keyword in scoring.get("noise_keywords", [])):
        return None

    source_count = len(cluster["sources"])
    best_rank = min(item["rank"] for item in cluster["items"])
    if source_count >= 3:
        reach_score = 35
    elif source_count == 2:
        reach_score = 27
    else:
        reach_score = 20 if best_rank <= 15 else 12

    friction_hits = list(
        dict.fromkeys(
            keyword
            for keyword in scoring.get("friction_keywords", [])
            if keyword in text
        )
    )
    campus_hits = list(
        dict.fromkeys(
            keyword
            for keyword in scoring.get("campus_context_keywords", [])
            if keyword in text
        )
    )
    number_hits = NUMBER_HOOK_PAT.findall(text)
    hook_score = 0
    hook_notes = []
    if friction_hits:
        hook_score += min(26, 12 + len(friction_hits) * 4)
        hook_notes.append(",".join(friction_hits[:3]))
    elif campus_hits:
        hook_score += 4
        hook_notes.append("校园背景:" + ",".join(campus_hits[:2]))
    if number_hits and friction_hits:
        hook_score += 12
        hook_notes.append(f"数字锚:{number_hits[0]}")
    elif number_hits:
        hook_score += 3
    hook_score = min(40, hook_score)

    matched_tags = [
        str(rule.get("name"))
        for rule in scoring.get("topic_rules", [])
        if any(keyword in text for keyword in rule.get("keywords", []))
    ]
    if matched_tags:
        topic_score = min(25, 14 + len(matched_tags) * 5)
    else:
        topic_score = 4

    region_hits = [
        keyword
        for keyword in redlines.get("forbidden_regions", [])
        if keyword and keyword in text
    ]
    negative_hit = any(
        keyword in text for keyword in redlines.get("negative_terms", [])
    )
    blocked_keyword = any(
        keyword in text for keyword in redlines.get("blocked_title_keywords", [])
    )
    dead_sea = any(
        keyword in text for keyword in scoring.get("dead_sea_keywords", [])
    )
    penalty = 0
    risk_tag = "强冲突候选" if hook_score >= 24 else "常规线索"
    if dead_sea:
        penalty += 32
        risk_tag = "重案或伤亡风险"
    if blocked_keyword:
        penalty += 60
        risk_tag = "配置禁用词"
    if region_hits and negative_hit:
        penalty += 60
        risk_tag = "配置属地红线"
    elif region_hits:
        penalty += 8
        hook_notes.append("属地:" + ",".join(region_hits[:2]))

    cluster["score"] = reach_score + hook_score + topic_score - penalty
    cluster["hook_tag"] = (
        f"{risk_tag}({'|'.join(hook_notes)})" if hook_notes else risk_tag
    )
    cluster["tags"] = matched_tags or ["其他"]
    cluster["is_blocked"] = penalty >= 32
    cluster["best_rank"] = best_rank
    return cluster


def build_query_keywords(title: str) -> str:
    cleaned = NUM_UNIT_PAT.sub(" ", title or "")
    chunks = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", cleaned)
    parts = []
    for chunk in chunks:
        if chunk in radar_check.STOP_TERMS:
            continue
        if len(chunk) <= 6:
            parts.append(chunk)
        else:
            parts.extend([chunk[:4], chunk[-4:]])
    unique_parts = list(
        dict.fromkeys(part for part in parts if len(part) >= 2 and part not in radar_check.STOP_TERMS)
    )
    unique_parts.sort(key=lambda word: abs(len(word) - 3))
    selected = []
    for part in unique_parts:
        if any(part in existing or existing in part for existing in selected):
            continue
        selected.append(part)
        if len(selected) >= 3:
            break
    return " ".join(selected) if selected else (title or "")[:8]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="读取配置中的公开来源，聚类并排序中文新闻评论候选"
    )
    add_config_argument(parser)
    parser.add_argument("--refresh", action="store_true", help="刷新栏目缓存")
    parser.add_argument("--top", type=int, default=30, help="进入查重的候选数")
    parser.add_argument("--live-api", action="store_true", help="启用配置中的检索接口")
    parser.add_argument("--offline", action="store_true", help="不访问网络，仅使用本地索引")
    parser.add_argument("--no-inspect", action="store_true", help="关闭已刊稿摘要抓取")
    args = parser.parse_args()

    config = load_config_for_parser(parser, args.config)
    radar_check.configure(config)
    sources = [
        source
        for source in config.get("fetch_sources", [])
        if isinstance(source, dict) and source.get("url")
    ]

    all_items = []
    source_stats = {}
    if args.offline:
        source_stats["offline"] = 0
    else:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, min(8, len(sources) or 1))
        ) as executor:
            future_map = {
                executor.submit(fetch_source, source): str(
                    source.get("name") or f"source-{index}"
                )
                for index, source in enumerate(sources, 1)
            }
            for future in concurrent.futures.as_completed(future_map):
                name = future_map[future]
                try:
                    rows = future.result()
                    all_items.extend(rows)
                    source_stats[name] = len(rows)
                except Exception as exc:
                    source_stats[name] = f"ERR:{type(exc).__name__}"

    clusters = cluster_items(all_items)
    scored = [
        scored_cluster
        for cluster in clusters
        for scored_cluster in [score_cluster(cluster, config)]
        if scored_cluster is not None
    ]
    scored.sort(key=lambda item: (-item["score"], item["best_rank"]))
    clean_pool = [cluster for cluster in scored if not cluster["is_blocked"]]
    blocked_pool = [cluster for cluster in scored if cluster["is_blocked"]][:8]
    top_candidates = clean_pool[: args.top]

    payload = radar_check.load_recent_articles(
        refresh=args.refresh and not args.offline,
        probe_editors=False,
        offline=args.offline,
    )
    articles = payload.get("articles", [])
    for index, cluster in enumerate(top_candidates):
        query = build_query_keywords(cluster["title"])
        use_api = args.live_api and index < 15 and not args.offline
        tier, count, hits, _ = radar_check.check_topic(
            query,
            articles,
            live_api=use_api,
            offline=args.offline,
        )
        cluster["query_kws"] = query
        cluster["tier"] = tier
        cluster["site_cnt"] = count
        cluster["site_hits"] = hits[:3]

    print(
        f"=== 配置热榜雷达｜抓取时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ==="
    )
    print("来源状态：" + (" | ".join(f"{key}:{value}" for key, value in source_stats.items()) or "无"))
    print(
        f"原始抓取 {len(all_items)} 条 → 聚类 {len(clusters)} 簇 → "
        f"剔除配置红线后前 {len(top_candidates)} 强查重\n"
    )
    radar_check.print_camp_panel(articles)
    print("【候选线索统一排序（传播与冲突仅供排序，未检出不加分）】")
    for index, cluster in enumerate(top_candidates, 1):
        source_text = "+".join(cluster["sources"])
        tags = "/".join(cluster["tags"][:2])
        url_note = (
            f" | 直链:{cluster['primary_url']}"
            if cluster["primary_url"]
            else " | 待核源"
        )
        print(
            f"  {index:2d}. [{cluster['score']}分 | {source_text} | "
            f"{cluster['hook_tag']} | {tags}] {cluster['title']}"
        )
        print(f"      查重词[{cluster['query_kws']}] → {cluster['tier']}")
        if cluster["desc"]:
            print(f"      线索：{cluster['desc'][:110]}{url_note}")
        else:
            print(f"      {url_note.lstrip(' | ')}")
        for _, keywords, article in cluster["site_hits"][:2]:
            date_text = (article.get("pub_time") or article.get("date") or "")[:16]
            editor = f" 编辑:{article['editor']}" if article.get("editor") else ""
            print(
                f"      └─ 本地相关：[{date_text}{editor}] 《{article.get('title', '')}》"
                f"（命中:{','.join(keywords)}）"
            )
            if not args.no_inspect and not args.offline and article.get("url"):
                digest = radar_check.fetch_article_digest(article["url"])
                if digest:
                    print(f"         ↳ {digest}")

    if blocked_pool:
        print(f"\n【配置红线自动折叠（共 {len(blocked_pool)} 题）】")
        for cluster in blocked_pool:
            print(f"   - [{cluster['hook_tag']}] {cluster['title']}")


if __name__ == "__main__":
    main()
