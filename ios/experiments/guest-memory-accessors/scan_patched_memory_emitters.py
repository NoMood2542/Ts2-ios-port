#!/usr/bin/env python3
"""Report raw guest-memory operations left in patched upstream emitter sources.

Formatter methods listed in OVERRIDDEN_METHODS are intentionally superseded by
the installed checked adapter. All other raw guest-memory expressions remain
unresolved and require an explicit patch or a reviewed exception.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
targets = (
    root / "tools/ios_guest_pcrecomp/lift32.py",
    root / "tools/ios_guest_pcrecomp/lift32_sse.py",
    root / "tools/liftlib.py",
    root / "tools/sse_ext.py",
)
OVERRIDDEN_METHODS = {"_mm_read", "_mm_write", "_fmt_mem_read", "_fmt_mem_write"}
patterns = (
    re.compile(r"\bMEM(?:8|16|32|64|F|D)\s*\("),
    re.compile(r"\bADDR\s*\("),
    re.compile(r"\b(?:memcpy|memmove|memset)\s*\([^\n]*ADDR\s*\("),
    re.compile(r"\bfp_(?:ld|st)80\s*\([^\n]*ADDR\s*\("),
)
raw_total = 0
unpatched_total = 0
for path in targets:
    if not path.is_file():
        raise SystemExit(f"missing patched emitter source: {path}")
    current_method = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("def "):
            current_method = stripped[4:].split("(", 1)[0]
        if not stripped or stripped.startswith(("#", "//", "/*", "*")):
            continue
        if any(pattern.search(line) for pattern in patterns):
            raw_total += 1
            if current_method in OVERRIDDEN_METHODS:
                print(f"OVERRIDDEN {path}:{number}: {stripped}")
            else:
                print(f"UNPATCHED {path}:{number}: {stripped}")
                unpatched_total += 1
print(f"RAW_GUEST_MEMORY_HITS={raw_total}")
print(f"UNPATCHED_GUEST_MEMORY_HITS={unpatched_total}")
