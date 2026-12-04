#!/usr/bin/env python3
"""Compile generated Sims 2 C sources and combine the iOS engine archive.

This script runs only in a private build workspace. Its input bundle contains
game-derived source code and must never be uploaded to a public repository.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"
PINNED_UPSTREAM = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
EXPECTED_IMAGES = {
    "sims2": ("Sims2EP9.exe", "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"),
    "ijl15": ("ijl15.dll", "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"),
}


def run(command: list[str], cwd: Path = ROOT) -> str:
    proc = subprocess.run(
        command, cwd=cwd, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if proc.returncode:
        raise RuntimeError(
            "command failed (" + str(proc.returncode) + "): "
            + " ".join(command) + "\n" + proc.stdout[-12000:]
        )
    return proc.stdout


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_extract(bundle: Path, destination: Path) -> None:
    destination_resolved = destination.resolve()
    with zipfile.ZipFile(bundle) as archive:
        for item in archive.infolist():
            name = PurePosixPath(item.filename)
            if name.is_absolute() or ".." in name.parts:
                raise SystemExit(f"unsafe bundle path: {item.filename}")
            target = (destination / Path(*name.parts)).resolve()
            try:
                target.relative_to(destination_resolved)
            except ValueError:
                raise SystemExit(f"bundle path escapes workspace: {item.filename}")
        archive.extractall(destination)


def nm_symbols(path: Path) -> tuple[set[str], set[str]]:
    output = run(["xcrun", "nm", "-g", str(path)])
    defined: set[str] = set()
    undefined: set[str] = set()
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        kind, name = parts[-2], parts[-1]
        if kind == "U":
            undefined.add(name)
        elif len(kind) == 1 and kind not in ("-", "?"):
            defined.add(name)
    return defined, undefined


def include_flag(value: str) -> str:
    if value.startswith("-I"):
        include = Path(value[2:])
        if not include.is_absolute():
            return "-I" + str((UPSTREAM / include).resolve())
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=max(1, min(6, (os.cpu_count() or 4) - 1)))
    parser.add_argument("--host-report", type=Path, default=ROOT / "ios-host-object-report.json")
    parser.add_argument("--renderer-report", type=Path, default=ROOT / "ios-renderer-object-report.json")
    parser.add_argument("--renderer-artifact-root", type=Path, default=None, help="Downloaded renderer artifact root; used when upload-artifact flattens object paths.")
    parser.add_argument("--glslang", type=Path, default=ROOT / "build/ios-glslang/libS2Glslang.a")
    parser.add_argument("--moltenvk", type=Path, default=ROOT / "MoltenVK/Package/Release/MoltenVK/static/MoltenVK.xcframework/ios-arm64/libMoltenVK.a")
    parser.add_argument("--output", type=Path, default=ROOT / "build/ios-engine/libS2Engine.a")
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.host_report = args.host_report.resolve()
    args.renderer_report = args.renderer_report.resolve()
    args.renderer_artifact_root = args.renderer_artifact_root.resolve() if args.renderer_artifact_root else None
    args.glslang = args.glslang.resolve()
    args.moltenvk = args.moltenvk.resolve()

    bundle = args.bundle.resolve()
    if not bundle.is_file():
        raise SystemExit(f"generated source bundle not found: {bundle}")
    safe_extract(bundle, UPSTREAM)
    manifest_path = UPSTREAM / "build/ios-generated/manifest.json"
    if not manifest_path.is_file():
        raise SystemExit("bundle does not contain build/ios-generated/manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") != "sims2-ios-generated-source-bundle-v1":
        raise SystemExit("unsupported generated source bundle format")
    if manifest.get("upstream_commit") != PINNED_UPSTREAM:
        raise SystemExit("generated bundle was not lifted from the pinned upstream commit")
    if manifest.get("contains_original_game_binaries") is not False:
        raise SystemExit("refusing a bundle that claims to contain original game binaries")
    if not {"sims2", "ijl15"}.issubset(set(manifest.get("generated_modules", []))):
        raise SystemExit("generated bundle must contain Sims2 and ijl15 modules")
    module_reports = manifest.get("module_reports", {})
    for module, (expected_name, expected_hash) in EXPECTED_IMAGES.items():
        report = module_reports.get(module, {})
        if report.get("module") != expected_name or report.get("sha256") != expected_hash:
            raise SystemExit(f"{module}: bundle was not generated from the pinned {expected_name} image")

    if not args.host_report.is_file() or not args.renderer_report.is_file():
        raise SystemExit("host and renderer object reports are required")
    host_report = json.loads(args.host_report.read_text(encoding="utf-8"))
    renderer_report = json.loads(args.renderer_report.read_text(encoding="utf-8"))
    if host_report.get("failed", 0) or host_report.get("passed", 0) != host_report.get("candidate_count"):
        raise SystemExit("host object report is incomplete or contains failures")
    if any(row.get("result") != "PASS" for row in renderer_report.get("objects", [])):
        raise SystemExit("renderer object report contains failed objects")

    sdk = run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"]).strip()
    output_dir = ROOT / "build/ios-generated-objects"
    object_dir = output_dir / "objects"
    object_dir.mkdir(parents=True, exist_ok=True)

    include_dirs = [
        "android/runtime", "android/host", "android/render",
        "android/launcher/native", "android/texconv",
        "reference/dlmalloc", "reference/mojoshader",
        "reference/astcenc/Source", "reference/etcpak",
        "generated/sims2-x86", "generated/ijl15-x86",
    ]
    opt_level = os.environ.get("S2_IOS_OPT_LEVEL", "-O2")
    if opt_level not in ("-O2", "-O3"):
        raise SystemExit("S2_IOS_OPT_LEVEL must be -O2 or -O3")

    base = [
        "xcrun", "--sdk", "iphoneos", "clang",
        "-target", "arm64-apple-ios16.0", "-isysroot", sdk,
        "-ffixed-x18", "-DVOID_IOS_APP=1", "-DVOID_GUEST_SEGMENTED=0",
        "-DRECOMP_GENERATED_CODE=1", "-DRECOMP_LOCAL_REGS=1", "-DRECOMP_TRACE=1",
        "-std=gnu11", opt_level, "-w", "-fPIC", "-fvisibility=hidden",
        "-fno-strict-aliasing", "-fwrapv", "-ffp-contract=off",
        "-fno-math-errno", "-ffunction-sections", "-fdata-sections",
    ]
    for directory in include_dirs:
        base += ["-I", str(UPSTREAM / directory)]

    if not UPSTREAM.is_dir() or not (UPSTREAM / "android/runtime").is_dir():
        raise SystemExit(f"pinned upstream checkout is missing or incomplete: {UPSTREAM}")

    records = manifest.get("sources", [])
    if not records:
        raise SystemExit("generated bundle contains no source records")

    compile_jobs = []
    for index, record in enumerate(records):
        source = UPSTREAM / record["compiled_source"]
        original = UPSTREAM / record["source"]
        if not source.is_file() or not original.is_file():
            raise SystemExit(f"generated source missing: {source} (original {original})")
        if sha256(source) != record["sha256"]:
            raise SystemExit(f"generated source hash mismatch: {source}")
        if record.get("source_sha256") and sha256(original) != record["source_sha256"]:
            raise SystemExit(f"original generated source hash mismatch: {original}")
        obj = object_dir / f"{index:05d}_{source.stem}.o"
        flags = list(base)
        flags += ["-I", str(source.parent), "-I", str(original.parent)]
        flags += [include_flag(flag) for flag in record.get("extra_flags", [])]
        command = flags + ["-c", str(source), "-o", str(obj)]
        compile_jobs.append((index, source, obj, command))

    results: list[dict[str, object]] = []
    failures: list[str] = []

    def compile_one(job):
        index, source, obj, command = job
        proc = subprocess.run(
            command, cwd=ROOT, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if proc.returncode or not obj.is_file():
            return {
                "index": index, "source": str(source.relative_to(ROOT)),
                "result": "FAIL", "diagnostic": proc.stdout[-10000:],
            }
        return {
            "index": index, "source": str(source.relative_to(ROOT)),
            "object": str(obj.relative_to(ROOT)), "bytes": obj.stat().st_size,
            "sha256": sha256(obj), "result": "PASS",
        }

    print(f"Compiling {len(compile_jobs)} generated sources for arm64-apple-ios16.0", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = [pool.submit(compile_one, job) for job in compile_jobs]
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            results.append(row)
            if row["result"] == "FAIL":
                failures.append(str(row["source"]))
                print(f"FAIL: {row['source']}", flush=True)
                diagnostic = str(row.get("diagnostic") or "").strip()
                if diagnostic:
                    print("----- compiler diagnostic begin -----", flush=True)
                    print(diagnostic, flush=True)
                    print("----- compiler diagnostic end -----", flush=True)
            elif (row["index"] + 1) % 100 == 0:
                print(f"Compiled generated source {row['index'] + 1}/{len(compile_jobs)}", flush=True)

    results.sort(key=lambda row: int(row["index"]))
    compile_report = json.dumps(results, indent=2) + "\n"
    (output_dir / "compile-report.json").write_text(
        compile_report, encoding="utf-8"
    )
    # Codemagic artifacts must retain the compiler diagnostics even when this
    # script exits non-zero before the IPA stage.
    (ROOT / "ios-generated-compile-report.json").write_text(
        compile_report, encoding="utf-8"
    )
    if failures:
        raise SystemExit(
            f"{len(failures)} generated source files failed; see "
            f"{output_dir / 'compile-report.json'}"
        )

    host_rows = host_report["results"]
    renderer_rows = renderer_report["objects"]
    if renderer_report.get("upstream_commit") != PINNED_UPSTREAM:
        raise SystemExit("renderer object report is not from the pinned upstream commit")

    def resolve_object(row, renderer=False):
        recorded = ROOT / row["object"]
        if recorded.is_file():
            return recorded
        if renderer and args.renderer_artifact_root is not None:
            prefix = Path("build/ios-renderer-objects")
            try:
                relative = Path(row["object"]).relative_to(prefix)
            except ValueError:
                relative = Path(row["object"]).name
            candidates = (
                args.renderer_artifact_root / Path(row["object"]),
                args.renderer_artifact_root / relative,
            )
            for candidate in candidates:
                if candidate.is_file():
                    return candidate
        raise SystemExit(f"reported object is missing: {recorded}")

    project_objects = [
        resolve_object(row) for row in host_rows
        if row.get("result") == "PASS" and row.get("object")
    ] + [
        resolve_object(row, renderer=True) for row in renderer_rows
        if row.get("result") == "PASS" and row.get("object")
    ]
    generated_objects = [ROOT / row["object"] for row in results]
    all_objects = project_objects + generated_objects
    if not all_objects or any(not path.is_file() for path in all_objects):
        raise SystemExit("one or more host/renderer/generated object files are missing")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    filelist = output_dir / "engine-objects.txt"
    filelist.write_text("\n".join(str(path.resolve()) for path in all_objects) + "\n")
    run(["xcrun", "--sdk", "iphoneos", "libtool", "-static", "-o",
         str(args.output.resolve()), "-filelist", str(filelist)])

    defined, undefined = nm_symbols(args.output)
    external = sorted(undefined - defined)
    unresolved_generated = [
        symbol for symbol in external
        if symbol.startswith("_sub_") or symbol.startswith("_recomp_dispatch_")
    ]
    required = {
        "_void_game_main", "_s2r_ios_renderer_init",
        "_recomp_dispatch_count", "_recomp_dispatch_table",
        "_g_enter_trace", "_g_enter_idx",
        "_s2_cleanup_diag_enter", "_s2_cleanup_diag_progress",
        "_s2_cleanup_diag_callback_begin", "_s2_cleanup_diag_callback_end",
        "_s2_cleanup_diag_helper_begin", "_s2_cleanup_diag_helper_end",
        "_s2_cleanup_diag_exit",
    }
    missing_required = sorted(required - defined)
    if unresolved_generated or missing_required:
        raise SystemExit(
            "generated engine symbol gate failed: unresolved generated symbols="
            + repr(unresolved_generated[:100]) + "; missing required definitions="
            + repr(missing_required)
        )

    if not args.glslang.is_file():
        raise SystemExit(f"pinned glslang archive missing: {args.glslang}")
    if not args.moltenvk.is_file():
        raise SystemExit(f"pinned MoltenVK archive missing: {args.moltenvk}")
    external_checks = {}
    glslang_defined, _ = nm_symbols(args.glslang)
    external_checks["glslang_compile"] = "_s2r_glslang_compile" in glslang_defined
    moltenvk_defined, _ = nm_symbols(args.moltenvk)
    external_checks["moltenvk_loader"] = "_vkGetInstanceProcAddr" in moltenvk_defined
    if not all(external_checks.values()):
        raise SystemExit(f"required static dependency symbol check failed: {external_checks}")

    report = {
        "generated_engine_optimization_level": opt_level,
        "target": "arm64-apple-ios16.0",
        "scope": "generated Sims2/ijl15 source compilation and static aggregation with 47 host objects and the native renderer/MojoShader objects; not yet a final UIKit executable link",
        "upstream_commit": PINNED_UPSTREAM,
        "generated_bundle_sha256": sha256(bundle),
        "generated_source_count": len(results),
        "generated_object_count": len(generated_objects),
        "project_object_count": len(project_objects),
        "engine_archive": str(args.output.relative_to(ROOT)),
        "engine_archive_bytes": args.output.stat().st_size,
        "engine_archive_sha256": sha256(args.output),
        "defined_unique": len(defined),
        "undefined_unique": len(undefined),
        "external_undefined_unique": len(external),
        "unresolved_generated_symbols": unresolved_generated,
        "missing_required_definitions": missing_required,
        "external_library_checks": external_checks,
        "external_undefined_symbols": external,
        "caveat": "Apple framework and iOS app bridge resolution still require a final Xcode app link and runtime validation on hardware.",
    }
    report_path = ROOT / "ios-engine-link-boundary.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "generated_sources": len(results),
        "engine_archive_bytes": args.output.stat().st_size,
        "unresolved_generated_symbols": len(unresolved_generated),
        "external_undefined_symbols": len(external),
        "report": str(report_path),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
