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
        "-ffixed-x18", "-DVOID_IOS_APP=1", "-DVOID_GUEST_SEGMENTED=0", "-DRECOMP_TRACE", "-DGLES_SILENCE_DEPRECATION=1",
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
        source_command = command + (["-D_XOPEN_SOURCE=700", "-D_DARWIN_C_SOURCE=1"] if row["path"] == "android/host/threads.c" else [])
        proc = subprocess.run(
            source_command + ["-c", str(source), "-o", str(object_path)],
            text=True, capture_output=True
        )
        success = proc.returncode == 0 and object_path.is_file()
        symbol_check = None
        if success and row["path"] == "android/host/main.c":
            nm = subprocess.run(["xcrun", "nm", "-gU", str(object_path)],
                text=True, capture_output=True)
            symbols = {line.split()[-1] for line in nm.stdout.splitlines() if line.split()}
            symbol_check = {"void_game_main": "_void_game_main" in symbols,
                            "no_cli_main": "_main" not in symbols}
            success = nm.returncode == 0 and all(symbol_check.values())
        elif success and row["path"] == "android/host/sims2_resource.c":
            nm = subprocess.run(["xcrun", "nm", "-gU", str(object_path)],
                text=True, capture_output=True)
            symbols = {line.split()[-1] for line in nm.stdout.splitlines() if line.split()}
            symbol_check = {"resource_native_fallback": "_sub_A09AC040_native" in symbols}
            success = nm.returncode == 0 and all(symbol_check.values())
        if success and row["path"] == "android/host/script.c":
            nm = subprocess.run(["xcrun", "nm", "-g", str(object_path)],
                text=True, capture_output=True)
            symbols = {line.split()[-1] for line in nm.stdout.splitlines() if line.split()}
            symbol_check = {
                "no_llvm_profile_runtime_import": "___llvm_profile_write_file" not in symbols,
            }
            success = nm.returncode == 0 and all(symbol_check.values())
        if success and row["path"] == "android/host/threads.c":
            nm = subprocess.run(["xcrun", "nm", "-a", str(object_path)],
                text=True, capture_output=True)
            undefined = subprocess.run(["xcrun", "nm", "-u", str(object_path)],
                text=True, capture_output=True)
            symbol_check = {
                "darwin_signal_handler_compiled": "_ios_hold_sample_handler" in nm.stdout,
                "periodic_cpu_signal_handler_compiled": "_ios_cpu_sample_handler" in nm.stdout,
                "periodic_cpu_worker_compiled": "_ios_cpu_sample_worker" in nm.stdout,
                "pthread_kill_imported": "_pthread_kill" in undefined.stdout,
                "darwin_stack_bounds_imported": "_pthread_get_stackaddr_np" in undefined.stdout and
                                                "_pthread_get_stacksize_np" in undefined.stdout,
            }
            success = nm.returncode == 0 and undefined.returncode == 0 and all(symbol_check.values())
        if success and row["path"] == "android/host/iostat.c":
            nm = subprocess.run(["xcrun", "nm", "-g", str(object_path)],
                text=True, capture_output=True)
            symbols = {line.split()[-1] for line in nm.stdout.splitlines() if line.split()}
            required_diag = {
                "cleanup_diag_set_caller": "_s2_cleanup_diag_set_caller",
                "cleanup_diag_enter": "_s2_cleanup_diag_enter",
                "cleanup_diag_progress": "_s2_cleanup_diag_progress",
                "cleanup_diag_callback_begin": "_s2_cleanup_diag_callback_begin",
                "cleanup_diag_callback_end": "_s2_cleanup_diag_callback_end",
                "cleanup_diag_helper_begin": "_s2_cleanup_diag_helper_begin",
                "cleanup_diag_helper_end": "_s2_cleanup_diag_helper_end",
                "cleanup_diag_exit": "_s2_cleanup_diag_exit",
            }
            symbol_check = {name: symbol in symbols for name, symbol in required_diag.items()}
            success = nm.returncode == 0 and all(symbol_check.values())
        result = {
            "source": row["path"],
            "manifest_classification": row["classification"],
            "result": "PASS" if success else "FAIL",
            "exit_code": proc.returncode,
            "object": object_path.as_posix() if success else None,
            "object_bytes": object_path.stat().st_size if success else None,
            "object_sha256": sha256(object_path) if success else None,
            "symbol_check": symbol_check,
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
        "scope": "iOS ARM64 upstream host object compilation with VOID_IOS_APP; no link or runtime validation",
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
