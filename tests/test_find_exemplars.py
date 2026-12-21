from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _helpers import SKILL_ROOT, run_script, write_config


INDEX = SKILL_ROOT / "data" / "examples" / "corpus_active_v6.example.json"


class FindExemplarsTests(unittest.TestCase):
    def test_search_uses_offline_schema_example(self):
        result = run_script(
            "find_exemplars.py",
            "--index",
            INDEX,
            "--topic",
            "示例",
            "--top",
            "1",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("示例：网评标题示例", result.stdout)
        self.assertNotIn("未命中", result.stdout)

    def test_pure_text_falls_back_to_schema_excerpt(self):
        result = run_script(
            "find_exemplars.py",
            "--index",
            INDEX,
            "--topic",
            "示例",
            "--top",
            "1",
            "--pure-text",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("示例首段文本", result.stdout)

    def test_stats_reads_example_without_network(self):
        result = run_script("find_exemplars.py", "--index", INDEX, "--stats")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("共 1 篇", result.stdout)
        self.assertIn("结构笔记覆盖 = 1 篇", result.stdout)

    def test_config_flag_supplies_index_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = write_config(
                Path(temp_dir),
                {"paths": {"corpus_index": str(INDEX)}},
            )
            result = run_script(
                "find_exemplars.py",
                "--config",
                config_path,
                "--topic",
                "示例",
                "--top",
                "1",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("示例：网评标题示例", result.stdout)

    def test_environment_config_is_used_without_flag(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = write_config(
                Path(temp_dir),
                {"paths": {"corpus_index": str(INDEX)}},
            )
            result = run_script(
                "find_exemplars.py",
                "--topic",
                "示例",
                "--top",
                "1",
                env={"COMMENTARY_CONFIG": str(config_path)},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("示例：网评标题示例", result.stdout)


if __name__ == "__main__":
    unittest.main()
