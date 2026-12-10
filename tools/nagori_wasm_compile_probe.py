#!/usr/bin/env python3
"""Compile-only Emscripten probe for locally generated Sims 2 Legacy C.

Run from a checkout of phys-winner/pc_decomp_ts2:
  python nagori_wasm_compile_probe.py --upstream-root /path/to/pc_decomp_ts2

This does not link an engine, implement guest memory, or create a Nagori ZIP.
Game binaries and generated C remain local and are never copied into this repository.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

UPSTREAM_COMMIT = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
EXPECTED_IMAGES = {
    "Sims2EP9": "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88",
    "ijl15": "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inside(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"path escapes upstream root: {candidate}")
    return resolved


def make_wasm_header(source: str) -> str:
    """Make a compile-only header copy; this is NOT a guest-memory implementation."""
    old_guard = (
        "#if defined(_MSC_VER) || (!defined(__aarch64__) && !defined(__arm__) && \\\n"
        "    !(defined(VOID_DESKTOP_TEST) && defined(__linux__) && defined(__x86_64__)))"
    )
    if old_guard not in source:
        raise ValueError("unrecognized recomp_types.h architecture guard; refusing unsafe patch")
    source = source.replace(old_guard, "#if defined(_MSC_VER) || !defined(__wasm32__)", 1)

    old_arm = (
        "#elif defined(__arm__)\n"
        "#ifndef VOID_GUEST_BASE\n"
        "#define VOID_GUEST_BASE 0ull\n"
        "#endif\n"
        "#define VOID_GUEST_SPAN 0ull\n"
        "#define VOID_GUEST_SEGMENTED 1\n"
        "#endif"
    )
    new_wasm = (
        "#elif defined(__arm__)\n"
        "#ifndef VOID_GUEST_BASE\n"
        "#define VOID_GUEST_BASE 0ull\n"
        "#endif\n"
        "#define VOID_GUEST_SPAN 0ull\n"
        "#define VOID_GUEST_SEGMENTED 1\n"
        "#elif defined(__wasm32__)\n"
        "#ifndef VOID_GUEST_BASE\n"
        "#define VOID_GUEST_BASE 0ull\n"
        "#endif\n"
        "#define VOID_GUEST_SPAN 0ull\n"
        "#define VOID_GUEST_SEGMENTED 1\n"
        "#endif"
    )
    if old_arm not in source:
        raise ValueError("unrecognized recomp_types.h guest-memory selector; refusing unsafe patch")
    return source.replace(old_arm, new_wasm, 1)


def collect_inputs(root: Path) -> tuple[list[tuple[str, Path]], dict[str, str]]:
    root = root.resolve()
    config_path = inside(root, root / "port.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    modules = {m.get("name"): m for m in config.get("modules", [])}
    sources: list[tuple[str, Path]] = []
    image_hashes: dict[str, str] = {}

    for name, expected in EXPECTED_IMAGES.items():
        module = modules.get(name)
        if not module:
            raise ValueError(f"port.json is missing module {name}")
        if module.get("sha256", "").lower() != expected:
            raise ValueError(f"port.json hash pin mismatch for {name}")
        image = inside(root, root / module["file"])
        if not image.is_file():
            raise ValueError(f"missing local game image: {module['file']}")
        actual = sha256_file(image)
        if actual != expected:
            raise ValueError(f"game image hash mismatch for {name}: {actual}")
        image_hashes[name] = actual

        prefix = module.get("prefix")
        if not prefix or "/" in prefix or "\\" in prefix:
            raise ValueError(f"invalid generated prefix for {name}")
        generated = inside(root, root / "generated" / f"{prefix}-x86")
        report_path = inside(root, generated / "report.json")
        if not report_path.is_file():
            raise ValueError(f"missing generated report: {report_path}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("sha256") != expected:
            raise ValueError(f"{name} generated report does not match the pinned image")
        listed = report.get("sources")
        if not isinstance(listed, list) or not listed:
            raise ValueError(f"{name} report has no generated C sources")
        header = inside(root, generated / f"{prefix}_funcs.h")
        if not header.is_file():
            raise ValueError(f"missing generated module header: {header}")
        for item in listed:
            rel = Path(item)
            if rel.is_absolute() or ".." in rel.parts or rel.suffix != ".c":
                raise ValueError(f"unsafe generated source entry: {item}")
            source = inside(root, generated / rel)
            if not source.is_file():
                raise ValueError(f"missing generated C source: {source}")
            sources.append((name, source))

    dispatch = inside(root, root / "generated" / "dispatch" / "recomp_dispatch.c")
    if not dispatch.is_file():
        raise ValueError("missing generated/dispatch/recomp_dispatch.c")
    sources.append(("dispatch", dispatch))
    return sources, image_hashes


def run_probe(args: argparse.Namespace) -> int:
    root = Path(args.upstream_root).resolve()
    output = Path(args.output).resolve()
    if output.is_relative_to((root / "original").resolve()):
        raise ValueError("probe output must not be written inside the original game directory")
    git = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], text=True, capture_output=True, check=False)
    if git.returncode or git.stdout.strip() != UPSTREAM_COMMIT:
        raise ValueError(f"upstream checkout must be pinned at {UPSTREAM_COMMIT}; found {git.stdout.strip() or git.stderr.strip()}")
    upstream_head = git.stdout.strip()
    output.mkdir(parents=True, exist_ok=True)
    logs = output / "logs"
    objects = output / "objects"
    include = output / "include"
    for folder in (logs, objects, include):
        folder.mkdir(parents=True, exist_ok=True)

    compiler = shutil.which(args.emcc) if os.path.sep not in args.emcc else args.emcc
    if not compiler or not Path(compiler).is_file():
        raise ValueError(f"Emscripten compiler not found: {args.emcc}")
    version = subprocess.run([compiler, "--version"], text=True, capture_output=True, check=False)
    if version.returncode:
        raise ValueError(f"cannot query Emscripten compiler: {version.stderr}")

    sources, image_hashes = collect_inputs(root)
    runtime_header = inside(root, root / "android" / "runtime" / "recomp_types.h")
    original_header = runtime_header.read_text(encoding="utf-8")
    shim = make_wasm_header(original_header)
    shim_path = include / "recomp_types.h"
    shim_path.write_text(shim, encoding="utf-8", newline="\n")

    flags = [
        "-std=gnu11", "-O0", "-g0", "-fno-strict-aliasing", "-fwrapv",
        "-ffp-contract=off", "-fno-math-errno", "-ffunction-sections",
        "-fvisibility=hidden", "-DRECOMP_GENERATED_CODE", "-DRECOMP_LOCAL_REGS",
        "-DRECOMP_PLAIN_MEMORY", f"-I{include}", f"-I{root / 'android' / 'runtime'}",
    ]

    def compile_one(index: int, module: str, source: Path) -> dict:
        obj = objects / f"{index:05d}_{module}_{source.stem}.o"
        log = logs / f"{index:05d}_{module}_{source.stem}.log"
        command = [compiler, *flags, "-c", str(source), "-o", str(obj)]
        started = time.monotonic()
        result = subprocess.run(command, cwd=root, text=True, capture_output=True, check=False)
        elapsed = round(time.monotonic() - started, 3)
        diagnostic = (result.stdout or "") + (result.stderr or "")
        log.write_text(diagnostic, encoding="utf-8")
        return {
            "module": module,
            "source": source.relative_to(root).as_posix(),
            "source_sha256": sha256_file(source),
            "object": str(obj) if result.returncode == 0 else None,
            "returncode": result.returncode,
            "seconds": elapsed,
            "log": str(log),
            "diagnostic_excerpt": diagnostic[-3000:],
            "command": command,
        }

    results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(compile_one, i, module, source)
            for i, (module, source) in enumerate(sources)
        ]
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            results.append(row)
            if row["returncode"]:
                print(f"FAIL {row['source']} (see {row['log']})", flush=True)
            else:
                print(f"PASS {row['source']}", flush=True)
    results.sort(key=lambda row: row["source"])

    nm = shutil.which(args.llvm_nm) if args.llvm_nm else shutil.which("llvm-nm")
    unresolved: set[str] = set()
    nm_status = "NOT_AVAILABLE"
    if nm:
        nm_status = "PASS"
        for row in results:
            if not row["object"]:
                continue
            scan = subprocess.run([nm, "-u", row["object"]], text=True, capture_output=True, check=False)
            if scan.returncode:
                nm_status = "PARTIAL"
                row["nm_diagnostic"] = scan.stderr[-1000:]
                continue
            for line in scan.stdout.splitlines():
                parts = line.split()
                if parts:
                    unresolved.add(parts[-1])

    manifest = {
        "schema": "nagori-wasm-compile-probe-v1",
        "status": "COMPILE_PASS" if all(r["returncode"] == 0 for r in results) else "COMPILE_FAIL",
        "upstream_commit_expected": UPSTREAM_COMMIT,
        "upstream_head": upstream_head,
        "images_sha256": image_hashes,
        "compiler": compiler,
        "compiler_version": (version.stdout or version.stderr).strip(),
        "target": "wasm32-unknown-emscripten",
        "shim_sha256": sha256_file(shim_path),
        "source_count": len(results),
        "compiled_count": sum(r["returncode"] == 0 for r in results),
        "failed_count": sum(r["returncode"] != 0 for r in results),
        "link_performed": False,
        "playable_engine": False,
        "unresolved_symbol_scan": nm_status,
        "unresolved_symbols": sorted(unresolved),
        "sources": results,
    }
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Probe: {manifest['status']} ({manifest['compiled_count']}/{manifest['source_count']}); manifest: {manifest_path}")
    return 0 if manifest["status"] == "COMPILE_PASS" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream-root", required=True, help="local pc_decomp_ts2 checkout with generated Legacy C")
    parser.add_argument("--output", default="nagori-wasm-probe", help="output directory (outside the game install)")
    parser.add_argument("--emcc", default="emcc", help="Emscripten compiler executable")
    parser.add_argument("--llvm-nm", default=None, help="optional llvm-nm executable")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, os.cpu_count() or 2)))
    args = parser.parse_args()
    if not 1 <= args.jobs <= 16:
        parser.error("--jobs must be between 1 and 16")
    try:
        return run_probe(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
