#!/usr/bin/env python3
"""Report raw guest-memory operations left in patched upstream emitter sources.

This is an audit aid, not proof of complete generated-code coverage. It scans
emitter code after the guarded patch pipeline and reports source lines that
could still bypass the checked guest-memory ABI.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
targets = (
    root / "reference/pcrecomp/tools/lift/lift32.py",
    root / "tools/liftlib.py",
    root / "tools/sse_ext.py",
)
patterns = (
    re.compile(r"\\bMEM(?:8|16|32|64|F|D)\\s*\\("),
    re.compile(r"\\bADDR\\s*\\("),
    re.compile(r"\\b(?:memcpy|memmove|memset)\\s*\\([^\\n]*ADDR\\s*\\("),
    re.compile(r"\\bfp_(?:ld|st)80\\s*\\([^\\n]*ADDR\\s*\\("),
)
total = 0
for path in targets:
    if not path.is_file():
        raise SystemExit(f"missing patched emitter source: {path}")
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "//", "/*", "*")):
            continue
        if any(pattern.search(line) for pattern in patterns):
            print(f"UNPATCHED {path}:{number}: {stripped}")
            total += 1
print(f"RAW_GUEST_MEMORY_HITS={total}")
