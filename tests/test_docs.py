from __future__ import annotations

import re
import unittest
from pathlib import Path

from _helpers import REPO_ROOT


LINK_PATTERN = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
INVISIBLE_CODEPOINTS = set(range(0x200B, 0x2010)) | set(range(0x202A, 0x202F))
INVISIBLE_CODEPOINTS |= set(range(0x2060, 0x2070)) | {0xFEFF}


class DocumentationTests(unittest.TestCase):
    def test_readmes_have_no_invisible_unicode(self):
        for name in ("README.md", "README_EN.md"):
            text = (REPO_ROOT / name).read_text(encoding="utf-8")
            found = sorted({ord(char) for char in text if ord(char) in INVISIBLE_CODEPOINTS})
            self.assertEqual(found, [], f"{name} contains invisible Unicode: {found}")

    def test_all_relative_markdown_links_exist(self):
        missing = []
        for name in ("README.md", "README_EN.md"):
            path = REPO_ROOT / name
            text = path.read_text(encoding="utf-8")
            for raw_target in LINK_PATTERN.findall(text):
                target = raw_target.strip("<>")
                if (
                    target.startswith(("http://", "https://", "mailto:", "#"))
                    or target.startswith("{{")
                ):
                    continue
                relative = target.split("#", 1)[0].split("?", 1)[0]
                if relative and not (path.parent / relative).resolve().exists():
                    missing.append(f"{name}: {raw_target}")
        self.assertEqual(missing, [])

    def test_public_readmes_include_required_sections(self):
        chinese = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        english = (REPO_ROOT / "README_EN.md").read_text(encoding="utf-8")
        for marker in (
            "flowchart LR",
            "config.example.json",
            "examples/commentary_draft.txt",
            "examples/commentary_revised.txt",
            "Codex",
            "Claude Code",
            "Antigravity",
            "Cursor",
            "MIT License",
        ):
            self.assertIn(marker, chinese)
            self.assertIn(marker, english)


if __name__ == "__main__":
    unittest.main()
