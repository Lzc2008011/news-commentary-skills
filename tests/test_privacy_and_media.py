from __future__ import annotations

import os
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache"}


def repository_text_files():
    for root, directories, filenames in os.walk(REPO_ROOT):
        directories[:] = [name for name in directories if name not in SKIP_DIRS]
        for filename in filenames:
            path = Path(root) / filename
            try:
                yield path, path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue


class PrivacyAndMediaTests(unittest.TestCase):
    def test_forbidden_identifiers_and_local_paths_are_absent(self):
        literal_terms = [
            "刘" + "梓晨",
            "LZC" + "-",
            "rednet" + ".cn",
            "hlj." + "red" + "net." + "cn",
            "红" + "网",
            "红" + "辣椒",
            "青椒" + "融评",
            "青年" + "视角",
            "C:" + "\\Users\\",
            "D:" + "\\Workspace",
        ]
        hits = []
        for path, text in repository_text_files():
            for term in literal_terms:
                if term in text:
                    hits.append(f"{path.relative_to(REPO_ROOT)} contains forbidden token #{literal_terms.index(term) + 1}")
        self.assertEqual(hits, [])

    def test_phone_email_and_notion_like_ids_are_absent(self):
        patterns = [
            ("phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
            (
                "email",
                re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
            ),
            ("hex-id", re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", re.I)),
        ]
        hits = []
        for path, text in repository_text_files():
            for label, pattern in patterns:
                if pattern.search(text):
                    hits.append(f"{path.relative_to(REPO_ROOT)} matched {label}")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
