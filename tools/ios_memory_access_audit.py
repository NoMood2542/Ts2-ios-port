#!/usr/bin/env python3
"""Inventory raw guest-memory access sites in the pinned upstream checkout.

This is a static migration aid, not a protection or compatibility verdict.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path("upstream")
OUT = Path("ios-memory-access-audit.json")
SCOPES = (Path("android/host"), Path("android/runtime"), Path("generated"))
PATTERNS = {
    "mem_lvalue": re.compile(r"\bMEM(?:8|16|32|64|F|D)\s*\("),
    "raw_guest_pointer": re.compile(r"\bGPTR\s*\("),
    "address_translation": re.compile(r"\bADDR\s*\("),
    "bulk_copy_or_scan": re.compile(r"\b(?:memcpy|memmove|memset|memcmp|memchr|strlen)\s*\("),
}


def main() -> None:
    files = sorted({p for scope in SCOPES if scope.exists() for p in scope.rglob("*") if p.suffix in {".c", ".h", ".cpp", ".inc"}})
    generated_files = [p for p in files if p.is_relative_to(ROOT / "generated")]
    rows = []
    totals: Counter[str] = Counter()
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        counts: Counter[str] = Counter()
        sites = []
        for number, line in enumerate(lines, 1):
            for kind, pattern in PATTERNS.items():
                if pattern.search(line):
                    counts[kind] += 1
                    totals[kind] += 1
                    sites.append({"line": number, "kind": kind, "text": line.strip()[:240]})
        if sites:
            rows.append({"path": path.as_posix(), "counts": dict(counts), "sites": sites})

    report = {
        "scope": "static occurrence inventory for guest-memory access redesign; not a runtime protection verdict",
        "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
        "scanned_roots": [p.as_posix() for p in SCOPES],
        "generated_sources": {
            "root_present": (ROOT / "generated").is_dir(),
            "source_file_count": len(generated_files),
            "status": "scanned" if generated_files else "not generated in this audit build",
        },
        "totals": dict(totals),
        "files": rows,
        "limitations": [
            "Occurrences are lexical and may include declarations, comments, or unrelated host buffers.",
            "The report does not infer read versus write semantics for MEM lvalues.",
            "Generated lifted sources are scanned when upstream/generated exists; this audit workflow does not lift proprietary game binaries.",
        ],
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"totals": report["totals"], "files_with_sites": len(rows), "output": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()
