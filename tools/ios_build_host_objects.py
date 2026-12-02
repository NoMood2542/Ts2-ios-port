#!/usr/bin/env python3
"""Compile selected, Darwin-patched upstream host sources to iOS ARM64 objects.

This is object-code generation only. It does not link the engine or include
generated Sims2EP9 code, the GLES 3.2 backend, Android audio, or Android app glue.
"""
from __future__ import annotations
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"
MANIFEST = Path("ios-source-manifest.json")
OUT = Path("build/ios-host-objects")
REPORT = Path("ios-host-object-report.json")

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()

def main():
    manifest = json.loads(MANIFEST.read_text())
    sdk = subprocess.check_output(
        ["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True
    ).strip()
    command = [
        "xcrun", "--sdk", "iphoneos", "clang",
        "-target", "arm64-apple-ios16.0", "-isysroot", sdk,
        "-ffixed-x18", "-DVOID_GUEST_SEGMENTED=0", "-DRECOMP_TRACE",
        "-std=gnu11", "-O2", "-fPIC", "-fvisibility=hidden",
        "-fno-strict-aliasing", "-fwrapv", "-ffp-contract=off",
        "-fno-math-errno", "-ffunction-sections", "-fdata-sections",
        "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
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
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for index, row in enumerate(candidates):
        source = UPSTREAM / row["path"]
        object_path = OUT / f"{index:03d}_{source.stem}.o"
        proc = subprocess.run(
            command + ["-c", str(source), "-o", str(object_path)],
            text=True, capture_output=True
        )
        success = proc.returncode == 0 and object_path.is_file()
        result = {
            "source": row["path"],
            "manifest_classification": row["classification"],
            "result": "PASS" if success else "FAIL",
            "exit_code": proc.returncode,
            "object": object_path.as_posix() if success else None,
            "object_bytes": object_path.stat().st_size if success else None,
            "object_sha256": sha256(object_path) if success else None,
            "diagnostic": (proc.stderr or proc.stdout)[-12000:],
        }
        results.append(result)
        print(f"{result['result']}: {row['path']}", flush=True)
        if not success:
            print(result["diagnostic"][-3000:], flush=True)

    passed = sum(row["result"] == "PASS" for row in results)
    failed = len(results) - passed
    report = {
        "target": "arm64-apple-ios16.0",
        "scope": "Darwin-patched upstream host object compilation only; no link or runtime validation",
        "candidate_count": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    print(f"IOS_HOST_OBJECTS: {passed} passed, {failed} failed", flush=True)
    if failed:
        raise SystemExit(1)

if __name__ == "__main__":
    raise SystemExit(main())
