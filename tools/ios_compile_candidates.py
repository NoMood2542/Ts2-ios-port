#!/usr/bin/env python3
"""Best-effort iOS ARM64 syntax probe for manifest 'reuse' host candidates.

Failures are recorded, not hidden or treated as proof that the full engine
cannot build. This probe is deliberately not a link or runtime test.
"""
from __future__ import annotations
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"
MANIFEST = Path("ios-source-manifest.json")
OUT = Path("ios-host-compile-candidates.json")

def main():
    manifest = json.loads(MANIFEST.read_text())
    sdk = subprocess.check_output(
        ["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True
    ).strip()
    command = [
        "xcrun", "--sdk", "iphoneos", "clang",
        "-target", "arm64-apple-ios16.0", "-isysroot", sdk,
        "-ffixed-x18", "-DVOID_GUEST_SEGMENTED=0", "-DRECOMP_TRACE",
        "-std=gnu11", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
        "-fsyntax-only",
    ]
    includes = [
        "android/host", "android/runtime", "android/launcher/native",
        "android/render", "android/texconv", "reference/dlmalloc",
        "reference/mojoshader", "reference/astcenc/Source", "reference/etcpak",
    ]
    for item in includes:
        command += ["-I", str(UPSTREAM / item)]

    candidates = [
        row for row in manifest["entries"]
        if row["layer"] == "host"
        and row["classification"] in ("reuse", "adapt")
        and not row["path"].startswith("android/host/d3d9_")
        and row["path"] not in ("android/host/d3dx9.c", "android/host/audio.c")
    ]
    results = []
    for row in candidates:
        source = UPSTREAM / row["path"]
        proc = subprocess.run(command + [str(source)], text=True, capture_output=True)
        results.append({
            "path": row["path"],
            "manifest_classification": row["classification"],
            "result": "PASS" if proc.returncode == 0 else "FAIL",
            "exit_code": proc.returncode,
            "diagnostic": (proc.stderr or proc.stdout)[-12000:],
        })
        print(f"{results[-1]['result']}: {row['path']}", flush=True)
        if proc.returncode:
            print(results[-1]["diagnostic"][-2500:], flush=True)

    passed = sum(row["result"] == "PASS" for row in results)
    failed = len(results) - passed
    output = {
        "target": "arm64-apple-ios16.0",
        "scope": "host translation-unit syntax checks after guarded Darwin patching; excludes GLES 3.2 D3D9 backend requiring renderer replacement; no link, generated game code, app, IPA or device test",
        "candidate_count": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }
    OUT.write_text(json.dumps(output, indent=2) + "\n")
    print(f"IOS_HOST_CANDIDATES: {passed} passed, {failed} failed", flush=True)
    # This is an evidence-gathering step. Preserve the report even when some
    # candidates need Darwin adaptation; do not turn partial progress green.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
