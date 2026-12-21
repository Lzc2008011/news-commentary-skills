<div align="center">

# News Commentary Agent Skills

面向中文新闻评论与时事短评的开源 Agent Skills：从选题、查重、成稿到批量语料学习和 A/B 盲测，一套离线优先、可配置、零第三方依赖的工作流。

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Zero-Dependencies-2E7D32)](#工程约束)
[![Offline Tests](https://img.shields.io/badge/Offline-Tests-1565C0)](#快速开始复制即跑)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-6A1B9A)](#作为-ai-agent-skill-安装)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

中文 | [English](README_EN.md)

</div>

## 先看效果

仓库自带同一虚构公共议题的两份对照稿。下面所有数字与诊断均来自当前仓库实跑。

| 检查项 | 待诊草稿 `examples/commentary_draft.txt` | 精修对照稿 `examples/commentary_revised.txt` |
| --- | ---: | ---: |
| 体检状态 | `WARN` | `PASS` |
| 正文字数 / 自然段 | 1033 / 8 | 1145 / 9 |
| 标题字数 | 25 | 17 |
| 平均句长 | 46.0 字 | 34.8 字 |
| 硬黑话 / 泛公文词 | 4 / 6 | 0 / 0 |
| “——”数量 | 2 | 0 |
| 主要问题 | AI 腔、套话、让步路标、破折号滥用、模板尾句 | 全部配置检查通过 |

真实精简终端输出：

```text
$ python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_draft.txt
=== [WARN] 《让公共文化服务同向落位，图书馆延时开放才能真正行稳》（中文新闻评论语言体检）===
字数:1033 | 标题:25字 | 首段:33字 | 尾段:89字 | 8段(段均129.1, 短段0.0%) | 均句:46.0字 | 硬黑话:4 | 泛公文:6 | 造词:0+账0 | 破折号:2 | 法条:0
  [WARN] 【公文或 AI 腔提醒】命中：['颗粒度', '生态闭环', '同频共振', '同向落位']
  [WARN] 【泛公文词提醒】命中：['赋能', '抓手', '压实主体责任', '精细化治理', '组合拳', '久久为功']
  [WARN] 【尾句模板提醒】尾段偏套路化收束，可改为具体判断或追问
  [WARN] 【让步路标提醒】命中['客观来看', '不可否认', '值得注意的是', '退一步讲']
  [WARN] 【破折号滥用提醒】正文出现 2 处“——”，请检查是否可用句号或逗号

$ python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_revised.txt
=== [PASS] 《图书馆延时开放，收费预约先把账说清》（中文新闻评论语言体检）===
字数:1145 | 标题:17字 | 首段:32字 | 尾段:116字 | 9段(段均127.2, 短段0.0%) | 均句:34.8字 | 硬黑话:0 | 泛公文:0 | 造词:0+账0 | 破折号:0 | 法条:0
全部配置检查通过。
```

`WARN` 是作者需要复核的编辑提示，不自动等同于退稿。命中配置红线或错误信源时脚本返回 `FAIL` 和非零退出码。

## 双技能闭环

```mermaid
flowchart LR
    A["news-commentary-writing<br/>选题 → 事实核查 → 成稿"] --> B["style_check.py<br/>语言、篇幅与配置红线体检"]
    B -->|"需修改"| A
    B -->|"达到目标"| C["作者终审与投稿"]
    D["每 50 篇已授权语料"] --> E["commentary-corpus-learning<br/>学习卡 → 逆向深拆 → 5 题迁移"]
    E --> F["隔离 A/B 盲测"]
    F -->|"候选版至少 3/5 题增益"| A
    F -->|"未达门槛"| G["保留研究记录<br/>不改主技能"]
```

- `skills/news-commentary-writing/`：热点雷达、同题查重、独立立论、范文检索、风格体检和语料编译。
- `skills/commentary-corpus-learning/`：每 50 篇一轮的学习卡、10 篇深拆、跨篇机制报告、5 题迁移与隔离 A/B 盲测。

完整方法、50 条判准、标题模板、节奏骨架和 A/B 协议分别见两份 `SKILL.md` 与 `references/`：

- [news-commentary-writing/SKILL.md](skills/news-commentary-writing/SKILL.md)
- [commentary-corpus-learning/SKILL.md](skills/commentary-corpus-learning/SKILL.md)
- [50 条写作判准](skills/news-commentary-writing/references/offline_archive_v3/criteria-50-and-failures.md)
- [标题模板](skills/news-commentary-writing/references/offline_archive_v3/title-templates-v2.md)
- [节奏与章法骨架](skills/news-commentary-writing/references/offline_archive_v3/voices-rhythm-and-skeletons.md)

## 作为 AI Agent Skill 安装

把本仓库 `skills/` 下的两个技能目录复制到所用 Agent 的全局 skills 目录，然后新建会话。不要把整个仓库连同本地 `data/` 一起复制到技能目录。

| 工具 | 常见全局目录 |
| --- | --- |
| Codex | `~/.codex/skills/`，或 `$CODEX_HOME/skills/` |
| Claude Code | `~/.claude/skills/` |
| Antigravity | `~/.gemini/antigravity/skills/` |
| Cursor | `~/.cursor/skills/` |

macOS / Linux：

```bash
mkdir -p ~/.codex/skills
cp -R skills/news-commentary-writing skills/commentary-corpus-learning ~/.codex/skills/
```

Windows PowerShell：

```powershell
$target = Join-Path $HOME ".codex\skills"
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item -Recurse -Force skills\news-commentary-writing,skills\commentary-corpus-learning -Destination $target
```

其他工具把目标目录换成上表对应路径。目录结构与具体版本支持情况如有差异，以本机 Agent 的 skills 发现规则为准。

可直接使用的触发词：

- “按 `news-commentary-writing` 给今天这则新闻做选题和查重。”
- “用 `style_check.py` 检查这篇评论稿，先列硬伤，再做局部精修。”
- “用 `commentary-corpus-learning` 对这批 50 篇语料做学习卡、深拆和隔离 A/B 盲测。”
- “继续上一批 50 篇，先读取现有台账，不要重复计数。”

## 快速开始（复制即跑）

以下命令都在仓库根目录执行，不联网，不依赖真实语料。

```bash
# 1. 查看待诊草稿的语言问题（WARN，退出码 0）
python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_draft.txt

# 2. 复检精修稿（PASS，退出码 0）
python -X utf8 skills/news-commentary-writing/scripts/style_check.py --config skills/news-commentary-writing/config.example.json examples/commentary_revised.txt

# 3. 用公开结构示例做离线范文检索
python -X utf8 skills/news-commentary-writing/scripts/find_exemplars.py --config skills/news-commentary-writing/config.example.json --index skills/news-commentary-writing/data/examples/corpus_active_v6.example.json --topic 示例 --top 1

# 4. 离线查重；无本地缓存时明确显示覆盖未知，不把网络失败当零结果
python -X utf8 skills/news-commentary-writing/scripts/radar_check.py --config skills/news-commentary-writing/config.example.json --offline --no-api --check "示例议题 关键词"

# 5. 查看语料编译入口；实际离线编译由 tests/test_corpus_builders.py 在临时目录完成
python -X utf8 skills/news-commentary-writing/scripts/build_corpus_v5.py --help
python -X utf8 skills/news-commentary-writing/scripts/build_corpus_v6.py --help

# 6. 跑完整离线测试
python -X utf8 -B -m unittest discover -s tests -v
```

`radar_check.py` 的离线示例输出是：

```text
=== 候选选题穿透查重（实时池 0 篇 + 历史库 0 篇 + 离线模式）===

选题【示例议题 关键词】→ ⚪ 本地未检出同题（覆盖情况未知）（接口新增 0 篇）
```

## 接入自己的栏目与语料

复制配置模板，保留相对路径语义：

```bash
cp skills/news-commentary-writing/config.example.json skills/news-commentary-writing/config.local.json
```

`config.local.json` 已被 `.gitignore` 排除。通过参数或环境变量加载：

```bash
export COMMENTARY_CONFIG=skills/news-commentary-writing/config.local.json
python -X utf8 skills/news-commentary-writing/scripts/find_exemplars.py --topic 消费 --top 2
```

也可在每个脚本上使用 `--config <path>`。配置文件包含：

- `site`：目标栏目名、基础 URL、公开栏目入口、检索接口、允许域名和重点赛道关键词。
- `fetch_sources`：公开线索源的 URL、HTML/JSON 格式与字段映射。
- `redlines`：禁用标题词、属地或主题红线词示例。
- `style`：字数区间、标题上限、空话词表、信源规则和破折号等提示阈值。
- `editor_camps`：匿名编辑阵营、权重和可选的编辑映射。
- `paths`：索引、缓存、作者语料、结构笔记和输出文件路径。
- `compilation`：日期与字数范围、抓取上限和并发数。

脚本未收到配置时使用中性默认值，不会自动绑定任何真实媒体。`build_corpus_v6.py` 的网络抓取必须显式加 `--fetch`；其他在线能力也都能通过 `--offline`、`--no-api` 或本地索引关闭。

## 数据分层与版权边界

| 层级 | 仓库内状态 | 内容 |
| --- | --- | --- |
| 公开骨架 | 已跟踪 | 脚本、方法文档、配置模板、虚构对照稿、空结构 schema 与离线测试 |
| 本地授权语料 | `.gitignore` 排除 | 经作者确认可保存和分析的文章正文、索引、缓存、编辑画像、投稿台账 |
| 作者成果 | 可选、本地私有 | 作者本人已发表文章与迁移练习；不会被默认提交 |

公开仓库不包含第三方媒体文章全文、真实投稿与退稿记录、编辑画像、个人发表编号或运行缓存。`data/examples/` 只演示字段结构；真实材料放入 `skills/news-commentary-writing/data/` 后不会进入 Git。`find_exemplars.py --pure-text` 只读取用户本地配置且已经获得授权的文件。

## 工程约束

- Python 3.10+，全部脚本与测试只使用标准库。
- Linux 与 Windows 均使用显式 UTF-8 文件读写；配置内相对路径按配置文件所在目录解析。
- 离线测试不访问网络，也不依赖真实语料。
- GitHub Actions 在 Ubuntu 的 Python 3.10 与 3.12 矩阵上运行全部 `unittest` 和示例冒烟命令。
- 发布前回归测试会扫描仓库中的个人编号、姓名、联系方式、长十六进制标识、本机绝对路径、特定媒体/栏目残留及 README 失效链接。

## 许可证

本项目采用 [MIT License](LICENSE)。
