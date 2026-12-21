<div align="center">

# News Commentary Agent Skills

An offline-first, configurable, zero-dependency Agent Skills workflow for Chinese news commentary: topic discovery, duplicate checks, drafting, corpus learning and isolated A/B evaluation.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Zero-Dependencies-2E7D32)](#engineering-constraints)
[![Offline Tests](https://img.shields.io/badge/Offline-Tests-1565C0)](#quickstart)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-6A1B9A)](#install-as-an-agent-skill)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[中文](README.md) | English

</div>

## What It Does

The repository contains two complementary skills:

- `skills/news-commentary-writing/`: configurable sources, duplicate checks, commentary drafting, exemplar search, style diagnostics and corpus compilation.
- `skills/commentary-corpus-learning/`: 50-article learning rounds, ten reverse-engineering deep reads, cross-article mechanism reports, five transfer exercises and isolated A/B evaluation.

The public repository is a clean skeleton. It includes methodology, scripts, configuration examples, fictional sample drafts and empty data schemas. It does not ship third-party article bodies, private publication histories, editor profiles or runtime caches.

## Example Result

Two fictional drafts in `examples/` cover the same public issue. These values come from running the repository scripts:

| Check | Initial draft | Revised draft |
| --- | ---: | ---: |
| Status | `WARN` | `PASS` |
| Body length / paragraphs | 1033 / 8 | 1145 / 9 |
| Title length | 25 | 17 |
| Average sentence length | 46.0 | 34.8 |
| Clichés / bureaucratic terms | 4 / 6 | 0 / 0 |
| Em-dash pairs | 2 | 0 |

```text
$ python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_revised.txt
=== [PASS] 《图书馆延时开放，收费预约先把账说清》（中文新闻评论语言体检）===
字数:1145 | 标题:17字 | 首段:32字 | 尾段:116字 | 9段(段均127.2, 短段0.0%) | 均句:34.8字 | 硬黑话:0 | 泛公文:0 | 造词:0+账0 | 破折号:0 | 法条:0
全部配置检查通过。
```

`WARN` is an editorial prompt. Configured red-line or source failures return `FAIL` and a non-zero exit code.

## Workflow

```mermaid
flowchart LR
    A["news-commentary-writing<br/>topic → fact check → draft"] --> B["style_check.py<br/>language and configured checks"]
    B -->|"revise"| A
    B -->|"ready"| C["author review and submission"]
    D["50 authorized articles per round"] --> E["commentary-corpus-learning<br/>learning cards → deep reads → transfer tasks"]
    E --> F["isolated A/B blind evaluation"]
    F -->|"candidate improves at least 3 of 5 tasks"| A
    F -->|"threshold not met"| G["keep research notes<br/>leave the main skill unchanged"]
```

The full methodology remains available in:

- [Writing skill](skills/news-commentary-writing/SKILL.md)
- [Corpus learning skill](skills/commentary-corpus-learning/SKILL.md)
- [50 writing criteria](skills/news-commentary-writing/references/offline_archive_v3/criteria-50-and-failures.md)
- [Title templates](skills/news-commentary-writing/references/offline_archive_v3/title-templates-v2.md)
- [Voice and structure patterns](skills/news-commentary-writing/references/offline_archive_v3/voices-rhythm-and-skeletons.md)

## Install as an Agent Skill

Copy the two directories under `skills/` into your Agent's global skills directory. Do not copy the whole repository with private local `data/` directories.

| Tool | Common global directory |
| --- | --- |
| Codex | `~/.codex/skills/` or `$CODEX_HOME/skills/` |
| Claude Code | `~/.claude/skills/` |
| Antigravity | `~/.gemini/antigravity/skills/` |
| Cursor | `~/.cursor/skills/` |

macOS / Linux:

```bash
mkdir -p ~/.codex/skills
cp -R skills/news-commentary-writing skills/commentary-corpus-learning ~/.codex/skills/
```

Windows PowerShell:

```powershell
$target = Join-Path $HOME ".codex\skills"
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item -Recurse -Force skills\news-commentary-writing,skills\commentary-corpus-learning -Destination $target
```

Use the corresponding destination for another tool and start a new session afterward. Example prompts:

- “Use `news-commentary-writing` to screen today's news and check duplicate commentary.”
- “Run `style_check.py`, list substantive problems first, then revise only the affected passages.”
- “Use `commentary-corpus-learning` on these 50 authorized articles and run an isolated A/B evaluation.”

## Quickstart

Run these commands from the repository root. They are offline and do not require a real corpus.

```bash
# Diagnose the intentionally flawed draft
python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_draft.txt

# Recheck the revised draft
python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_revised.txt

# Search the public schema example
python -X utf8 skills/news-commentary-writing/scripts/find_exemplars.py --config skills/news-commentary-writing/config.example.json --index skills/news-commentary-writing/data/examples/corpus_active_v6.example.json --topic 示例 --top 1

# Offline duplicate check with explicit coverage limits
python -X utf8 skills/news-commentary-writing/scripts/radar_check.py --config skills/news-commentary-writing/config.example.json --offline --no-api --check "示例议题 关键词"

# Inspect the corpus builders; temporary-directory compilation is covered by unittest
python -X utf8 skills/news-commentary-writing/scripts/build_corpus_v5.py --help
python -X utf8 skills/news-commentary-writing/scripts/build_corpus_v6.py --help

# Run the full offline suite
python -X utf8 -B -m unittest discover -s tests -v
```

## Configure Your Own Column

```bash
cp skills/news-commentary-writing/config.example.json skills/news-commentary-writing/config.local.json
export COMMENTARY_CONFIG=skills/news-commentary-writing/config.local.json
python -X utf8 skills/news-commentary-writing/scripts/find_exemplars.py --topic 消费 --top 2
```

`config.local.json` is ignored by Git. The configuration controls the target column, public sources, search API, allowed hosts, red lines, length limits, editor-camp weights and local paths. Scripts can also receive `--config <path>`.

Without a config file, scripts use neutral defaults and do not bind to a real publication. `build_corpus_v6.py` performs network fetches only with explicit `--fetch`. Offline flags and local indexes are available throughout the workflow.

## Data Layers

| Layer | Repository state | Contents |
| --- | --- | --- |
| Public skeleton | Tracked | Scripts, methodology, config example, fictional samples, empty schemas and offline tests |
| Authorized local corpus | Ignored by Git | Article bodies, indexes, caches, editor profiles and submission ledgers that the user may store locally |
| Author work | Optional and private | The author's own published pieces and transfer exercises |

Real article bodies, publication histories, editor profiles and runtime caches belong under `skills/news-commentary-writing/data/` and remain untracked. `data/examples/` only demonstrates schemas.

## Engineering Constraints

- Python 3.10+ with standard-library-only scripts and tests.
- Explicit UTF-8 file I/O on Linux and Windows. Relative paths inside a config resolve from the config file's directory.
- Tests never access the network and do not require a real corpus.
- GitHub Actions runs all unit tests and example smoke commands on Ubuntu with Python 3.10 and 3.12.
- Regression tests scan tracked content for private identifiers, contact details, local absolute paths and publication-specific residue.

## License

Released under the [MIT License](LICENSE).
