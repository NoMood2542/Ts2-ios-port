#!/usr/bin/env python3
"""Locate the real upstream lifter formatter contract; fail if unresolved."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "vendor/upstream")
needles = ("_fmt_mem_addr", "_fmt_mem_read", "_fmt_mem_write", "_fmt_read", "_fmt_write")
hits = []
for path in root.rglob("*.py"):
    if ".git" in path.parts or "__pycache__" in path.parts:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    found = [name for name in needles if re.search(r"def\\s+" + re.escape(name) + r"\\s*\\(", text)]
    if found:
        for i, line in enumerate(text.splitlines(), 1):
            if any(re.search(r"def\\s+" + re.escape(name) + r"\\s*\\(", line) for name in needles):
                hits.append((str(path.relative_to(root)), i, line.strip()))
if not hits:
    print("FAIL: no actual upstream Python formatter definitions found")
    sys.exit(2)
for path, line, code in hits:
    print(f"{path}:{line}: {code}")
