#!/usr/bin/env python3
"""Locate actual pinned lifter formatter definitions in source and submodules."""
from pathlib import Path
import re
import sys

roots = [Path(x) for x in (sys.argv[1:] or ["vendor/upstream", "vendor/pcrecomp"])]
needles = ("_fmt_mem_addr", "_fmt_mem_read", "_fmt_mem_write", "_fmt_read", "_fmt_write")
hits = []
for root in roots:
    if not root.exists():
        continue
    for path in root.rglob("*.py"):
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(content.splitlines(), 1):
            for name in needles:
                if re.search(r"def\\s+" + re.escape(name) + r"\\s*\\(", line):
                    hits.append((str(path), number, line.strip()))
if not hits:
    print("FAIL: no formatter definitions found in searched pinned source trees")
    sys.exit(2)
for path, number, code in hits:
    print(f"{path}:{number}: {code}")
