#!/usr/bin/env python3
"""Apply upstream NATIVE_OVERRIDES to ephemeral lifted C sources.

The public repository stores only this patcher. Generated game C remains inside
the CI workspace and is never committed or uploaded.
"""
from __future__ import annotations
import argparse
import ast
from pathlib import Path
import re
import sys

TARGET = "NATIVE_OVERRIDES"
DEF = re.compile(rb"\bvoid\s+(sub_[0-9A-Fa-f]+)\s*\(\s*void\s*\)\s*\{")

def native_overrides(build_script: Path) -> list[str]:
    tree = ast.parse(build_script.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == TARGET for t in node.targets
        ):
            names = list(ast.literal_eval(node.value))
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == TARGET:
            names.extend(ast.literal_eval(node.value))
    if not names or len(names) != len(set(names)):
        raise SystemExit("INVALID_NATIVE_OVERRIDES: empty or duplicate symbol list")
    return names

def rename_source(data: bytes, names: list[str]) -> tuple[bytes, list[str]]:
    renamed = []
    for name in names:
        old = b"\nvoid " + name.encode("ascii") + b"(void) {"
        new = b"\nvoid " + name.encode("ascii") + b"_lifted(void) {"
        count = data.count(old)
        if count > 1:
            raise SystemExit(f"DUPLICATE_LIFTED_DEFINITION: {name}: {count}")
        if count == 1:
            data = data.replace(old, new, 1)
            renamed.append(name)
    return data, renamed

def self_test(names: list[str]) -> None:
    if "sub_A08264A0" not in names or "sub_A01C906A" not in names:
        raise SystemExit("PINNED_OVERRIDE_LIST_MISSING_EXPECTED_SYMBOL")
    source = b'#include "recomp_types.h"\nvoid sub_A08264A0(void) { }\nvoid sub_A01C906A(void) { }\n'
    result, changed = rename_source(source, names)
    if len(changed) != 2 or b"sub_A08264A0_lifted" not in result or b"sub_A01C906A_lifted" not in result:
        raise SystemExit("OVERRIDE_RENAME_SELF_TEST_FAILED")
    print(f"PASS: parsed {len(names)} Legacy native override names")
    print("PASS: renamed lifted definitions without changing unrelated symbols")

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--list-host-sources", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    names = native_overrides(root / "tools/build_android.py")
    if args.self_test:
        self_test(names)
        return
    if args.list_host_sources:
        wanted = set(names)
        total = 0
        for path in sorted((root / "android/host").glob("*.c")):
            data = path.read_bytes()
            found = sorted(set(m.group(1).decode("ascii") for m in DEF.finditer(data)) & wanted)
            if found:
                total += len(found)
                print(f"{path.relative_to(root)}: {', '.join(found)}")
        print(f"HOST_OVERRIDE_DEFINITIONS: {total}/{len(names)} names across native host C files")
        return
    generated = root / "generated"
    paths = []
    for module in ("sims2-x86", "ijl15-x86"):
        folder = generated / module
        if folder.is_dir():
            paths.extend(sorted(folder.glob("*.c")))
    dispatch = generated / "dispatch/recomp_dispatch.c"
    if dispatch.is_file():
        paths.append(dispatch)
    if not paths:
        raise SystemExit("NO_GENERATED_C_SOURCES")
    total = 0
    missing = set(names)
    for path in paths:
        original = path.read_bytes()
        updated, changed = rename_source(original, names)
        if updated != original:
            path.write_bytes(updated)
        total += len(changed)
        missing.difference_update(changed)
    print(f"RENAMED: {total} lifted native-override definitions across {len(paths)} generated C files")
    print(f"NOT_PRESENT: {len(missing)} override names have no lifted definition in this generated corpus")

if __name__ == "__main__":
    main()
