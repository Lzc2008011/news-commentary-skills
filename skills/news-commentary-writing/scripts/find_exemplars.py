#!/usr/bin/env python3
"""Search a local, authorized commentary corpus by topic and keywords."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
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


TIER_RANK = {
    "AUTHOR_PUBLISHED": 0,
    "RECENT": 1,
    "CURATED": 2,
    "STUDY_TOP": 3,
    "STUDY_REST": 4,
    "RESERVE_PURE_TEXT": 5,
}


def is_author_record(record: dict) -> bool:
    return bool(record.get("is_author_published", record.get("is_user_published", False)))


def is_priority_record(record: dict) -> bool:
    return bool(record.get("is_priority_track", record.get("is_youth_track", False)))


def match_score(record: dict, topic_tokens: list, keyword_tokens: list):
    topic_blob = (
        f"{record.get('topic', '')} "
        f"{' '.join(record.get('topic_tags', []))} "
        f"{record.get('title', '')}"
    )
    topic_hit = sum(
        (2 if token in record.get("topic", "") else 1)
        for token in topic_tokens
        if token in topic_blob
    )
    keyword_blob = (
        f"{record.get('title', '')} {record.get('p1_text', '')} "
        f"{record.get('last_text', '')} {' '.join(record.get('quoted_terms', []))}"
    )
    keyword_hit = sum(
        (2 if token in record.get("title", "") else 1)
        for token in keyword_tokens
        if token in keyword_blob
    )
    return topic_hit, keyword_hit


def resolve_record_path(file_path: str, config: dict) -> str:
    if not file_path:
        return ""
    if os.path.isabs(file_path):
        return os.path.normpath(file_path)
    return os.path.normpath(os.path.join(config.get("_base_dir", ""), file_path))


def load_clean_body(file_path: str, config: dict) -> str:
    resolved = resolve_record_path(file_path, config)
    if not resolved or not os.path.exists(resolved):
        return ""
    with open(resolved, "r", encoding="utf-8", errors="ignore") as handle:
        raw = handle.read().strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            raw = parts[2].strip()
    return raw


def format_pure(index: int, record: dict, label: str, config: dict) -> str:
    body = load_clean_body(record.get("file_path", ""), config)
    if not body:
        body = record.get("p1_text", "") or "（本地正文文件未配置或不存在）"
    return f"=== [{label} {index}] 《{record['title']}》 ===\n\n{body}\n"


def format_card(index: int, record: dict) -> str:
    tag = "作者实刊" if is_author_record(record) else record.get("source_tier", "")
    editor = record.get("editor", "未标注")
    channel = record.get("channel", record.get("column", ""))
    craft = f"\n   结构笔记：{record['pass_secret']}" if record.get("pass_secret") else ""
    return (
        f"{index}. [{record.get('id', '')}]《{record['title']}》"
        f"（{record.get('title_len', len(record['title']))}字 | {tag} | {channel} | "
        f"编辑:{editor} | {record.get('date', '')}）\n"
        f"   题材：{record.get('topic', '')} ｜ 体量：{record.get('char_count', 0)}字 / "
        f"{record.get('para_count', 0)}段 / 首{record.get('p1_len', 0)} / "
        f"尾{record.get('end_len', 0)}{craft}\n"
        f"   原文路径：{record.get('file_path', '')}"
    )


def print_stats(records: list) -> None:
    latest = max((record.get("date", "") for record in records), default="")
    print(f"=== 本地评论语料统计（共 {len(records)} 篇｜最新至 {latest or '未知'}）===")
    print(
        "重点赛道 =",
        sum(1 for record in records if is_priority_record(record)),
        "| 综合赛道 =",
        sum(1 for record in records if not is_priority_record(record)),
    )
    print("结构笔记覆盖 =", sum(1 for record in records if record.get("pass_secret")), "篇")
    print(
        "编辑分布：",
        Counter(record.get("editor", "未标注") for record in records).most_common(6),
    )
    print(
        "题材分布：",
        Counter(record.get("topic", "未分类") for record in records).most_common(8),
    )


def length_penalty(chars: int) -> int:
    if 860 <= chars <= 1380:
        return 0
    if 780 <= chars <= 1520:
        return 1
    return 2


def main() -> None:
    parser = argparse.ArgumentParser(
        description="从本地授权评论语料中按题材、关键词和结构笔记检索范文"
    )
    add_config_argument(parser)
    parser.add_argument("--index", help="语料索引 JSON；默认取配置 paths.corpus_index")
    parser.add_argument("--camp", default="default", help="兼容保留的标签参数")
    parser.add_argument("--stats", action="store_true", help="输出全库统计")
    parser.add_argument("--topic", default="", help="题材关键词")
    parser.add_argument("--keyword", default="", help="标题、首尾段和引号词检索")
    parser.add_argument("--all-tracks", action="store_true", help="不优先重点赛道")
    parser.add_argument(
        "--fresh-only",
        action="store_true",
        help="仅保留配置 compilation.minimum_date 之后的记录",
    )
    parser.add_argument(
        "--author-only",
        "--user-only",
        dest="author_only",
        action="store_true",
        help="仅检索作者本人已发表记录",
    )
    parser.add_argument(
        "--no-author",
        "--no-user",
        dest="no_author",
        action="store_true",
        help="不在结果前附带作者本人记录",
    )
    parser.add_argument("--pure-text", action="store_true", help="输出本地正文纯文本")
    parser.add_argument("--exclude-ids", default="", help="逗号分隔的排除 ID 或 CID")
    parser.add_argument("--top", type=int, default=2, help="返回范文数量，默认 2")
    args = parser.parse_args()

    config = load_config_for_parser(parser, args.config)
    index_path = args.index or get_path(config, "corpus_index")
    try:
        with open(index_path, "r", encoding="utf-8") as handle:
            records = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"无法读取语料索引：{exc}")
    if not isinstance(records, list):
        parser.error("语料索引顶层必须是 JSON 数组")

    minimum_date = config.get("compilation", {}).get("minimum_date", "2025-01-01")
    records = [
        record for record in records if str(record.get("date", "")) >= str(minimum_date)
    ]

    if args.stats:
        print_stats(records)
        return

    exclude_set = {value.strip() for value in args.exclude_ids.split(",") if value.strip()}
    topic_tokens = [
        token.strip()
        for token in re.split(r"[\s,，、/]+", args.topic)
        if token.strip()
    ]
    keyword_tokens = [
        token.strip()
        for token in re.split(r"[\s,，、/]+", args.keyword)
        if token.strip()
    ]

    author_records = [
        record
        for record in records
        if is_author_record(record)
        and record.get("id") not in exclude_set
        and str(record.get("cid", "")) not in exclude_set
    ]
    if args.author_only:
        scored_author = []
        for record in author_records:
            topic_hit, keyword_hit = match_score(record, topic_tokens, keyword_tokens)
            scored_author.append(
                (
                    -(topic_hit * 2 + keyword_hit * 3),
                    -int(record.get("cid", 0) or 0),
                    record,
                )
            )
        scored_author.sort(key=lambda item: (item[0], item[1]))
        for index, (_, _, record) in enumerate(scored_author[: max(0, args.top)], 1):
            if args.pure_text:
                print(format_pure(index, record, "作者实刊", config))
            else:
                print(format_card(index, record) + "\n")
        return

    def search_pool(require_topic: bool):
        scored = []
        for record in records:
            if (
                record.get("id") in exclude_set
                or str(record.get("cid", "")) in exclude_set
                or is_author_record(record)
            ):
                continue
            if args.fresh_only and str(record.get("date", "")) < str(minimum_date):
                continue
            topic_hit, keyword_hit = match_score(record, topic_tokens, keyword_tokens)
            if require_topic and topic_tokens and topic_hit == 0:
                continue
            if keyword_tokens and keyword_hit == 0:
                continue
            priority_penalty = (
                0
                if args.all_tracks or is_priority_record(record)
                else 1
            )
            rank = (
                priority_penalty,
                -(topic_hit + keyword_hit * 2),
                TIER_RANK.get(record.get("source_tier", ""), 9),
                length_penalty(int(record.get("char_count", 1100) or 1100)),
                -(int(record["cid"]) if str(record.get("cid", "")).isdigit() else 0),
            )
            scored.append((rank, record))
        scored.sort(key=lambda item: item[0])
        return scored

    scored = search_pool(require_topic=True)
    if len(scored) < args.top and topic_tokens and not keyword_tokens:
        scored = search_pool(require_topic=False)

    if not args.no_author and author_records:
        scored_author = []
        for record in author_records:
            topic_hit, keyword_hit = match_score(record, topic_tokens, keyword_tokens)
            scored_author.append(
                (
                    -(topic_hit * 2 + keyword_hit * 3),
                    -int(record.get("cid", 0) or 0),
                    record,
                )
            )
        scored_author.sort(key=lambda item: (item[0], item[1]))
        author_pick = scored_author[0][-1]
        if args.pure_text:
            print(format_pure(1, author_pick, "作者实刊", config))
        else:
            print("【作者实刊母本】")
            print(format_card(1, author_pick) + "\n")

    picked = []
    if scored:
        picked.append(scored[0][1])
        if args.top >= 2:
            for _, candidate in scored[1:]:
                if (
                    candidate.get("pass_secret")
                    and candidate.get("cid") not in {item.get("cid") for item in picked}
                ):
                    picked.append(candidate)
                    break
            for _, candidate in scored[1:]:
                if len(picked) >= args.top:
                    break
                if candidate.get("cid") not in {item.get("cid") for item in picked}:
                    picked.append(candidate)

    if not picked:
        print("未命中符合条件的范文。")
        return

    if not args.pure_text:
        print(
            f"【本地重点赛道范文参考（命中 {len(scored)} 篇，展示前 {len(picked)} 篇）】\n"
        )
    for index, record in enumerate(picked, 1):
        if args.pure_text:
            print(format_pure(index, record, "本地范文", config))
        else:
            print(format_card(index, record) + "\n")


if __name__ == "__main__":
    main()
