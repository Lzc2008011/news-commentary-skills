#!/usr/bin/env python3
"""Configurable style, source and red-line checks for Chinese news commentary."""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import statistics
import sys

from commentary_config import add_config_argument, load_config, load_config_for_parser

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


CLONE_PHRASE_PATS = [
    (
        "字面切割模板",
        re.compile(r"(?:并不是一回事|不是一回事|是一回事[^。！？\n]{0,30}是另一回事)"),
    ),
    (
        "递进模板",
        re.compile(r"比[^，。！？\n]{2,18}更(?:刺眼|膈应|荒诞|值得警惕|令人心惊)的"),
    ),
    ("尾句模板", re.compile(r"又?凭什么指望")),
    ("对策模板", re.compile(r"与其(?:急着|再发一遍)[^。！？\n]{2,20}不如")),
]
TITLE_MOLD_PAT = re.compile(r"不能止于|挡不住|圆不了|别让|别把|别拿|岂能|怎能|莫把|莫让|凭啥|凭什么")


def _alternation(words: list[str]) -> re.Pattern[str]:
    cleaned = [word for word in words if word]
    if not cleaned:
        return re.compile(r"(?!x)x")
    return re.compile("|".join(re.escape(word) for word in cleaned))


def build_rules(config: dict) -> dict:
    style = config["style"]
    redlines = config["redlines"]
    return {
        "config": config,
        "style": style,
        "forbidden_region_re": _alternation(redlines.get("forbidden_regions", [])),
        "negative_re": _alternation(redlines.get("negative_terms", [])),
        "hard_jargon_re": _alternation(style.get("hard_jargon", [])),
        "soft_jargon_re": _alternation(style.get("soft_jargon", [])),
        "concession_re": _alternation(style.get("concession_phrases", [])),
        "coined_re": _alternation(style.get("coined_phrases", [])),
        "commentary_label_re": _alternation(style.get("commentary_source_labels", [])),
        "commentary_url_re": re.compile(style.get("commentary_url_pattern", r"(?!x)x"), re.I),
        "aggregator_res": [
            re.compile(pattern, re.I)
            for pattern in style.get("aggregator_url_patterns", [])
            if pattern
        ],
        "source_cited_re": re.compile(style.get("source_cited_pattern", r"(?!x)x")),
        "slow_recap_re": re.compile(style.get("slow_recap_pattern", r"(?!x)x")),
        "template_end_re": re.compile(style.get("template_end_pattern", r"(?!x)x")),
        "numbered_advice_re": re.compile(style.get("numbered_advice_pattern", r"(?!x)x")),
        "boilerplate_prefixes": tuple(style.get("boilerplate_prefixes", [])),
        "boilerplate_markers": tuple(config["site"].get("boilerplate_markers", [])),
    }


RULES = build_rules(load_config())


def configure(config: dict) -> None:
    global RULES
    RULES = build_rules(config)


def parse_article(raw_text: str):
    txt = raw_text.strip()
    raw_urls = []
    raw_urls.extend(
        re.findall(
            r"[（(](?:新闻直接链接|原报道直链|新闻源直链|参考信源)[：:]\s*(https?://[^\s)）]+)\s*[)）]",
            txt,
        )
    )
    raw_urls.extend(
        re.findall(
            r"(?:^|\n)\s*\*{0,2}(?:原报道直链|新闻源直链|原文直链|新闻直接链接|参考报道|参考信源)\*{0,2}[：:]\s*.*?(https?://\S+)",
            txt,
        )
    )
    raw_urls.extend(re.findall(r"^(https?://\S+)$", txt, re.M))
    raw_urls = list(dict.fromkeys(raw_urls))

    if txt.startswith("---"):
        parts = txt.split("---", 2)
        if len(parts) == 3:
            frontmatter, body_raw = parts[1], parts[2].strip()
            title_match = re.search(r"^title:\s*(.+)$", frontmatter, re.M)
            title = title_match.group(1).strip().strip("\"'") if title_match else ""
            paras = [part.strip() for part in re.split(r"\n+", body_raw) if part.strip()]
        else:
            title, paras = "", [part.strip() for part in re.split(r"\n+", txt) if part.strip()]
    else:
        paras = [part.strip() for part in re.split(r"\n+", txt) if part.strip()]
        while paras and re.match(
            r"^#+\s*(?:稿件|稿[一二三四五\d]|第[一二三四五六七八九十\d]+篇)",
            paras[0],
        ):
            paras.pop(0)
        title = (
            re.sub(r"^(?:#+\s*|\*\*)", "", paras.pop(0)).rstrip("*").strip()
            if paras
            else ""
        )

    clean_title = re.sub(r"^[^丨|]{1,10}[丨|]\s*", "", title).strip()
    cleaned_paras = []
    skip_tail = False
    for para in paras:
        if re.match(
            r"^\*{0,2}(?:原报道直链|新闻源直链|原文直链|新闻直接链接|参考报道|参考信源)\*{0,2}[：:]?",
            para,
        ):
            skip_tail = True
            continue
        if skip_tail and ("http://" in para or "https://" in para or len(para) < 90):
            continue
        if para.startswith(RULES["boilerplate_prefixes"]) and len(para) < 120:
            continue
        if any(marker in para for marker in RULES["boilerplate_markers"]) and len(para) < 120:
            continue
        if re.match(r"^(?:□|（作者系|【)", para) and len(para) < 60:
            continue
        if re.search(r"(?:截图|图源|供图|资料图|受访者供图)[。.]?$", para) and len(para) < 35:
            continue
        cleaned = re.sub(
            r"[（(](?:新闻直接链接|原报道直链|新闻源直链)[：:].*?[)）]\s*$",
            "",
            para,
        ).strip()
        if cleaned:
            cleaned_paras.append(cleaned)

    return clean_title, cleaned_paras, raw_urls


