#!/usr/bin/env python3
"""Create the private iOS generated-C source bundle from a completed upstream lift.

This script deliberately excludes original PE images and every non-source
binary. The resulting ZIP is game-derived source and must only be pushed to
the configured private generated-source repository.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from ios_guest_cleanup_instrumentation import (
    instrument_direct_callers, instrument_source, verify_instrumented,
)

PINNED_UPSTREAM = "7721ffd150492ee2b8126e9c7ff0e85763afaf42"
EXPECTED = {
    "sims2": ("Sims2EP9.exe", "7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"),
    "ijl15": ("ijl15.dll", "41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"),
}
SOURCE_SUFFIXES = {".c", ".h", ".inc", ".json", ".txt"}
FORBIDDEN_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".apk", ".ipa", ".a", ".o"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_head(root: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", type=Path, default=Path("upstream"))
    parser.add_argument("--output", type=Path, default=Path("build/sims2-ios-generated-source.zip"))
    args = parser.parse_args()

    upstream = args.upstream.resolve()
    output = args.output.resolve()
    if git_head(upstream) != PINNED_UPSTREAM:
        raise SystemExit("upstream checkout is not the pinned source commit")
    if not (upstream / "port.json").is_file():
        raise SystemExit("upstream/port.json is missing; prepare the pinned image manifest first")

    config = json.loads((upstream / "port.json").read_text(encoding="utf-8"))
    modules = {row.get("prefix"): row for row in config.get("modules", [])}
    for key, (filename, expected_hash) in EXPECTED.items():
        row = modules.get(key)
        if not row or row.get("file") != f"original/{filename}" or row.get("sha256") != expected_hash:
            raise SystemExit(f"port.json does not pin the expected {filename} image")
        image = upstream / row["file"]
        if not image.is_file() or sha256(image) != expected_hash:
            raise SystemExit(f"the private build input {filename} is missing or has the wrong hash")

    tools_dir = upstream / "tools"
    sys.path.insert(0, str(tools_dir))
    import build_android as android_builder  # noqa: E402

    android_builder.OUT = upstream / "build/ios-generated"
    android_builder.GENERATED = upstream / "generated"
    android_builder.RELEASE = None
    android_builder.MODULES = ("sims2", "ijl15")
    android_builder.MODULE_IMAGES = {
        "sims2": "generated/input/Sims2EP9.exe",
        "ijl15": "generated/input/ijl15.dll",
    }
    android_builder._images = {}

    module_reports = {}
    for module, (filename, expected_hash) in EXPECTED.items():
        report_path = android_builder.GENERATED / f"{module}-x86/report.json"
        if not report_path.is_file():
            raise SystemExit(f"lift report is missing: {report_path}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "GENERATED" or report.get("module") != filename or report.get("sha256") != expected_hash:
            raise SystemExit(f"{module}: lift report does not match the pinned {filename} image")
        module_reports[module] = {"module": filename, "sha256": expected_hash}

    sources = android_builder.generated_sources()
    if not sources:
        raise SystemExit("the completed lift contains no generated C sources")

    # Audit the actual compiler inputs after upstream override_source() has
    # applied the pinned source transformations. Raw lifted C intentionally
    # contains MEM*/ADDR guest primitives; rejecting those before rewriting
    # would reject valid source before its checked iOS memory lowering runs.
    raw_access = re.compile(r"\b(?:MEM(?:8|16|32|64|F|D)|ADDR|GPTR|MEMSET(?:16|32))\s*\(")
    non_code = re.compile(
        r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\n]*',
        re.DOTALL,
    )
    violations = []

    # Record every generated no-op instruction and every hard lifter trap.
    # These are distinct: UNIMPLEMENTED comments are emitted as no-op C;
    # void_lift_trap sites are fail-fast runtime traps.
    unimplemented_counts = Counter()
    unimplemented_samples = []
    static_trap_reports = {}
    for module in ("sims2", "ijl15"):
        trap_path = android_builder.GENERATED / f"{module}-x86/static-traps.json"
        if not trap_path.is_file():
            raise SystemExit(f"{module}: static trap inventory is missing")
        trap_rows = json.loads(trap_path.read_text(encoding="utf-8"))
        trap_counts = Counter(row["instruction"].split()[0] for row in trap_rows)
        static_trap_reports[module] = {
            "count": len(trap_rows),
            "by_mnemonic": dict(sorted(trap_counts.items())),
            "samples": trap_rows[:100],
        }

    # Verify that the guest CPU contract disables instruction families that
    # the pinned lifter intentionally does not implement (3DNow!/AVX).
    core_source = (upstream / "android/host/core.c").read_text(encoding="utf-8")
    table_marker = "static const uint32_t cpuid_table[][5] = {"
    table_start = core_source.find(table_marker)
    table_end = core_source.find("};", table_start) if table_start >= 0 else -1
    if table_start < 0 or table_end < 0:
        raise SystemExit("core.c: fixed guest CPUID table is missing")
    cpuid_rows = {}
    for line in core_source[table_start:table_end].splitlines():
        line = line.strip()
        if not line.startswith("{") or "}" not in line:
            continue
        values = [int(value.strip().rstrip("u"), 16)
                  for value in line[1:line.index("}")].split(",")]
        if len(values) == 5:
            cpuid_rows[values[0]] = values[1:]
    if 0 not in cpuid_rows or 1 not in cpuid_rows or 0x80000001 not in cpuid_rows:
        raise SystemExit("core.c: required guest CPUID leaves are missing")
    basic_max = cpuid_rows[0][0]
    leaf1_ecx, leaf1_edx = cpuid_rows[1][2], cpuid_rows[1][3]
    ext1_edx = cpuid_rows[0x80000001][3]
    cpuid_contract = {
        "basic_max_leaf": basic_max,
        "sse2": bool(leaf1_edx & (1 << 26)),
        "sse3": bool(leaf1_ecx & 1),
        "osxsave": bool(leaf1_ecx & (1 << 27)),
        # AVX is CPUID.1:ECX[28]. Do not gate this bit on leaf 7, which is
        # relevant to later feature families such as AVX2, not base AVX.
        "avx": bool(leaf1_ecx & (1 << 28)),
        "3dnow": bool(ext1_edx & ((1 << 31) | (1 << 30))),
    }
    if (not cpuid_contract["sse2"] or not cpuid_contract["sse3"] or
            cpuid_contract["osxsave"] or cpuid_contract["avx"] or cpuid_contract["3dnow"]):
        raise SystemExit(f"core.c: guest CPU feature contract changed: {cpuid_contract}")
    print("GUEST_CPUID_CONTRACT=PASS " + json.dumps(cpuid_contract, sort_keys=True), flush=True)

    records = []
    runtime_diagnostic_sources = []
    runtime_diagnostic_call_sites = []
    for source in sources:
        if not source.is_file():
            raise SystemExit(f"generated source is missing: {source}")
        override_result = android_builder.override_source(source, local_xmm=True)
        if not isinstance(override_result, tuple) or len(override_result) < 2:
            raise SystemExit(
                "override_source returned an unsupported value: "
                f"type={type(override_result).__name__} value={override_result!r}"
            )
        compiled = override_result[0]
        extra_flags = []
        for index, item in enumerate(override_result[1:], start=1):
            if item is None:
                continue
            if isinstance(item, str):
                extra_flags.append(item)
            elif isinstance(item, (list, tuple)) and all(
                isinstance(flag, str) for flag in item
            ):
                extra_flags.extend(item)
            else:
                raise SystemExit(
                    "override_source returned unsupported trailing value: "
                    f"index={index} type={type(item).__name__} value={item!r}; "
                    f"full result types={[type(value).__name__ for value in override_result]}"
                )
        if not isinstance(compiled, Path):
            raise SystemExit(
                "override_source did not return a pathlib.Path as its first value: "
                f"type={type(compiled).__name__} value={compiled!r}"
            )
        compiled_text = compiled.read_text(encoding="utf-8", errors="replace")
        for line in compiled_text.splitlines():
            if "UNIMPLEMENTED:" not in line:
                continue
            instruction = line.split("UNIMPLEMENTED:", 1)[1].split("*/", 1)[0].strip()
            if not instruction:
                continue
            mnemonic = instruction.split()[0].lower()
            unimplemented_counts[mnemonic] += 1
            if len(unimplemented_samples) < 100:
                unimplemented_samples.append({
                    "source": source.relative_to(upstream).as_posix(),
                    "instruction": instruction,
                })
        compiled_text, call_site_vas = instrument_direct_callers(compiled_text)
        verified_call_text, verified_call_sites = instrument_direct_callers(compiled_text)
        if verified_call_text != compiled_text or verified_call_sites != call_site_vas:
            raise SystemExit("direct cleanup caller instrumentation is not idempotent")
        if call_site_vas:
            runtime_diagnostic_call_sites.append({
                "source": source.relative_to(upstream).as_posix(),
                "guest_call_site_vas": ["0x" + address for address in call_site_vas],
            })
        runtime_diagnostic = False
        if source.name == "sims2_A0930000.c" and source.parent.name == "sims2-x86":
            compiled_text = instrument_source(compiled_text)
            verify_instrumented(compiled_text)
            runtime_diagnostic = True
            runtime_diagnostic_sources.append({
                "source": source.relative_to(upstream).as_posix(),
                "compiled_source": compiled.relative_to(upstream).as_posix(),
                "target": "0xA0933FEA",
                "mode": "function timing, static caller/call-site attribution, linked-list progress, indirect callback timing, direct cleanup helper timing",
            })
        clean_text = non_code.sub(
            lambda match: "\n" * match.group(0).count("\n"), compiled_text
        )
        # A checked load is a value, never an lvalue. Reject invalid POP r/m
        # destinations before spending time compiling hundreds of C files.
        invalid_pop_destination = re.compile(
            r"\bPOP(?:16|32)\s*\(\s*esp\s*,\s*void_guest_load\s*\("
        )
        for match in invalid_pop_destination.finditer(clean_text):
            line = clean_text.count("\n", 0, match.start()) + 1
            violations.append(
                f"{compiled.relative_to(upstream)}:{line}: "
                "POP r/m destination incorrectly uses a checked load expression"
            )
        for match in raw_access.finditer(clean_text):
            line = clean_text.count("\n", 0, match.start()) + 1
            violations.append(
                f"{compiled.relative_to(upstream)}:{line}: {match.group(0).strip()}"
            )
        if call_site_vas or runtime_diagnostic:
            compiled.write_text(compiled_text, encoding="utf-8", newline="")
        records.append({
            "source": source.relative_to(upstream).as_posix(),
            "source_sha256": sha256(source),
            "compiled_source": compiled.relative_to(upstream).as_posix(),
            "sha256": sha256(compiled),
            "extra_flags": list(extra_flags),
            "runtime_diagnostic": runtime_diagnostic,
        })

    if violations:
        print("UNSAFE_RAW_GUEST_ACCESS_IN_COMPILED_SOURCE:")
        print("\n".join(violations[:200]))
        if len(violations) > 200:
            print(f"... and {len(violations) - 200} more")
        raise SystemExit(
            "compiled iOS guest source still contains unchecked guest-memory primitives"
        )
    print(f"CHECKED_GUEST_MEMORY_AUDIT=PASS sources={len(records)} raw_accesses=0")
    if len(runtime_diagnostic_sources) != 1:
        raise SystemExit(f"expected exactly one runtime-instrumented Sims 2 source, got {len(runtime_diagnostic_sources)}")
    call_site_total = sum(len(row["guest_call_site_vas"]) for row in runtime_diagnostic_call_sites)
    if call_site_total != 42:
        raise SystemExit(f"expected 42 pinned direct call sites to sub_A0933FEA, instrumented {call_site_total}")
    print(f"IOS_GUEST_CLEANUP_RUNTIME_DIAGNOSTIC=PASS target=0xA0933FEA call_sites={call_site_total}")

    manifest_path = android_builder.OUT / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format": "sims2-ios-generated-source-bundle-v1",
        "upstream_commit": PINNED_UPSTREAM,
        "contains_original_game_binaries": False,
        "generated_modules": ["sims2", "ijl15"],
        "module_reports": module_reports,
        "guest_cpuid_contract": cpuid_contract,
        "static_lift_traps": static_trap_reports,
        "static_lift_trap_reachability": {
            "status": "NOT_ASSESSED",
            "scope": "Static emitted-trap inventory only; no CFG, call-graph, CPUID-dominance or runtime-hit classification is performed by this bundle builder.",
        },
        "unimplemented_instruction_report": {
            "count": sum(unimplemented_counts.values()),
            "by_mnemonic": dict(sorted(unimplemented_counts.items())),
            "samples": unimplemented_samples,
        },
        "runtime_diagnostic_sources": runtime_diagnostic_sources,
        "runtime_diagnostic_call_sites": runtime_diagnostic_call_sites,
        "sources": records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    roots = [
        android_builder.GENERATED / "sims2-x86",
        android_builder.GENERATED / "ijl15-x86",
        android_builder.GENERATED / "dispatch",
        android_builder.OUT / "patched",
    ]
    files = {manifest_path}
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() in FORBIDDEN_SUFFIXES:
                raise SystemExit(f"refusing to bundle a binary file: {path.relative_to(upstream)}")
            if path.suffix.lower() in SOURCE_SUFFIXES or path == manifest_path:
                files.add(path)

    for record in records:
        for key in ("source", "compiled_source"):
            path = upstream / record[key]
            if not path.is_file() or path not in files:
                raise SystemExit(f"manifest references a file not included in the bundle: {record[key]}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(upstream).as_posix())

    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
        if "build/ios-generated/manifest.json" not in names:
            raise SystemExit("generated source manifest is missing from the bundle")
        if any("/input/" in name or Path(name).suffix.lower() in FORBIDDEN_SUFFIXES for name in names):
            raise SystemExit("bundle unexpectedly contains original inputs or compiled binaries")

    print(f"UPSTREAM_COMMIT={PINNED_UPSTREAM}")
    print("GENERATED_MODULES=sims2,ijl15")
    print(f"GENERATED_SOURCE_COUNT={len(records)}")
    print("STATIC_LIFT_TRAPS=" + json.dumps(static_trap_reports, sort_keys=True))
    print("STATIC_LIFT_TRAP_REACHABILITY=NOT_ASSESSED")
    print("UNIMPLEMENTED_INSTRUCTIONS=" + json.dumps({
        "count": sum(unimplemented_counts.values()),
        "by_mnemonic": dict(sorted(unimplemented_counts.items())),
        "samples": unimplemented_samples[:20],
    }, sort_keys=True))
    print(f"BUNDLE_FILE_COUNT={len(files)}")
    print(f"BUNDLE_BYTES={output.stat().st_size}")
    print(f"BUNDLE_SHA256={sha256(output)}")
    print(f"BUNDLE_PATH={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
