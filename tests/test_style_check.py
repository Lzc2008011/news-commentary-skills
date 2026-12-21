from __future__ import annotations

import copy
import json
import sys
import unittest

from _helpers import CONFIG_EXAMPLE, REPO_ROOT, SCRIPTS, run_script


sys.path.insert(0, str(SCRIPTS))
import commentary_config  # noqa: E402
import style_check  # noqa: E402


class StyleCheckTests(unittest.TestCase):
    def _json_result(self, path: str) -> dict:
        result = run_script(
            "style_check.py",
            "--config",
            CONFIG_EXAMPLE,
            "--json",
            REPO_ROOT / "examples" / path,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_draft_and_revised_examples_have_expected_contrast(self):
        draft = self._json_result("commentary_draft.txt")
        revised = self._json_result("commentary_revised.txt")
        self.assertEqual(draft["status"], "WARN")
        self.assertEqual(revised["status"], "PASS")
        self.assertGreater(draft["metrics"]["hard_jargon_cnt"], 0)
        self.assertGreater(draft["metrics"]["soft_jargon_cnt"], 0)
        self.assertGreaterEqual(draft["metrics"]["em_dash_cnt"], 2)
        self.assertTrue(any("尾句模板" in warning for warning in draft["warns"]))
        self.assertEqual(revised["warns"], [])
        self.assertLess(revised["metrics"]["sent_mean"], draft["metrics"]["sent_mean"])

    def test_configurable_region_redline_can_fail_a_draft(self):
        config = copy.deepcopy(commentary_config.load_config())
        config["redlines"]["forbidden_regions"] = ["测试属地"]
        config["redlines"]["negative_terms"] = ["重大失职"]
        style_check.configure(config)
        result = style_check.evaluate(
            "一项公共规则需要解释",
            ["测试属地发生重大失职，相关规则却没有及时公开。"],
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("配置属地红线" in failure for failure in result["fails"]))

    def test_commentary_source_rule_is_configurable(self):
        config = copy.deepcopy(commentary_config.load_config())
        config["style"]["commentary_source_labels"] = ["测试评论栏目"]
        style_check.configure(config)
        result = style_check.evaluate(
            "一项公共规则需要解释",
            ["测试评论栏目认为，这件事需要继续核查。"],
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("评论来源提醒" in failure for failure in result["fails"]))


if __name__ == "__main__":
    unittest.main()