def evaluate(title: str, paras: list, raw_urls: list | None = None, camp: str = "default"):
    raw_urls = raw_urls or []
    full_body = "\n".join(paras)
    body_no_nl = "".join(paras)
    char_count = len(body_no_nl)
    para_count = len(paras)
    lens = [len(para) for para in paras]
    p1_len = lens[0] if lens else 0
    end_len = lens[-1] if lens else 0
    p_mean = round(char_count / max(1, para_count), 1)
    p_std = round(statistics.stdev(lens), 1) if len(lens) > 1 else 0.0
    p_cv = round(p_std / max(1.0, p_mean), 2)
    mid_lens = lens[1:-1] if para_count > 2 else lens
    short_bridge_pct = round(
        sum(1 for value in mid_lens if value <= 50) / max(1, len(mid_lens)) * 100,
        1,
    )

    sents = [
        sent.strip()
        for sent in re.split(r"[。！？!?]", body_no_nl)
        if len(sent.strip()) >= 3
    ]
    sent_mean = round(sum(len(sent) for sent in sents) / max(1, len(sents)), 1)
    long_limit = int(RULES["style"].get("long_sentence_chars", 105))
    long_sents = [sent for sent in sents if len(sent) > long_limit]
    max_sent = max((len(sent) for sent in sents), default=0)

    region_hits = list(dict.fromkeys(RULES["forbidden_region_re"].findall(full_body)))
    hard_jargon = RULES["hard_jargon_re"].findall(full_body)
    soft_jargon = RULES["soft_jargon_re"].findall(full_body)
    concession_hits = RULES["concession_re"].findall(full_body)
    coined_hits = RULES["coined_re"].findall(full_body)
    em_dash_hits = re.findall(r"——", full_body)
    zhang_words = list(
        dict.fromkeys(
            re.findall(r"([\u4e00-\u9fff]{2}账)(?!号|户|目|单|本)", full_body)
        )
    )
    legal_hits = re.findall(
        r"《[^》]*(?:法|法典|条例|办法|规则|规定|规范|意见|标准|通知)[^》]*》",
        full_body,
    )
    advice_hits = [
        match.group(0)[:24]
        for para in paras[-2:]
        for match in [RULES["numbered_advice_re"].search(para)]
        if match
    ]
    last_para = paras[-1] if paras else ""
    end_template = bool(RULES["template_end_re"].search(last_para))
    p1_commentary = RULES["commentary_label_re"].findall(paras[0]) if paras else []
    url_commentary = [url for url in raw_urls if RULES["commentary_url_re"].search(url)]
    url_aggregator = [
        url
        for url in raw_urls
        if any(pattern.search(url) for pattern in RULES["aggregator_res"])
    ]
    title_len = len(title)

    p2_slow_recap = False
    if (
        len(paras) >= 3
        and RULES["source_cited_re"].search(paras[0])
        and RULES["slow_recap_re"].search(paras[1])
        and (len(paras[0]) + len(paras[1]) > 260)
    ):
        p2_slow_recap = True

    fails, warns = [], []
    if region_hits and RULES["negative_re"].search(full_body):
        fails.append(
            f"【配置属地红线】正文命中{region_hits}且包含负面监督词，请先核对投稿禁区"
        )
    elif region_hits:
        warns.append(f"【配置属地提醒】正文提及{region_hits}，请核对目标栏目规则")

    if p1_commentary or url_commentary:
        hits = list(dict.fromkeys(p1_commentary + url_commentary))
        fails.append(f"【评论来源提醒】首段或链接命中评论来源：{hits}，请改用一手报道")
    if url_aggregator:
        fails.append(f"【聚合链接提醒】命中配置中的聚合转链：{url_aggregator}")

    min_chars = int(RULES["style"].get("min_chars", 750))
    max_chars = int(RULES["style"].get("max_chars", 1480))
    rec_min, rec_max = RULES["style"].get("recommended_range", [900, 1300])
    max_title = int(RULES["style"].get("max_title_chars", 26))
    if char_count < min_chars:
        warns.append(f"【正文偏短提醒】{char_count}字（配置下限 {min_chars} 字）")
    elif char_count > max_chars:
        warns.append(f"【正文偏长提醒】{char_count}字（配置上限 {max_chars} 字）")
    if title_len > max_title:
        warns.append(f"【标题偏长提醒】{title_len}字（配置上限 {max_title} 字）")
    if "：" in title or ":" in title:
        warns.append("【冒号标题提醒】可按栏目风格改为双句或紧凑单句")
    if p1_len > int(RULES["style"].get("p1_max_chars", 230)):
        warns.append(f"【首段偏长提醒】首段{p1_len}字，可酌情精简入题")
    if (
        sent_mean > float(RULES["style"].get("sentence_mean_max", 68.0))
        or len(long_sents) >= int(RULES["style"].get("long_sentence_warn_count", 4))
    ):
        warns.append(
            f"【长句提醒】均句{sent_mean}字，超长句{len(long_sents)}处（最长{max_sent}字）"
        )
    if hard_jargon:
        warns.append(f"【公文或 AI 腔提醒】命中：{list(dict.fromkeys(hard_jargon))}")
    if soft_jargon:
        warns.append(f"【泛公文词提醒】命中：{list(dict.fromkeys(soft_jargon))}")
    if end_template:
        warns.append("【尾句模板提醒】尾段偏套路化收束，可改为具体判断或追问")
    if advice_hits:
        warns.append(f"【编号对策提醒】倒数段出现{advice_hits}，确认是否自然必要")
    if p2_slow_recap:
        warns.append("【第二段节奏提醒】第 2 段疑似重讲背景，可检查入题是否拖沓")
    if len(coined_hits) >= 2 or len(zhang_words) >= 3:
        warns.append(
            f"【造词或排比提醒】造词{list(dict.fromkeys(coined_hits))} / 账本词{zhang_words}"
        )
    if concession_hits:
        warns.append(f"【让步路标提醒】命中{list(dict.fromkeys(concession_hits))}")
    if len(em_dash_hits) >= int(RULES["style"].get("em_dash_warn_count", 2)):
        warns.append(f"【破折号滥用提醒】正文出现 {len(em_dash_hits)} 处“——”，请检查是否可用句号或逗号")

    status = "FAIL" if fails else ("WARN" if warns else "PASS")
    return {
        "status": status,
        "title": title,
        "camp": camp,
        "metrics": {
            "title_len": title_len,
            "char_count": char_count,
            "para_count": para_count,
            "p1_len": p1_len,
            "end_len": end_len,
            "p_mean": p_mean,
            "p_cv": p_cv,
            "short_bridge_pct": short_bridge_pct,
            "sent_mean": sent_mean,
            "max_sent": max_sent,
            "hard_jargon_cnt": len(hard_jargon),
            "soft_jargon_cnt": len(soft_jargon),
            "legal_cnt": len(legal_hits),
            "coined_cnt": len(coined_hits),
            "zhang_cnt": len(zhang_words),
            "em_dash_cnt": len(em_dash_hits),
            "recommended_range": [rec_min, rec_max],
        },
        "fails": fails,
        "warns": warns,
        "_body": full_body,
    }


