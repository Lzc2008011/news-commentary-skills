from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "skills" / "news-commentary-writing"
SCRIPTS = SKILL_ROOT / "scripts"
CONFIG_EXAMPLE = SKILL_ROOT / "config.example.json"


def script_path(name: str) -> Path:
    return SCRIPTS / name


def run_script(name: str, *args: str, env: dict | None = None, cwd: Path | None = None):
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(script_path(name)),
        *map(str, args),
    ]
    process_env = os.environ.copy()
    if env:
        process_env.update(env)
    return subprocess.run(
        command,
        cwd=str(cwd or REPO_ROOT),
        env=process_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def write_config(directory: Path, overrides: dict | None = None) -> Path:
    config = json.loads(CONFIG_EXAMPLE.read_text(encoding="utf-8"))
    if overrides:
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(config.get(key), dict):
                config[key].update(value)
            else:
                config[key] = value
    destination = directory / "config.json"
    destination.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return destination
