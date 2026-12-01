#!/usr/bin/env python3
"""Apply narrowly-scoped Darwin compatibility edits to the pinned upstream checkout.

This modifies only the ephemeral Actions checkout, never the upstream repository.
Every edit is guarded by an exact-match assertion so upstream drift fails closed.
"""
from pathlib import Path
import json
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")
path = root / "android/host/memory.c"
source = path.read_text(encoding="utf-8")
changes = []

old = "#include <sys/prctl.h>\n"
new = "#if defined(__linux__)\n#include <sys/prctl.h>\n#endif\n"
if source.count(old) != 1:
    raise SystemExit("memory.c: expected exactly one unconditional sys/prctl.h include")
source = source.replace(old, new, 1)
changes.append("Guard Linux-only sys/prctl.h include")

anchor = "#include <sys/mman.h>\n"
addition = """#include <sys/mman.h>
/* Darwin has no MAP_NORESERVE; its VM policy already decides backing lazily. */
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
"""
if source.count(anchor) != 1:
    raise SystemExit("memory.c: expected exactly one sys/mman.h include")
source = source.replace(anchor, addition, 1)
changes.append("Define MAP_NORESERVE as a no-op when the platform does not provide it")

old_call = "if (!mincore(GPTR(first << 12), bytes, vec))"
new_call = "if (!mincore(GPTR(first << 12), bytes, (char *)vec))"
if source.count(old_call) != 1:
    raise SystemExit("memory.c: expected exactly one mincore call using vec")
source = source.replace(old_call, new_call, 1)
changes.append("Cast mincore residency vector to Darwin's required char pointer type")

path.write_text(source, encoding="utf-8", newline="\n")
report = {
    "scope": "ephemeral patch to pinned upstream checkout; not yet a complete Darwin memory port",
    "upstream_file": "android/host/memory.c",
    "changes": changes,
    "host_page_size_policy": "preserve upstream host_page grouping; 16 KiB subpage protection semantics remain a separate correctness gate",
}
Path("ios-memory-patch-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
