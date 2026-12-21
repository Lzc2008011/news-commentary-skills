#!/usr/bin/env python3
"""Build a neutral V5 corpus index from local authorized metadata and Markdown files."""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

from commentary_config import (
    add_config_argument,
    get_path,
    load_config_for_parser,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


LAW_PAT = re.compile(r"《[^》]*(?:法|法典|条例|办法|规则|规定|规范|意见|标准)[^》]*》")
APPEAL_PAT = re.compile(r"才是|守住|让|才能|唯有|期待|希望|根基|长久|道路|底线|需要|应当")


def classify_topic(title: str, topic_hint: str, config: dict) -> str:
    text = f"{title or ''} {topic_hint or ''}"
    for rule in config.get("scoring", {}).get("topic_rules", []):
        if any(keyword in text for keyword in rule.get("keywords", [])):
            return str(rule.get("name") or "其他")
    return "其他"


def read_md_paras(file_path: str) -> list[str]:
    if not file_path or not os.path.exists(file_path):
        return []
    with open(file_path, "r", encoding="utf-8", errors="ignore") as handle:
        raw = handle.read().strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            raw = parts[2].strip()
    paragraphs = [part.strip() for part in re.split(r"\n+", raw) if part.strip()]
    cleaned = []
    for paragraph in paragraphs:
        if paragraph.startswith("#") or paragraph.startswith("□"):
            continue
        if re.match(r"^(?:来源|作者|链接|原报道|编辑)[：:]", paragraph):
            continue
        cleaned.append(paragraph)
    return cleaned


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


def median(values: list) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def resolve_record_path(raw_path: str, config: dict) -> str:
    if not raw_path:
        return ""
    if os.path.isabs(raw_path):
        return os.path.normpath(raw_path)
    return os.path.normpath(os.path.join(config.get("_base_dir", ""), raw_path))


def load_records(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise ValueError(f"{path} 顶层必须是 JSON 数组")
    return [item for item in payload if isinstance(item, dict)]


def write_json(path: str, payload) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def build(config: dict) -> dict:
    data_dir = get_path(config, "data_dir")
    os.makedirs(data_dir, exist_ok=True)

    index_path = get_path(config, "v5_index")
    enriched_path = get_path(config, "v5_enriched")
    missing = [path for path in (index_path, enriched_path) if not os.path.exists(path)]
    if missing:
        raise FileNotFoundError("缺少输入文件：" + "，".join(missing))

    index_records = load_records(index_path)
    enriched_records = load_records(enriched_path)
    index_by_cid = {str(record.get("cid", "")): record for record in index_records}
    enriched_by_cid = {
        str(record.get("cid", "")): record for record in enriched_records
    }

    compilation = config.get("compilation", {})
    minimum_date = str(compilation.get("minimum_date", "2025-01-01"))
    min_chars = int(compilation.get("min_chars", 550))
    max_chars = int(compilation.get("max_chars_v5", 2000))
    camp_config = config.get("editor_camps", {})
    editor_map = camp_config.get("editor_map", {})
    default_camp = str(camp_config.get("default_camp", "balanced"))

    active_records = []
    legacy_records = []
    all_cids = list(
        dict.fromkeys(list(index_by_cid.keys()) + list(enriched_by_cid.keys()))
    )

    for cid in all_cids:
        if not cid:
            continue
        indexed = index_by_cid.get(cid, {})
        enriched = enriched_by_cid.get(cid, {})
        raw_path = (
            indexed.get("file_path")
            or enriched.get("file_path")
            or ""
        )
        file_path = resolve_record_path(str(raw_path), config)
        title = str(indexed.get("title") or enriched.get("title") or "")
        pub_time = str(
            indexed.get("pub_time")
            or enriched.get("pub_time")
            or indexed.get("date")
            or ""
        )
        date_value = str(
            indexed.get("date")
            or enriched.get("date")
            or (pub_time[:10] if len(pub_time) >= 10 else "")
        )
        editor = str(
            indexed.get("editor") or enriched.get("editor") or ""
        ).strip()
        is_author = bool(
            indexed.get(
                "is_author_published",
                indexed.get("is_user_published", enriched.get("is_author_published", False)),
            )
        )
        polarity = str(indexed.get("polarity", "POSITIVE"))
        source_tier = str(
            indexed.get("source_tier")
            or enriched.get("source_tier")
            or "LOCAL"
        )
        column = str(
            indexed.get("column")
            or enriched.get("column")
            or indexed.get("channel")
            or enriched.get("channel")
            or ""
        )
        url = str(indexed.get("url") or enriched.get("url") or "")
        author = str(indexed.get("author") or enriched.get("author") or "")
        author_unit = str(
            indexed.get("author_unit")
            or enriched.get("author_unit")
            or indexed.get("unit")
            or enriched.get("unit")
            or ""
        )

        paragraphs = read_md_paras(file_path)
        if not paragraphs:
            legacy_records.append(
                {
                    "cid": cid,
                    "title": title,
                    "date": date_value,
                    "editor": editor,
                    "archive_reason": "NO_LOCAL_BODY",
                }
            )
            continue

        metrics = compute_metrics(paragraphs, title)
        weekday = ""
        if re.match(r"^\d{4}-\d{2}-\d{2}$", date_value):
            try:
                weekday = datetime.datetime.strptime(date_value, "%Y-%m-%d").strftime("%a")
            except ValueError:
                pass

        archive_reason = ""
        if polarity == "NEGATIVE_CASE":
            archive_reason = "NEGATIVE_SAMPLE"
        elif not date_value or date_value < minimum_date:
            archive_reason = "PRE_MINIMUM_DATE"
        elif metrics["char_count"] < min_chars or metrics["char_count"] > max_chars:
            archive_reason = f"OUT_OF_RANGE_LEN_{metrics['char_count']}"
        elif not editor and not is_author:
            archive_reason = "MISSING_EDITOR_METADATA"

        camp = str(editor_map.get(editor, default_camp if editor else "unassigned"))
        topic = classify_topic(
            title,
            str(indexed.get("topic") or enriched.get("topic") or ""),
            config,
        )
        record = {
            "id": indexed.get("id") or enriched.get("id") or f"LOCAL-{cid}",
            "cid": cid,
            "title": title,
            "date": date_value,
            "pub_time": pub_time,
            "weekday": weekday,
            "editor": editor,
            "editor_camp": camp,
            "column": column,
            "channel": column,
            "author": author,
            "author_unit": author_unit,
            "topic": topic,
            "topic_tags": list(
                dict.fromkeys(
                    [topic]
                    + list(indexed.get("topic_tags") or enriched.get("topic_tags") or [])
                )
            ),
            "is_author_published": is_author,
            "source_tier": "AUTHOR_PUBLISHED" if is_author else source_tier,
            "url": url,
            "file_path": file_path,
            **metrics,
            "p1_text": paragraphs[0][:120] if paragraphs else "",
            "last_text": paragraphs[-1][:120] if paragraphs else "",
        }
        if archive_reason:
            record["archive_reason"] = archive_reason
            legacy_records.append(record)
        else:
            active_records.append(record)

    active_records.sort(
        key=lambda item: (
            item["date"],
            int(item["cid"]) if str(item["cid"]).isdigit() else 0,
        ),
        reverse=True,
    )

    active_path = get_path(config, "v5_active")
    legacy_path = get_path(config, "v5_legacy")
    write_json(active_path, active_records)
    write_json(legacy_path, legacy_records)

    by_editor = defaultdict(list)
    by_weekday = defaultdict(Counter)
    for record in active_records:
        if record["editor"]:
            by_editor[record["editor"]].append(record)
            if record["weekday"]:
                by_weekday[record["weekday"]][record["editor_camp"]] += 1

    editor_stats = {}
    for editor, records in by_editor.items():
        hours = [
            int(record["pub_time"][11:13])
            for record in records
            if len(record.get("pub_time", "")) >= 13
            and record["pub_time"][11:13].isdigit()
        ]
        weekdays = Counter(
            record["weekday"] for record in records if record.get("weekday")
        )
        editor_stats[editor] = {
            "camp": records[0]["editor_camp"],
            "n": len(records),
            "median_chars": median([record["char_count"] for record in records]),
            "median_paras": median([record["para_count"] for record in records]),
            "median_p1": median([record["p1_len"] for record in records]),
            "median_end": median([record["end_len"] for record in records]),
            "avg_short_bridge_pct": round(
                sum(record["short_bridge_pct"] for record in records) / len(records),
                1,
            ),
            "law_rate_pct": round(
                sum(1 for record in records if record["has_law"]) / len(records) * 100,
                1,
            ),
            "tail_q_rate_pct": round(
                sum(1 for record in records if record["tail_type"] == "question")
                / len(records)
                * 100,
                1,
            ),
            "top_weekdays": [key for key, _ in weekdays.most_common(3)],
            "peak_hours": [key for key, _ in Counter(hours).most_common(3)],
        }

    weights = camp_config.get("weights", {})
    camps = {}
    for camp_name, definition in camp_config.get("camps", {}).items():
        camps[camp_name] = {
            **definition,
            "weight": weights.get(camp_name, definition.get("weight", 1.0)),
        }

    weekday_priors = {}
    for weekday in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
        counts = dict(by_weekday[weekday])
        total = sum(counts.values())
        weekday_priors[weekday] = {
            "camp_counts": counts,
            "camp_shares": {
                camp_name: round(count / total, 3) if total else 0.0
                for camp_name, count in counts.items()
            },
            "default_morning_camp": default_camp,
        }

    profiles = {
        "schema_version": "generic-v5",
        "built_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "active_count": len(active_records),
        "legacy_isolated_count": len(legacy_records),
        "camp_weights": weights,
        "camps": camps,
        "editors": editor_stats,
        "weekday_priors": weekday_priors,
    }
    profiles_path = get_path(config, "editor_profiles")
    write_json(profiles_path, profiles)

    rejected_path = get_path(config, "rejected_cases")
    os.makedirs(os.path.dirname(rejected_path), exist_ok=True)
    if not os.path.exists(rejected_path):
        with open(rejected_path, "w", encoding="utf-8"):
            pass

    return {
        "active": len(active_records),
        "legacy": len(legacy_records),
        "editors": len(editor_stats),
        "camps": len(camps),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="从本地授权元数据与 Markdown 正文构建通用 V5 语料索引"
    )
    add_config_argument(parser)
    parser.add_argument("--data-dir", help="覆盖配置中的 data 目录")
    parser.add_argument("--min-date", help="覆盖配置中的 compilation.minimum_date")
    parser.add_argument("--min-chars", type=int, help="覆盖最小正文字数")
    parser.add_argument("--max-chars", type=int, help="覆盖最大正文字数")
    args = parser.parse_args()

    config = load_config_for_parser(parser, args.config)
    if args.data_dir:
        data_dir = os.path.abspath(args.data_dir)
        config["_base_dir"] = os.path.dirname(data_dir)
        config["paths"]["data_dir"] = os.path.basename(data_dir)
        for key, filename in {
            "v5_index": "corpus_v3_index.json",
            "v5_enriched": "corpus_full_enriched.json",
            "v5_active": "corpus_active_v5.json",
            "v5_legacy": "corpus_legacy_archive.json",
            "editor_profiles": "editor_profiles.json",
            "rejected_cases": "rejected_cases.jsonl",
        }.items():
            config["paths"][key] = os.path.join(data_dir, filename)
    if args.min_date:
        config["compilation"]["minimum_date"] = args.min_date
    if args.min_chars is not None:
        config["compilation"]["min_chars"] = args.min_chars
    if args.max_chars is not None:
        config["compilation"]["max_chars_v5"] = args.max_chars

    try:
        summary = build(config)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(f"V5 编译失败：{exc}")
    print("=== 通用 V5 语料索引构建完成 ===")
    print(f"正样本：{summary['active']} 篇")
    print(f"隔离样本：{summary['legacy']} 篇")
    print(f"编辑画像：{summary['editors']} 人，阵营：{summary['camps']} 个")
    print("拒稿台账：保留现有内容；不存在时创建空文件")


if __name__ == "__main__":
    main()
