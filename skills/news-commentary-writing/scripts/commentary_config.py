#!/usr/bin/env python3
"""Shared configuration loading for the commentary workflow scripts."""

from __future__ import annotations

import copy
import json
import os
from typing import Any


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))


DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "site": {
        "name": "示例评论栏目",
        "base_url": "https://example.com",
        "sources": [
            {"name": "示例评论栏目", "url": "https://example.com/commentary"}
        ],
        "search_api": "https://example.com/search?q={query}&page={page}",
        "search_seeds": ["示例评论栏目"],
        "allowed_hosts": ["example.com"],
        "priority_channel_keywords": ["示例评论栏目"],
        "priority_author_keywords": [],
        "article_path_patterns": [
            r"^/article/[0-9]+/?$",
            r"^/commentary/[0-9]+/?$",
        ],
        "article_content_patterns": [r"<article[^>]*>(.*?)</article>"],
        "boilerplate_markers": [
            "责任编辑",
            "版权声明",
            "本文链接",
            "阅读下一篇",
        ],
        "excluded_title_keywords": [
            "征稿",
            "启事",
            "获奖名单",
            "视频",
            "漫评",
            "视评",
        ],
        "result_items_path": "data",
        "result_fields": {
            "title": ["title", "contentTitle"],
            "url": ["url", "contentUrl"],
            "cid": ["cid", "contentId", "id"],
            "time": ["publishTime", "pubDate", "publishDate"],
            "channel": ["channelName", "source"],
        },
    },
    "fetch_sources": [
        {
            "name": "示例热榜",
            "url": "https://example.com/hot",
            "format": "html",
            "link_include": ["/commentary/"],
            "title_min_length": 6,
            "title_max_length": 60,
        }
    ],
    "redlines": {
        "forbidden_regions": ["示例地区"],
        "negative_terms": [
            "事故",
            "违规",
            "违法",
            "造假",
            "欠薪",
            "瞒报",
            "失职",
        ],
        "blocked_title_keywords": ["示例禁区词"],
    },
    "style": {
        "min_chars": 750,
        "max_chars": 1480,
        "recommended_range": [900, 1300],
        "max_title_chars": 26,
        "p1_max_chars": 230,
        "sentence_mean_max": 68.0,
        "long_sentence_chars": 105,
        "long_sentence_warn_count": 4,
        "em_dash_warn_count": 2,
        "hard_jargon": [
            "同向落位",
            "刚性流程",
            "刚性规则",
            "法治裁量",
            "安全冗余",
            "电子联单",
            "颗粒度",
            "解耦",
            "生态闭环",
            "同频共振",
            "靶向施策",
            "系统性重塑",
            "全方位立体",
            "形成强大合力",
        ],
        "soft_jargon": [
            "赋能",
            "抓手",
            "组合拳",
            "双向奔赴",
            "久久为功",
            "精细化治理",
            "顶层设计",
            "压实主体责任",
        ],
        "concession_phrases": [
            "客观来看",
            "客观而言",
            "退一步讲",
            "平心而论",
            "不可否认",
            "值得注意的是",
            "需要澄清的是",
            "毋庸置疑",
        ],
        "coined_phrases": [
            "技术黑箱",
            "算法黑箱",
            "工作沙箱",
            "毁灭键",
            "信息墙",
            "试验田",
            "承压件",
            "底层逻辑",
            "商业闭环",
            "流量密码",
            "情绪价值变现",
        ],
        "commentary_source_labels": ["示例评论", "示例时评"],
        "commentary_url_pattern": r"(?:/commentary/|/opinion/)",
        "aggregator_url_patterns": [r"example\.invalid/aggregator/"],
        "boilerplate_prefixes": ["文/", "作者：", "来源：", "编者按"],
        "source_cited_pattern": r"(?:据.{2,12}报道|发布.{0,6}通报)",
        "slow_recap_pattern": r"(?:20\d{2}年|回溯事件|事情起因于|事发当天)",
        "template_end_pattern": (
            r"(?:让|把|守住|唯有|只有)[^。！？\n]{6,60}"
            r"才能真正(?:被.{0,4})?(?:安稳|护住|行稳|落地|筑牢|守住|实现)"
        ),
        "numbered_advice_pattern": (
            r"(?:不妨从.{1,14}(?:改起|入手|着手|发力)|"
            r"(?:^|[。！？])一是[^。\n]{6,110}[。；;]\s*二是)"
        ),
    },
    "editor_camps": {
        "default_camp": "balanced",
        "weights": {
            "analytical": 1.0,
            "concise": 0.8,
            "balanced": 0.6,
        },
        "editor_map": {},
        "camps": {
            "analytical": {
                "name": "分析型",
                "weight": 1.0,
                "char_target": [950, 1250],
                "para_target": [7, 10],
                "tone": "事实充分、结构清楚、判断克制",
            },
            "concise": {
                "name": "短评型",
                "weight": 0.8,
                "char_target": [850, 1100],
                "para_target": [8, 13],
                "tone": "入题较快、段落灵活、结论清楚",
            },
            "balanced": {
                "name": "均衡型",
                "weight": 0.6,
                "char_target": [900, 1200],
                "para_target": [8, 11],
                "tone": "兼顾事实、解释与克制表达",
            },
        },
    },
    "paths": {
        "data_dir": "data",
        "v5_index": "data/corpus_v3_index.json",
        "v5_enriched": "data/corpus_full_enriched.json",
        "v5_active": "data/corpus_active_v5.json",
        "v5_legacy": "data/corpus_legacy_archive.json",
        "editor_profiles": "data/editor_profiles.json",
        "rejected_cases": "data/rejected_cases.jsonl",
        "corpus_index": "data/corpus_active_v6.json",
        "radar_cache": "data/radar_cache.json",
        "deep_anatomy": "data/deep_anatomy.jsonl",
        "author_corpus_dir": "data/author_corpus",
        "live_dir": "data/live_articles",
        "ledger": "data/published_ledger.json",
    },
    "compilation": {
        "minimum_date": "2025-01-01",
        "min_chars": 550,
        "max_chars_v5": 2000,
        "max_chars_v6": 2050,
        "fetch_since": "2025-01-01",
        "fetch_limit": 25,
        "max_workers": 6,
    },
    "scoring": {
        "friction_keywords": [
            "收费",
            "罚款",
            "涨价",
            "退费",
            "退款",
            "赔付",
            "押金",
            "消费",
            "维权",
            "投诉",
            "招聘",
            "离职",
            "加班",
            "考勤",
            "实习",
            "宿舍",
            "校规",
            "养老",
            "物业",
            "停机",
            "AI",
            "直播",
            "算法",
            "套路",
        ],
        "campus_context_keywords": [
            "学校",
            "高校",
            "大学",
            "学生",
            "老师",
            "教师",
            "考试",
            "考研",
        ],
        "noise_keywords": [
            "官宣恋情",
            "定档",
            "预告片",
            "开机",
            "杀青",
            "演唱会",
            "红毯",
            "票房",
            "剧透",
            "穿搭",
        ],
        "dead_sea_keywords": [
            "致人死亡",
            "执行死刑",
            "分尸",
            "命案",
        ],
        "topic_rules": [
            {
                "name": "民生/消费",
                "keywords": ["消费", "收费", "退款", "押金", "外卖", "物业", "养老"],
            },
            {
                "name": "教育/青年",
                "keywords": ["学校", "高校", "学生", "教师", "考试", "求职", "实习"],
            },
            {
                "name": "劳动/职场",
                "keywords": ["职场", "员工", "招聘", "离职", "加班", "工资", "考勤"],
            },
            {
                "name": "AI/网络",
                "keywords": ["AI", "人工智能", "算法", "直播", "平台", "短视频", "网红"],
            },
            {
                "name": "公共治理",
                "keywords": ["执法", "基层", "政务", "通报", "监管", "公共设施"],
            },
        ],
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_config(path: str | None = None) -> dict[str, Any]:
    """Load JSON config over neutral defaults and attach its base directory."""
    config_path = path or os.environ.get("COMMENTARY_CONFIG")
    config = copy.deepcopy(DEFAULT_CONFIG)
    base_dir = SKILL_ROOT
    if config_path:
        absolute_path = os.path.abspath(config_path)
        with open(absolute_path, "r", encoding="utf-8") as handle:
            override = json.load(handle)
        if not isinstance(override, dict):
            raise ValueError("配置文件顶层必须是 JSON 对象")
        config = _deep_merge(config, override)
        base_dir = os.path.dirname(absolute_path)
    config["_base_dir"] = base_dir
    return config


def get_path(config: dict[str, Any], key: str, fallback: str | None = None) -> str:
    """Resolve a configured path relative to the config file directory."""
    paths = config.get("paths", {})
    raw = paths.get(key)
    if raw in (None, ""):
        raw = fallback if fallback is not None else DEFAULT_CONFIG["paths"].get(key, "")
    raw = os.path.expanduser(os.fspath(raw))
    if os.path.isabs(raw):
        return os.path.normpath(raw)
    return os.path.normpath(os.path.join(config.get("_base_dir", SKILL_ROOT), raw))


def add_config_argument(parser: Any) -> None:
    parser.add_argument(
        "--config",
        help="JSON 配置文件；未指定时读取 COMMENTARY_CONFIG，否则使用中性默认配置",
    )


def load_config_for_parser(parser: Any, path: str | None) -> dict[str, Any]:
    try:
        return load_config(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(f"无法加载配置：{exc}")
