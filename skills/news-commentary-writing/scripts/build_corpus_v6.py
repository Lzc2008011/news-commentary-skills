#!/usr/bin/env python3
"""Incrementally compile a neutral V6 commentary index from local authorized data."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import html as htmlmod
import json
import math
import os
import re
import ssl
import sys
import urllib.request
from collections import Counter

from commentary_config import (
    add_config_argument,
    get_path,
    load_config_for_parser,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


UA = "NewsCommentarySkills/1.0 (offline-first local corpus compiler)"
SSL_CTX = ssl.create_default_context()
LAW_PAT = re.compile(r"《[^》]*(?:法|法典|条例|办法|规则|规定|规范|意见|标准|目录)[^》]*》")
APPEAL_PAT = re.compile(r"才是|守住|让|才能|唯有|期待|希望|根基|长久|道路|底线|需要|应当")


def classify_topic(title: str, body_head: str, config: dict) -> str:
    text = f"{title} {body_head[:160]}"
    for rule in config.get("scoring", {}).get("topic_rules", []):
        if any(keyword in text for keyword in rule.get("keywords", [])):
            return str(rule.get("name") or "其他")
    return "其他"


def clean_html_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value or "")
    text = htmlmod.unescape(text).replace("\u00a0", " ").replace("\u3000", " ")
    return re.sub(r"\s+", " ", text).strip()


def resolve_record_path(raw_path: str, config: dict) -> str:
    if not raw_path:
        return ""
    if os.path.isabs(raw_path):
        return os.path.normpath(raw_path)
    return os.path.normpath(os.path.join(config.get("_base_dir", ""), raw_path))


def parse_md_with_frontmatter(file_path: str):
    if not file_path or not os.path.exists(file_path):
        return {}, []
    with open(file_path, "r", encoding="utf-8", errors="ignore") as handle:
        raw = handle.read().strip()
    metadata = {}
    body_raw = raw
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip().strip("\"'")
            body_raw = parts[2].strip()
    paragraphs = [part.strip() for part in re.split(r"\n+", body_raw) if part.strip()]
    cleaned = []
    for paragraph in paragraphs:
        if paragraph.startswith("#") or paragraph.startswith("□"):
            continue
        if re.match(
            r"^(?:来源|作者|链接|原报道|编辑|本文链接|本文系)[：:]?",
            paragraph,
        ):
            continue
        cleaned.append(paragraph)
    return metadata, cleaned


def compute_metrics(paragraphs: list[str], title: str) -> dict:
    body = "".join(paragraphs)
    char_count = len(re.sub(r"\s+", "", body))
    paragraph_lengths = [len(re.sub(r"\s+", "", para)) for para in paragraphs]
    paragraph_count = len(paragraphs)
    paragraph_mean = round(char_count / max(1, paragraph_count), 1)
    paragraph_std = math.sqrt(
        sum((value - paragraph_mean) ** 2 for value in paragraph_lengths)
        / max(1, paragraph_count)
    )
    paragraph_cv = round(paragraph_std / max(1.0, paragraph_mean), 2)
    sentences = [
        sentence.strip()
        for sentence in re.split(r"[。！？!?]+", body)
        if len(sentence.strip()) >= 3
    ]
    sentence_mean = round(
        sum(len(sentence) for sentence in sentences) / max(1, len(sentences)),
        1,
    )
    middle = paragraph_lengths[1:-1] if paragraph_count > 2 else paragraph_lengths
    short_bridge_pct = round(
        sum(1 for value in middle if value <= 55) / max(1, len(middle)) * 100,
        1,
    )
    laws = LAW_PAT.findall(body)
    last_paragraph = paragraphs[-1] if paragraphs else ""
    if "？" in last_paragraph or "?" in last_paragraph:
        tail_type = "question"
    elif APPEAL_PAT.search(last_paragraph):
        tail_type = "appeal"
    else:
        tail_type = "statement"
    quoted = re.findall(r"[“\"]([^”\"]{2,12})[”\"]", title)
    return {
        "title_len": len(title),
        "char_count": char_count,
        "para_count": paragraph_count,
        "p1_len": paragraph_lengths[0] if paragraph_lengths else 0,
        "end_len": paragraph_lengths[-1] if paragraph_lengths else 0,
        "p_mean": paragraph_mean,
        "p_cv": paragraph_cv,
        "sent_mean": sentence_mean,
        "short_bridge_pct": short_bridge_pct,
        "has_law": bool(laws),
        "legal_cnt": len(laws),
        "tail_type": tail_type,
        "quoted_terms": quoted,
    }


def fetch_article(item: dict, config: dict):
    cid = str(item.get("cid", "")).strip()
    url = str(item.get("url") or "").strip()
    if not cid or not url:
        return None
    live_dir = get_path(config, "live_dir")
    os.makedirs(live_dir, exist_ok=True)
    destination = os.path.join(live_dir, f"LIVE_{cid}.md")
    if os.path.exists(destination):
        return destination
    try:
        request = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(request, timeout=12, context=SSL_CTX) as response:
            raw = response.read()
        html = raw.decode("utf-8", errors="ignore")
        chunk = html
        for pattern in config["site"].get("article_content_patterns", []):
            match = re.search(pattern, html, re.S | re.I)
            if match:
                chunk = match.group(1) if match.lastindex else match.group(0)
                break
        html_paragraphs = [
            clean_html_text(value)
            for value in re.findall(r"<p[^>]*>(.*?)</p>", chunk, re.S | re.I)
        ]
        markers = config["site"].get("boilerplate_markers", [])
        author, unit = "", ""
        body_paragraphs = []
        for paragraph in html_paragraphs:
            if not paragraph:
                continue
            if paragraph.startswith("□") and len(paragraph) < 40:
                author_match = re.match(
                    r"^□\s*([^\s（(]+)(?:[（(]([^）)]+)[）)])?",
                    paragraph,
                )
                if author_match:
                    author = author_match.group(1).strip()
                    unit = (author_match.group(2) or "").strip()
                continue
            if any(marker in paragraph for marker in markers):
                continue
            if re.match(r"^(?:来源|编辑|作者|责编|原标题)[：:]", paragraph) and len(paragraph) < 45:
                continue
            body_paragraphs.append(paragraph)
        if len(body_paragraphs) < 4:
            return None
        editor_match = re.search(
            r"(?:责编|责任编辑|编辑)[：:]\s*([\u4e00-\u9fff]{2,4})",
            html,
        )
        time_match = re.search(
            r"(20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})",
            html,
        )
        editor = str(item.get("editor") or (editor_match.group(1) if editor_match else ""))
        pub_time = str(
            item.get("pub_time")
            or (time_match.group(1) if time_match else item.get("date", ""))
        )
        date_value = pub_time[:10] if len(pub_time) >= 10 else str(item.get("date", ""))
        channel = str(item.get("channel") or config["site"].get("name", "示例评论栏目"))
        title = str(item.get("title") or "").replace('"', '\\"')
        markdown = (
            "---\n"
            f'title: "{title}"\n'
            f"date: {date_value}\n"
            f"pub_time: {pub_time}\n"
            f"channel: {channel}\n"
            f"author: {author}\n"
            f"unit: {unit}\n"
            f"editor: {editor}\n"
            f"cid: {cid}\n"
            f"url: {url}\n"
            "---\n\n"
            + "\n\n".join(body_paragraphs)
            + "\n"
        )
        with open(destination, "w", encoding="utf-8") as handle:
            handle.write(markdown)
        return destination
    except Exception:
        return None


def load_json_list(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload if isinstance(payload, list) else []


def load_json_object(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload if isinstance(payload, dict) else {}


def load_deep_anatomy(path: str) -> dict:
    mapping = {}
    if not os.path.exists(path):
        return mapping
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, dict) and item.get("cid"):
                mapping[str(item["cid"])] = item
    return mapping


def build(config: dict, fetch: bool = False) -> dict:
    compilation = config.get("compilation", {})
    minimum_date = str(compilation.get("minimum_date", "2025-01-01"))
    min_chars = int(compilation.get("min_chars", 550))
    max_chars = int(compilation.get("max_chars_v6", 2050))
    fetch_since = str(compilation.get("fetch_since", minimum_date))
    fetch_limit = int(compilation.get("fetch_limit", 25))
    max_workers = max(1, int(compilation.get("max_workers", 6)))

    v5_records = load_json_list(get_path(config, "v5_active"))
    legacy_records = load_json_list(get_path(config, "v5_legacy"))
    radar_cache = load_json_object(get_path(config, "radar_cache"))
    deep_anatomy = load_deep_anatomy(get_path(config, "deep_anatomy"))
    site = config.get("site", {})
    excluded_title_keywords = site.get("excluded_title_keywords", [])
    priority_channel_keywords = site.get("priority_channel_keywords", [])
    priority_author_keywords = site.get("priority_author_keywords", [])

    by_cid = {
        str(record.get("cid")): dict(record)
        for record in v5_records
        if record.get("cid")
    }

    rescued = 0
    for record in legacy_records:
        if (
            record.get("archive_reason") == "MISSING_EDITOR_METADATA"
            and str(record.get("date", "")) >= minimum_date
            and not any(
                keyword in str(record.get("title", ""))
                for keyword in excluded_title_keywords
            )
        ):
            path = resolve_record_path(str(record.get("file_path", "")), config)
            cid = str(record.get("cid", ""))
            if cid and path and os.path.exists(path) and cid not in by_cid:
                restored = dict(record)
                restored.pop("archive_reason", None)
                restored["editor_camp"] = config.get("editor_camps", {}).get(
                    "default_camp",
                    "balanced",
                )
                by_cid[cid] = restored
                rescued += 1

    fetched_new = 0
    cache_articles = radar_cache.get("articles", []) if isinstance(radar_cache, dict) else []
    if fetch:
        candidates = []
        for article in cache_articles:
            if not isinstance(article, dict):
                continue
            cid = str(article.get("cid", ""))
            article_date = str(
                article.get("pub_time") or article.get("date") or ""
            )[:10]
            if (
                not cid
                or cid in by_cid
                or article_date < fetch_since
                or any(
                    keyword in str(article.get("title", ""))
                    for keyword in excluded_title_keywords
                )
            ):
                continue
            candidates.append(article)
        candidates = candidates[:fetch_limit]
        if candidates:
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(fetch_article, article, config): article
                    for article in candidates
                }
                for future in concurrent.futures.as_completed(futures):
                    article = futures[future]
                    file_path = future.result()
                    if not file_path:
                        continue
                    cid = str(article["cid"])
                    by_cid[cid] = {
                        "id": article.get("id") or f"LIVE-{cid}",
                        "cid": cid,
                        "title": article.get("title", ""),
                        "date": str(
                            article.get("pub_time") or article.get("date") or ""
                        )[:10],
                        "pub_time": article.get("pub_time") or article.get("date", ""),
                        "editor": article.get("editor", ""),
                        "column": article.get("channel", site.get("name", "")),
                        "channel": article.get("channel", site.get("name", "")),
                        "source_tier": "RECENT",
                        "is_author_published": False,
                        "url": article.get("url", ""),
                        "file_path": file_path,
                    }
                    fetched_new += 1

    author_dir = get_path(config, "author_corpus_dir")
    author_merged = 0
    if os.path.isdir(author_dir):
        for filename in sorted(os.listdir(author_dir)):
            if not filename.endswith(".md"):
                continue
            file_path = os.path.join(author_dir, filename)
            metadata, paragraphs = parse_md_with_frontmatter(file_path)
            if not paragraphs:
                continue
            cid = str(metadata.get("cid") or os.path.splitext(filename)[0]).strip()
            if not cid:
                continue
            previous = dict(by_cid.get(cid, {}))
            previous.update(
                {
                    "id": metadata.get("id") or previous.get("id") or f"AUTHOR-{cid}",
                    "cid": cid,
                    "title": metadata.get("title") or previous.get("title", ""),
                    "date": metadata.get("date") or previous.get("date", ""),
                    "pub_time": metadata.get("pub_time")
                    or previous.get("pub_time")
                    or metadata.get("date", ""),
                    "editor": metadata.get("editor") or previous.get("editor", ""),
                    "column": metadata.get("channel")
                    or previous.get("column")
                    or previous.get("channel", ""),
                    "channel": metadata.get("channel")
                    or previous.get("channel")
                    or previous.get("column", ""),
                    "author": metadata.get("author") or previous.get("author", ""),
                    "author_unit": metadata.get("unit")
                    or previous.get("author_unit", ""),
                    "source_tier": "AUTHOR_PUBLISHED",
                    "is_author_published": True,
                    "url": metadata.get("url") or previous.get("url", ""),
                    "file_path": file_path,
                }
            )
            by_cid[cid] = previous
            author_merged += 1

    active_records = []
    active_cids = set()
    for cid, record in by_cid.items():
        file_path = resolve_record_path(str(record.get("file_path", "")), config)
        metadata, paragraphs = parse_md_with_frontmatter(file_path)
        if not paragraphs:
            continue
        title = re.sub(
            r"^\d+\s+",
            "",
            str(record.get("title") or metadata.get("title") or ""),
        ).strip()
        if any(keyword in title for keyword in excluded_title_keywords):
            continue
        metrics = compute_metrics(paragraphs, title)
        is_author = bool(record.get("is_author_published", False))
        if not is_author and (
            metrics["char_count"] < min_chars or metrics["char_count"] > max_chars
        ):
            continue
        channel = str(
            record.get("channel")
            or record.get("column")
            or metadata.get("channel")
            or site.get("name", "示例评论栏目")
        )
        if channel in ("None", "null"):
            channel = str(site.get("name", "示例评论栏目"))
        editor = str(record.get("editor") or metadata.get("editor") or "")
        author = str(record.get("author") or metadata.get("author") or "")
        author_unit = str(
            record.get("author_unit") or metadata.get("unit") or ""
        )
        date_value = str(record.get("date") or metadata.get("date") or "")
        if not date_value or date_value < minimum_date:
            continue
        is_priority = bool(
            is_author
            or any(keyword in channel for keyword in priority_channel_keywords)
            or any(keyword in author_unit for keyword in priority_author_keywords)
        )
        topic = classify_topic(
            title,
            paragraphs[0] if paragraphs else "",
            config,
        )
        anatomy = deep_anatomy.get(cid, {})
        active_records.append(
            {
                "id": record.get("id") or f"LOCAL-{cid}",
                "cid": cid,
                "title": title,
                "date": date_value,
                "pub_time": record.get("pub_time")
                or metadata.get("pub_time")
                or date_value,
                "editor": editor,
                "channel": channel,
                "column": channel,
                "is_priority_track": is_priority,
                "author": author,
                "author_unit": author_unit,
                "topic": topic,
                "topic_tags": list(
                    dict.fromkeys(
                        [topic] + list(record.get("topic_tags") or [])
                    )
                ),
                "is_author_published": is_author,
                "source_tier": "AUTHOR_PUBLISHED"
                if is_author
                else record.get("source_tier", "LOCAL"),
                "url": record.get("url") or metadata.get("url") or "",
                "file_path": file_path,
                **metrics,
                "p1_text": paragraphs[0][:130] if paragraphs else "",
                "last_text": paragraphs[-1][:130] if paragraphs else "",
                "pass_secret": anatomy.get("pass_secret", ""),
                "skeleton_pattern": anatomy.get("skeleton_pattern", ""),
                "referenced_other_news": bool(
                    anatomy.get("referenced_other_news", False)
                ),
                "other_news_detail": anatomy.get("other_news_detail", ""),
            }
        )
        active_cids.add(cid)

    active_records.sort(
        key=lambda item: (
            item["date"],
            int(item["cid"]) if str(item["cid"]).isdigit() else 0,
        ),
        reverse=True,
    )
    output_index = get_path(config, "corpus_index")
    os.makedirs(os.path.dirname(output_index), exist_ok=True)
    with open(output_index, "w", encoding="utf-8") as handle:
        json.dump(active_records, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    ledger_by_cid = {}
    for cid, record in by_cid.items():
        title = re.sub(r"^\d+\s+", "", str(record.get("title") or "")).strip()
        if not title or any(keyword in title for keyword in excluded_title_keywords):
            continue
        ledger_by_cid[str(cid)] = {
            "cid": str(cid),
            "title": title,
            "date": str(record.get("date") or record.get("pub_time") or "")[:10],
            "pub_time": record.get("pub_time") or record.get("date") or "",
            "channel": record.get("channel")
            or record.get("column")
            or site.get("name", ""),
            "editor": record.get("editor") or "",
            "url": record.get("url") or "",
            "is_author_published": bool(record.get("is_author_published", False)),
            "in_structure_corpus": str(cid) in active_cids,
        }
    for article in cache_articles:
        if not isinstance(article, dict):
            continue
        cid = str(article.get("cid", "")).strip()
        title = str(article.get("title") or "").strip()
        if (
            not cid
            or not title
            or any(keyword in title for keyword in excluded_title_keywords)
            or cid in ledger_by_cid
        ):
            continue
        ledger_by_cid[cid] = {
            "cid": cid,
            "title": title,
            "date": str(article.get("pub_time") or article.get("date") or "")[:10],
            "pub_time": article.get("pub_time") or article.get("date") or "",
            "channel": article.get("channel") or "",
            "editor": article.get("editor") or "",
            "url": article.get("url") or "",
            "is_author_published": False,
            "in_structure_corpus": cid in active_cids,
        }
    ledger = sorted(
        ledger_by_cid.values(),
        key=lambda item: (
            item["date"],
            int(item["cid"]) if str(item["cid"]).isdigit() else 0,
        ),
        reverse=True,
    )
    ledger_path = get_path(config, "ledger")
    with open(ledger_path, "w", encoding="utf-8") as handle:
        json.dump(ledger, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    return {
        "active": len(active_records),
        "ledger": len(ledger),
        "author_merged": author_merged,
        "fetched_new": fetched_new,
        "rescued": rescued,
        "date_range": (
            (active_records[-1]["date"], active_records[0]["date"])
            if active_records
            else ("", "")
        ),
        "priority": sum(1 for record in active_records if record["is_priority_track"]),
        "anatomy": sum(1 for record in active_records if record["pass_secret"]),
        "topics": dict(Counter(record["topic"] for record in active_records)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="将本地授权语料增量编译为通用 V6 索引与实刊台账"
    )
    add_config_argument(parser)
    parser.add_argument("--data-dir", help="覆盖配置中的 data 目录")
    parser.add_argument("--fetch", action="store_true", help="从雷达缓存中的 URL 抓取正文")
    parser.add_argument("--min-date", help="覆盖配置中的 compilation.minimum_date")
    parser.add_argument("--max-chars", type=int, help="覆盖最大正文字数")
    args = parser.parse_args()

    config = load_config_for_parser(parser, args.config)
    if args.data_dir:
        data_dir = os.path.abspath(args.data_dir)
        config["_base_dir"] = os.path.dirname(data_dir)
        config["paths"]["data_dir"] = os.path.basename(data_dir)
        for key, filename in {
            "v5_active": "corpus_active_v5.json",
            "v5_legacy": "corpus_legacy_archive.json",
            "corpus_index": "corpus_active_v6.json",
            "radar_cache": "radar_cache.json",
            "deep_anatomy": "deep_anatomy.jsonl",
            "ledger": "published_ledger.json",
        }.items():
            config["paths"][key] = os.path.join(data_dir, filename)
        config["paths"]["author_corpus_dir"] = os.path.join(data_dir, "author_corpus")
        config["paths"]["live_dir"] = os.path.join(data_dir, "live_articles")
    if args.min_date:
        config["compilation"]["minimum_date"] = args.min_date
    if args.max_chars is not None:
        config["compilation"]["max_chars_v6"] = args.max_chars

    try:
        summary = build(config, fetch=args.fetch)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(f"V6 编译失败：{exc}")
    date_start, date_end = summary["date_range"]
    print(
        f"=== 通用 V6 语料编译完成：{summary['active']} 篇"
        f"（台账 {summary['ledger']} 条）==="
    )
    print(f"作者语料合并：{summary['author_merged']} 篇")
    print(f"本次抓取新增：{summary['fetched_new']} 篇")
    print(f"恢复缺编辑元数据样本：{summary['rescued']} 篇")
    print(f"日期范围：{date_start or '无'} .. {date_end or '无'}")
    print(f"重点赛道：{summary['priority']} 篇")
    print(f"带结构笔记：{summary['anatomy']} 篇")
    print(f"题材分布：{summary['topics']}")


if __name__ == "__main__":
    main()
