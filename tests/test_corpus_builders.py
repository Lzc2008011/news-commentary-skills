from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _helpers import run_script, write_config


BODY = "这是一段用于离线编译测试的公共议题评论正文，事实、判断与建议都采用示例文字。" * 24


class CorpusBuilderTests(unittest.TestCase):
    def _fixture(self, root: Path):
        data_dir = root / "data"
        data_dir.mkdir(parents=True)
        active_body = data_dir / "active.md"
        legacy_body = data_dir / "legacy.md"
        active_body.write_text(
            "---\ntitle: 示例公共议题评论\ndate: 2026-01-02\n---\n\n" + BODY,
            encoding="utf-8",
        )
        legacy_body.write_text(
            "---\ntitle: 旧样本\ndate: 2020-01-02\n---\n\n" + BODY,
            encoding="utf-8",
        )
        index_records = [
            {
                "id": "EX-ACTIVE",
                "cid": "00000001",
                "title": "示例公共议题评论",
                "date": "2026-01-02",
                "pub_time": "2026-01-02 09:00:00",
                "editor": "示例编辑",
                "column": "示例评论栏目",
                "author": "示例作者",
                "author_unit": "示例单位",
                "topic": "公共治理",
                "url": "https://example.com/commentary/1",
                "file_path": str(active_body),
                "polarity": "POSITIVE",
                "source_tier": "CURATED",
            },
            {
                "id": "EX-LEGACY",
                "cid": "00000002",
                "title": "旧样本",
                "date": "2020-01-02",
                "pub_time": "2020-01-02 09:00:00",
                "editor": "示例编辑",
                "column": "示例评论栏目",
                "file_path": str(legacy_body),
                "polarity": "POSITIVE",
            },
        ]
        (data_dir / "corpus_v3_index.json").write_text(
            json.dumps(index_records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (data_dir / "corpus_full_enriched.json").write_text("[]", encoding="utf-8")
        config_path = write_config(root)
        return data_dir, config_path

    def test_v5_and_v6_compile_in_temporary_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir, config_path = self._fixture(root)

            v5 = run_script("build_corpus_v5.py", "--config", config_path)
            self.assertEqual(v5.returncode, 0, v5.stderr)
            active_v5 = json.loads(
                (data_dir / "corpus_active_v5.json").read_text(encoding="utf-8")
            )
            legacy_v5 = json.loads(
                (data_dir / "corpus_legacy_archive.json").read_text(encoding="utf-8")
            )
            profiles = json.loads(
                (data_dir / "editor_profiles.json").read_text(encoding="utf-8")
            )
            self.assertEqual(len(active_v5), 1)
            self.assertEqual(len(legacy_v5), 1)
            self.assertEqual(active_v5[0]["editor_camp"], "analytical")
            self.assertIn("camp_weights", profiles)
            self.assertTrue((data_dir / "rejected_cases.jsonl").exists())
            self.assertEqual(
                (data_dir / "rejected_cases.jsonl").read_text(encoding="utf-8"),
                "",
            )

            v6 = run_script("build_corpus_v6.py", "--config", config_path)
            self.assertEqual(v6.returncode, 0, v6.stderr)
            active_v6 = json.loads(
                (data_dir / "corpus_active_v6.json").read_text(encoding="utf-8")
            )
            ledger = json.loads(
                (data_dir / "published_ledger.json").read_text(encoding="utf-8")
            )
            self.assertEqual(len(active_v6), 1)
            self.assertEqual(active_v6[0]["cid"], "00000001")
            self.assertTrue(active_v6[0]["is_priority_track"])
            self.assertEqual(len(ledger), 1)
            self.assertTrue(ledger[0]["in_structure_corpus"])

    def test_v6_fetch_is_opt_in(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _, config_path = self._fixture(root)
            result = run_script("build_corpus_v6.py", "--config", config_path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("本次抓取新增：0 篇", result.stdout)


if __name__ == "__main__":
    unittest.main()
