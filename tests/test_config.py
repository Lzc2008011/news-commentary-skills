from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import CONFIG_EXAMPLE, REPO_ROOT, SCRIPTS


sys.path.insert(0, str(SCRIPTS))
import commentary_config  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_neutral_fallback_without_config(self):
        with mock.patch.dict("os.environ", {"COMMENTARY_CONFIG": ""}):
            config = commentary_config.load_config()
        self.assertEqual(config["site"]["name"], "示例评论栏目")
        self.assertEqual(config["site"]["base_url"], "https://example.com")
        self.assertEqual(config["fetch_sources"][0]["url"], "https://example.com/hot")
        self.assertEqual(
            Path(commentary_config.get_path(config, "corpus_index")).parts[-2:],
            ("data", "corpus_active_v6.json"),
        )

    def test_custom_config_merges_and_resolves_relative_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_path = root / "custom.json"
            config_path.write_text(
                json.dumps(
                    {
                        "site": {"name": "自定义栏目"},
                        "style": {"max_title_chars": 18},
                        "paths": {"corpus_index": "fixtures/index.json"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            config = commentary_config.load_config(str(config_path))
            self.assertEqual(config["site"]["name"], "自定义栏目")
            self.assertEqual(config["site"]["base_url"], "https://example.com")
            self.assertEqual(config["style"]["max_title_chars"], 18)
            self.assertEqual(config["style"]["min_chars"], 750)
            self.assertEqual(
                commentary_config.get_path(config, "corpus_index"),
                str(root / "fixtures" / "index.json"),
            )

    def test_example_config_is_valid_json_with_neutral_placeholders(self):
        config = json.loads(CONFIG_EXAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(config["site"]["name"], "示例评论栏目")
        self.assertIn("https://example.com/commentary", config["site"]["sources"][0]["url"])
        self.assertIn("weights", config["editor_camps"])
        self.assertEqual(REPO_ROOT.name, "news-commentary-skills")


if __name__ == "__main__":
    unittest.main()
