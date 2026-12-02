#!/usr/bin/env python3
"""Package the iOS host + renderer object graph without proprietary game code."""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

def run(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
    if proc.returncode:
        raise SystemExit(
            f"command failed ({proc.returncode}): {' '.join(args)}\n"
            f"{proc.stdout[-4000:]}\n{proc.stderr[-8000:]}"
        )
    return proc.stdout

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-objects", type=Path, required=True)
    ap.add_argument("--renderer-objects", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()

    host = sorted(args.host_objects.glob("*.o"))
    renderer = sorted((args.renderer_objects / "objects").glob("*.o"))
    mojo_archive = args.renderer_objects / "libS2MojoShader.a"
    if len(host) != 47:
        raise SystemExit(f"expected 47 iOS host objects, found {len(host)}")
    if len(renderer) != 25:
        raise SystemExit(f"expected 25 iOS D3D9/Vulkan/audio objects, found {len(renderer)}")
    if not mojo_archive.is_file():
        raise SystemExit(f"missing MojoShader archive: {mojo_archive}")

    extract_dir = args.output.parent / "mojoshader-extract"
    extract_dir.mkdir(parents=True, exist_ok=True)
    run(["xcrun", "ar", "-x", str(mojo_archive.resolve())], cwd=extract_dir)
    mojo_objects = sorted(extract_dir.glob("*.o"))
    if len(mojo_objects) != 9:
        raise SystemExit(f"expected 9 extracted MojoShader objects, found {len(mojo_objects)}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    all_objects = host + renderer + mojo_objects
    run(["xcrun", "libtool", "-static", "-o", str(args.output.resolve()),
         *[str(p.resolve()) for p in all_objects]])

    defined_text = run(["xcrun", "nm", "-gU", str(args.output.resolve())])
    undefined_text = run(["xcrun", "nm", "-u", str(args.output.resolve())])
    defined = set()
    for line in defined_text.splitlines():
        parts = line.split()
        if parts:
            sym = parts[-1]
            if sym.startswith("_"):
                defined.add(sym)
    undefined_references = sorted({line.split()[-1] for line in undefined_text.splitlines()
                                  if line.split() and line.split()[-1].startswith("_")})
    undefined = sorted(set(undefined_references) - defined)

    required = {
        "void_game_main": "_void_game_main" in defined,
        "s2r_ios_renderer_init": "_s2r_ios_renderer_init" in defined,
        "void_input_mouse_move": "_void_input_mouse_move" in defined,
        "void_audio_open": "_void_audio_open" in defined,
        "s2r_gles_backend_disabled": "_s2r_gles_backend" in defined,
        "d3d_process_inputs": "_d3d_process_inputs" in defined,
        "d3d_process_inputs_done": "_d3d_process_inputs_done" in defined,
    }
    if not all(required.values()):
        missing = [name for name, present in required.items() if not present]
        raise SystemExit(f"engine archive missing required definitions: {missing}")
    if "_main" in defined:
        raise SystemExit("CLI _main leaked into the UIKit engine archive")

    prefix_counts = collections.Counter()
    for sym in undefined:
        clean = sym.lstrip("_")
        prefix = clean.split("_", 1)[0] if "_" in clean else clean
        prefix_counts[prefix] += 1

    report = {
        "target": "arm64-apple-ios16.0",
        "scope": "static host/renderer archive only; no generated game C corpus and no final executable link",
        "host_object_count": len(host),
        "renderer_object_count": len(renderer),
        "mojoshader_object_count": len(mojo_objects),
        "total_object_count": len(all_objects),
        "archive": str(args.output),
        "archive_bytes": args.output.stat().st_size,
        "archive_sha256": sha256(args.output),
        "required_symbols": required,
        "cli_main_absent": True,
        "undefined_symbol_reference_count": len(undefined_references),
        "unresolved_external_symbol_count": len(undefined),
        "unresolved_external_symbol_prefix_counts": dict(prefix_counts.most_common(30)),
        "unresolved_external_symbols_sample": undefined[:200],
        "separate_link_dependencies": [
            "libS2Glslang.a (41-object static archive)",
            "MoltenVK iOS ARM64 static XCFramework"
        ],
        "missing_by_design": [
            "generated Sims2EP9 guest C corpus from the user-owned Steam Legacy Collection executable and ijl15.dll",
            "UIKit/Metal/RemoteIO app adapters are linked by the app target"
        ],
        "result": "PASS"
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    Path("build/ios-engine-defined-symbols.txt").write_text(defined_text, encoding="utf-8")
    Path("build/ios-engine-undefined-symbol-references.txt").write_text(undefined_text, encoding="utf-8")
    Path("build/ios-engine-external-symbols.txt").write_text(chr(10).join(undefined) + chr(10), encoding="utf-8")
    print(f"PASS: packaged {len(all_objects)} ARM64 objects into {args.output}")
    print(f"PASS: required symbols {required}; {len(undefined)} external symbols remain after archive resolution")
    print(f"PASS: archive SHA-256 {report['archive_sha256']}")

if __name__ == "__main__":
    main()
