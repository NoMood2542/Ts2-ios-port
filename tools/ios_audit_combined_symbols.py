#!/usr/bin/env python3
"""Audit cross-object symbol resolution for the iOS host and renderer inputs.

This is a symbol-set audit, not a final ld64 link. It subtracts definitions
provided by all supplied project objects/archives from their undefined globals
and reports the remaining platform/engine dependency boundary.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def symbols(path: Path) -> tuple[set[str], set[str]]:
    proc = subprocess.run(
        ["xcrun", "nm", "-g", str(path)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if proc.returncode:
        raise RuntimeError(f"nm failed for {path}: {proc.stderr[-4000:]}")
    defined: set[str] = set()
    undefined: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        kind, name = parts[-2], parts[-1]
        if kind == "U":
            undefined.add(name)
        elif len(kind) == 1 and kind not in ("-", "?"):
            defined.add(name)
    return defined, undefined


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host-objects", type=Path, required=True)
    parser.add_argument("--renderer", type=Path, required=True)
    parser.add_argument("--mojo", type=Path, required=True)
    parser.add_argument("--glslang", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    host = sorted(args.host_objects.glob("*.o"))
    if not host:
        raise SystemExit(f"no host objects found under {args.host_objects}")
    inputs = {
        "host": host,
        "renderer": [args.renderer],
        "mojoshader": [args.mojo],
        "glslang": [args.glslang],
    }
    for label, paths in inputs.items():
        for path in paths:
            if not path.is_file():
                raise SystemExit(f"missing {label} input: {path}")

    component_defined: dict[str, set[str]] = {}
    component_undefined: dict[str, set[str]] = {}
    for label, paths in inputs.items():
        defs: set[str] = set()
        undefs: set[str] = set()
        for path in paths:
            d, u = symbols(path)
            defs.update(d)
            undefs.update(u)
        component_defined[label] = defs
        component_undefined[label] = undefs

    all_defined = set().union(*component_defined.values())
    all_undefined = set().union(*component_undefined.values())
    external = sorted(all_undefined - all_defined)

    cross_resolution = {}
    for label, undefs in component_undefined.items():
        providers = set().union(*(
            defs for other, defs in component_defined.items() if other != label
        ))
        cross_resolution[label] = {
            "undefined_unique": len(undefs),
            "resolved_by_other_project_components": len(undefs & providers),
            "still_unresolved_after_all_project_components": len(undefs - all_defined),
        }

    report = {
        "target": "arm64-apple-ios16.0",
        "scope": "global symbol-set reconciliation across 47 upstream host objects, native renderer archive, and MojoShader archive; not a final executable link",
        "input_counts": {
            "host_objects": len(host),
            "renderer_archives": 1,
            "mojoshader_archives": 1,
            "glslang_archives": 1,
        },
        "component_symbol_counts": {
            label: {
                "defined_unique": len(component_defined[label]),
                "undefined_unique": len(component_undefined[label]),
            }
            for label in inputs
        },
        "cross_component_resolution": cross_resolution,
        "combined_defined_unique": len(all_defined),
        "combined_undefined_unique": len(all_undefined),
        "external_undefined_unique": len(external),
        "external_undefined_symbols": external,
        "caveat": "Remaining symbols may be supplied by Apple SDK frameworks, pinned third-party libraries not included in this set, or missing project/engine objects. A final ld64 link is still required.",
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "host_objects": len(host),
        "combined_defined_unique": len(all_defined),
        "combined_undefined_unique": len(all_undefined),
        "external_undefined_unique": len(external),
        "report": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
