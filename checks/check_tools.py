#!/usr/bin/env python3
"""Fail if a skill names a connector tool that is not in live-tools.txt."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = re.compile(r"`((?:get|list|find|create|update|delete|run|test|save|upload|prepare|request|finish)_[a-z_]+|whoami|disconnect)`")


def missing(root=ROOT):
    live = {
        line.strip()
        for line in (root / "checks/live-tools.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    return [
        (path.relative_to(root), name)
        for path in sorted((root / "plugins").rglob("*.md"))
        for name in sorted(set(TOOL.findall(path.read_text(encoding="utf-8"))) - live)
    ]


if __name__ == "__main__":
    bad = missing()
    for path, name in bad:
        print(f"{path}: `{name}` is not a live tool")
    sys.exit(1 if bad else print("All tools named in skills are live."))
