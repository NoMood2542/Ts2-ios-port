#!/usr/bin/env python3
"""Prepare a private, game-code-only source bundle for the iOS cross-compiler.

Run from the pinned upstream pc_decomp_ts2 checkout after tools/lift_sims2.py.
The bundle deliberately excludes original/ and generated/input/ game binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINNED_UPSTREAM = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
EXPECTED_IMAGES = {
    "sims2": ("Sims2EP9.exe", "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"),
    "ijl15": ("ijl15.dll", "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_head() -> str:
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
    ).strip()


def add_tree(archive: zipfile.ZipFile, root: Path, relative: str) -> int:
    base = root / relative
    if not base.exists():
        return 0
    count = 0
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        # The only private game binaries are in generated/input and original.
        if rel.parts[0] in ("original",):
            continue
        if rel.parts[:2] == ("generated", "input"):
            continue
        if path.suffix.lower() in (".exe", ".dll", ".so", ".dylib", ".ipa"):
            continue
        archive.write(path, rel.as_posix())
        count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-unpinned-upstream", action="store_true")
    args = parser.parse_args()

    actual_commit = git_head()
    if actual_commit != PINNED_UPSTREAM and not args.allow_unpinned_upstream:
        raise SystemExit(
            f"upstream checkout is {actual_commit}, expected {PINNED_UPSTREAM}; "
            "use the pinned revision or explicitly allow another revision"
        )

    module_reports = {}
    for module, (expected_name, expected_hash) in EXPECTED_IMAGES.items():
        report_path = ROOT / f"generated/{module}-x86/report.json"
        if not report_path.is_file():
            raise SystemExit(f"missing {report_path}; run tools/lift_sims2.py first")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "GENERATED":
            raise SystemExit(f"{module}: report is not marked GENERATED")
        if report.get("module") != expected_name or report.get("sha256") != expected_hash:
            raise SystemExit(f"{module}: generated output does not match the pinned {expected_name} image hash")
        if not isinstance(report.get("sources"), list) or not report["sources"]:
            raise SystemExit(f"{module}: report has no generated C source list")
        for relative in report["sources"]:
            source_path = report_path.parent / relative
            if not source_path.is_file():
                raise SystemExit(f"{module}: generated source is missing: {source_path}")
        module_reports[module] = report

    sys.path.insert(0, str(ROOT / "tools"))
    import build_android

    # Use the upstream generated-source transforms (native overrides, jump
    # tables, extender patches, UI safety patches and local XMM register form)
    # without invoking the Android NDK compiler.
    build_android.OUT = ROOT / "build/ios-generated"
    build_android.MODULES = ("sims2", "ijl15")
    build_android.RELEASE = None
    build_android.OUT.mkdir(parents=True, exist_ok=True)

    sources = build_android.generated_sources()
    if not sources:
        raise SystemExit("upstream build_android.generated_sources() returned no C sources")

    records = []
    for source in sources:
        staged, extra_flags = build_android.override_source(source, local_xmm=True)
        if not staged.is_file():
            raise SystemExit(f"staged generated source missing: {staged}")
        records.append({
            "source": source.relative_to(ROOT).as_posix(),
            "compiled_source": staged.relative_to(ROOT).as_posix(),
            "bytes": staged.stat().st_size,
            "source_sha256": sha256(source),
            "sha256": sha256(staged),
            "extra_flags": list(extra_flags),
        })
        print(f"STAGED: {source.name} -> {staged.relative_to(ROOT)}", flush=True)

    manifest = {
        "format": "sims2-ios-generated-source-bundle-v1",
        "upstream_repository": "phys-winner/pc_decomp_ts2",
        "upstream_commit": actual_commit,
        "target_intent": "arm64-apple-ios16.0",
        "generated_modules": ["sims2", "ijl15"],
        "module_reports": {
            module: module_reports[module]
            for module in EXPECTED_IMAGES
        },
        "source_count": len(records),
        "sources": records,
        "contains_original_game_binaries": False,
        "private_handling_required": True,
    }
    manifest_path = build_android.OUT / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    included = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for relative in ("generated/sims2-x86", "generated/ijl15-x86", "generated/dispatch",
                         "build/ios-generated/dispatch", "build/ios-generated/patched"):
            included += add_tree(archive, ROOT, relative)
        archive.write(manifest_path, manifest_path.relative_to(ROOT).as_posix())

    if included == 0 or not output.is_file() or output.stat().st_size == 0:
        raise SystemExit("generated source bundle is empty")
    print(json.dumps({
        "output": str(output),
        "bytes": output.stat().st_size,
        "sha256": sha256(output),
        "source_count": len(records),
        "files_included": included + 1,
        "contains_original_game_binaries": False,
        "private_handling_required": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