def cross_batch_check(results: list):
    cross_fails, cross_warns = [], []
    if len(results) < 2:
        return cross_fails, cross_warns
    for label, pattern in CLONE_PHRASE_PATS:
        hit_files = [
            result["file"] for result in results if pattern.search(result.get("_body", ""))
        ]
        if len(hit_files) >= 2:
            cross_fails.append(f"【批间克隆套话】{len(hit_files)}篇共用{label}：{hit_files}")
    mold_map = {}
    for result in results:
        title = result.get("title", "")
        second_half = title.split("，", 1)[1] if "，" in title else title
        match = TITLE_MOLD_PAT.search(second_half)
        if match:
            mold_map.setdefault(match.group(0), []).append(result["file"])
    for mold, files in mold_map.items():
        if len(files) >= 2:
            cross_fails.append(f"【批间标题模具】{len(files)}篇共用“{mold}”：{files}")
    cross_warns.append(f"【批次提醒】当前共 {len(results)} 篇，请按栏目节奏决定是否分批提交")
    return cross_fails, cross_warns


def print_single(result: dict) -> None:
    metrics = result["metrics"]
    print(f"=== [{result['status']}] 《{result['title']}》（中文新闻评论语言体检）===")
    print(
        f"字数:{metrics['char_count']} | 标题:{metrics['title_len']}字 | "
        f"首段:{metrics['p1_len']}字 | 尾段:{metrics['end_len']}字 | "
        f"{metrics['para_count']}段(段均{metrics['p_mean']}, 短段{metrics['short_bridge_pct']}%) | "
        f"均句:{metrics['sent_mean']}字 | 硬黑话:{metrics['hard_jargon_cnt']} | "
        f"泛公文:{metrics['soft_jargon_cnt']} | 造词:{metrics['coined_cnt']}+账{metrics['zhang_cnt']} | "
        f"破折号:{metrics['em_dash_cnt']} | 法条:{metrics['legal_cnt']}"
    )
    for failure in result["fails"]:
        print(f"  [FAIL] {failure}")
    for warning in result["warns"]:
        print(f"  [WARN] {warning}")
    if not result["fails"] and not result["warns"]:
        print("全部配置检查通过。")


