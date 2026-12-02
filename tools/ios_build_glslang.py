#!/usr/bin/env python3
"""Build the exact upstream glslang 11.11 source set for iOS ARM64."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


EXPECTED_GLSLANG_COMMIT = "2222fa5818324771ceb99fd8802e54a50a2fb1a4"
IOS_TARGET = "arm64-apple-ios16.0"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(command: list[str], *, cwd: Path | None = None) -> str:
    result = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError("command failed:\n" + " ".join(command) + "\n" + result.stdout)
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--glslang-root", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()

    upstream = args.upstream_root.resolve()
    glslang = args.glslang_root.resolve()
    output = args.output.resolve()
    if not (glslang / "build_info.h.tmpl").is_file():
        raise SystemExit(f"missing glslang build_info.h.tmpl under {glslang}")
    if not (upstream / "tools/build_android.py").is_file():
        raise SystemExit(f"missing pinned upstream builder under {upstream}")

    commit = run(["git", "-C", str(glslang), "rev-parse", "HEAD"]).strip()
    if commit != EXPECTED_GLSLANG_COMMIT:
        raise SystemExit(f"glslang pin mismatch: expected {EXPECTED_GLSLANG_COMMIT}, got {commit}")

    ndk_root = glslang.parents[4]
    os.environ["ANDROID_NDK"] = str(ndk_root)
    sys.path.insert(0, str(upstream / "tools"))
    import build_android  # type: ignore

    if build_android.GLSLANG.resolve() != glslang:
        raise SystemExit(f"builder GLSLANG path mismatch: {build_android.GLSLANG} != {glslang}")
    build_info = build_android.glslang_build_info()
    if not build_info.is_file():
        raise SystemExit("glslang build_info.h generation failed")

    sources = [upstream / "android/render/s2r_glslang.cpp"]
    sources.extend(glslang / rel for rel in build_android.GLSLANG_SOURCES)
    missing = [str(source) for source in sources if not source.is_file()]
    if missing:
        raise SystemExit("missing pinned glslang source(s):\n" + "\n".join(missing))

    objects_root = output / "obj"
    objects_root.mkdir(parents=True, exist_ok=True)
    clang = ["xcrun", "--sdk", "iphoneos", "clang++"]
    common = [
        "-target", IOS_TARGET, "-isysroot", str(args.sdk.resolve()),
        "-std=c++17", "-fno-exceptions", "-fno-rtti", "-DGLSLANG_OSINCLUDE_UNIX",
        "-fno-strict-aliasing", "-fwrapv", "-fvisibility=hidden", "-fPIC",
        "-ffp-contract=off", "-fno-math-errno", "-g0", "-ffunction-sections",
        "-O2", "-Wno-deprecated-declarations",
        "-I", str(glslang), "-I", str(build_info.parent.parent),
    ]

    jobs: list[tuple[Path, Path]] = []
    for source in sources:
        if source == sources[0]:
            relative = Path("s2r_glslang.o")
            warning_flags = ["-Wall"]
        else:
            relative = source.relative_to(glslang).with_suffix(".o")
            warning_flags = ["-w"]
        obj = objects_root / relative
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append((source, obj))

    def compile_one(pair: tuple[Path, Path]) -> dict[str, object]:
        source, obj = pair
        command = clang + common + warning_flags_for(source, sources[0]) + [
            "-c", str(source), "-o", str(obj)
        ]
        output_text = run(command)
        return {
            "source": str(source.relative_to(upstream) if source.is_relative_to(upstream) else source.relative_to(glslang)),
            "object": str(obj.relative_to(output)),
            "object_bytes": obj.stat().st_size,
            "object_sha256": sha256(obj),
            "source_sha256": sha256(source),
            "compiler_output": output_text.strip(),
        }

    reports: list[dict[str, object]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = [pool.submit(compile_one, pair) for pair in jobs]
        for future in as_completed(futures):
            reports.append(future.result())
            print(f"PASS: {reports[-1]['source']}", flush=True)

    objects = [str(obj) for _, obj in jobs]
    archive = output / "libS2Glslang.a"
    archive.parent.mkdir(parents=True, exist_ok=True)
    run(["xcrun", "--sdk", "iphoneos", "libtool", "-static", "-o", str(archive), *objects])
    symbols = run(["nm", "-gU", str(archive)])
    if "s2r_glslang_compile" not in symbols:
        raise SystemExit("static glslang archive does not export s2r_glslang_compile")

    probe_source = output / "glslang_link_probe.cpp"
    probe_source.write_text(
        """#include <cstddef>
#include <cstdint>
extern "C" int s2r_glslang_compile(int pixel, const char *source,
    uint32_t **words, uint32_t *count, char *log, size_t log_cap);
int main() {
    const char *source = "#version 450\\nvoid main() { gl_Position = vec4(0.0); }\\n";
    uint32_t *words = nullptr;
    uint32_t count = 0;
    char log[256] = {};
    return s2r_glslang_compile(0, source, &words, &count, log, sizeof(log)) ? 0 : 1;
}
""",
        encoding="utf-8",
    )
    probe_binary = output / "glslang-link-probe"
    run(clang + [
        "-target", IOS_TARGET, "-isysroot", str(args.sdk.resolve()),
        "-std=c++17", str(probe_source), str(archive), "-o", str(probe_binary)
    ])

    report = {
        "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
        "glslang_commit": commit,
        "glslang_version": "11.11.0",
        "target": IOS_TARGET,
        "source_count": len(sources),
        "compiled_object_count": len(reports),
        "archive": str(archive),
        "archive_bytes": archive.stat().st_size,
        "archive_sha256": sha256(archive),
        "link_probe": str(probe_binary),
        "link_probe_bytes": probe_binary.stat().st_size,
        "link_probe_sha256": sha256(probe_binary),
        "objects": sorted(reports, key=lambda item: str(item["source"])),
    }
    report_path = output / "ios-glslang-build-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: built {archive} ({archive.stat().st_size} bytes), {len(reports)} objects")
    return 0


def warning_flags_for(source: Path, app_source: Path) -> list[str]:
    return ["-Wall"] if source == app_source else ["-w"]


if __name__ == "__main__":
    raise SystemExit(main())
