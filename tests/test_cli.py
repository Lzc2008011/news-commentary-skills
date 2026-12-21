from __future__ import annotations

import unittest

from _helpers import SCRIPTS, run_script


SCRIPT_NAMES = [
    "hot_radar.py",
    "radar_check.py",
    "build_corpus_v5.py",
    "build_corpus_v6.py",
    "find_exemplars.py",
    "style_check.py",
]


class CliTests(unittest.TestCase):
    def test_all_scripts_compile_as_python(self):
        for name in SCRIPT_NAMES:
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                compile(source, str(SCRIPTS / name), "exec")

    def test_all_scripts_help_exit_zero(self):
        for name in SCRIPT_NAMES:
            with self.subTest(script=name):
                result = run_script(name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())
                self.assertIn("--config", result.stdout)


if __name__ == "__main__":
    unittest.main()