def run_batch(dir_path: str, cross_check: bool = True) -> int:
    files = sorted(glob.glob(os.path.join(dir_path, "*.md")))
    if not files:
        print("目录内未找到 .md 文件")
        return 1
    results = []
    for file_path in files:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as handle:
            title, paras, urls = parse_article(handle.read())
        result = evaluate(title, paras, urls)
        result["file"] = os.path.basename(file_path)
        results.append(result)
    count = len(results)
    pass_count = sum(1 for result in results if result["status"] == "PASS")
    warn_count = sum(1 for result in results if result["status"] == "WARN")
    fail_count = sum(1 for result in results if result["status"] == "FAIL")
    print(
        f"=== 批量体检（共 {count} 篇｜PASS {pass_count} ({pass_count / count * 100:.1f}%)"
        f"｜WARN {warn_count}｜FAIL {fail_count} ({fail_count / count * 100:.1f}%)）==="
    )
    for result in results:
        metrics = result["metrics"]
        print(
            f"  [{result['status']:4s}] {result['file']} | {metrics['char_count']}字/"
            f"{metrics['para_count']}段/均句{metrics['sent_mean']} | 《{result['title']}》"
        )
        for failure in result["fails"]:
            print(f"         FAIL: {failure}")
        for warning in result["warns"]:
            print(f"         WARN: {warning}")
    cross_fails = []
    if cross_check:
        cross_fails, cross_warns = cross_batch_check(results)
        if cross_fails or cross_warns:
            print("\n【批间防克隆体检】")
            for failure in cross_fails:
                print(f"  [FAIL] {failure}")
            for warning in cross_warns:
                print(f"  [WARN] {warning}")
    return 1 if fail_count > 0 or cross_fails else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="中文新闻评论配置化语言体检")
    add_config_argument(parser)
    parser.add_argument("path", nargs="?", help="单篇稿件路径")
    parser.add_argument("--batch", help="批量体检目录路径")
    parser.add_argument("--camp", default="default", help="编辑器阵营标签，仅用于输出记录")
    parser.add_argument("--no-cross-check", action="store_true", help="关闭批间防克隆检查")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    config = load_config_for_parser(parser, args.config)
    configure(config)

    if args.batch:
        sys.exit(run_batch(args.batch, cross_check=not args.no_cross_check))
    if not args.path:
        parser.print_help()
        sys.exit(1)

    with open(args.path, "r", encoding="utf-8", errors="ignore") as handle:
        title, paras, urls = parse_article(handle.read())
    result = evaluate(title, paras, urls, camp=args.camp)
    if args.json:
        output = {key: value for key, value in result.items() if not key.startswith("_")}
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print_single(result)
    sys.exit(1 if result["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
