#!/usr/bin/env python3
"""Derive a conservative iOS reuse/adapt/exclude manifest from pinned upstream build rules.

This is a source-selection audit, not a compatibility verdict. "reuse" means a
candidate for reuse after the platform-specific link/compile gates; it does not
mean already iOS-compatible.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "upstream"
OUT = Path("ios-source-manifest.json")
PIN = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
BUILDER = ROOT / "tools/build_android.py"

# Explicit source-level boundaries confirmed by the pinned upstream builder.
EXCLUDE = {
    "android/host/android_main.c": "Android NativeActivity lifecycle, window and input entry point; replace with UIKit.",
}
ADAPT_NAME = {
    "android/render/s2r_vulkan.c": "Vulkan Android WSI uses Android surface/window APIs; replace surface creation with Metal WSI via MoltenVK.",
    "android/render/s2r_vkdriver.c": "Driver discovery and Android Vulkan loader/device policy need an iOS/MoltenVK policy.",
    "android/launcher/native/zipmount.c": "Archive mounting is reusable in principle, but its file-descriptor and path integration must be checked against iOS sandbox/bookmark semantics.",
    "android/host/threads.c": "Darwin pthread, ucontext, signal, stack-query and affinity differences require an explicit iOS implementation.",
    "android/host/memory.c": "Guest reservation/protection and fault behavior require Darwin/iOS page-size and address-space validation.",
    "android/host/core.c": "Signal/fault-handler and process lifecycle integration differ on iOS.",
    "android/host/guest_jmp.c": "Guest context save/restore is architecture and OS ABI sensitive; Darwin arm64 requires dedicated validation.",
    "android/render/s2r_glslang.cpp": "Renderer shader compiler is a candidate, but its glslang OS abstraction and Apple toolchain integration must be built independently.",
    "android/host/audio.c": "The upstream audio worker is coupled to Android AAudio and unnamed POSIX semaphores deprecated/unsupported on Apple; replace with a CoreAudio output backend.",
    "android/host/iostat.c": "Optional diagnostics use Linux mallinfo and /proc; adapt or disable host-memory reporting on iOS.",
    "android/host/sims2_shims.c": "Random-number shim currently uses Linux getrandom syscall headers; use an Apple secure-random API.",
    "android/host/sims2_fast.c": "GCC/ELF symbol alias attributes are unsupported by Darwin; replace aliases with forwarding functions.",
    "android/host/sims2_rgb24.c": "GCC/ELF symbol alias attributes are unsupported by Darwin; replace alias with a forwarding function.",
    "android/host/system.c": "Uses clock_nanosleep(TIMER_ABSTIME), which is unavailable on Darwin; provide monotonic absolute-sleep compatibility.",
    "android/host/zip_files.c": "Uses Linux stat timestamp fields and memfd_create; provide Darwin stat and temporary-file descriptor equivalents.",
}

ANDROID_MARKERS = re.compile(
    r"ANativeWindow|AAssetManager|JNIEnv|JavaVM|AAudio|android_native_app_glue|"
    r"VK_USE_PLATFORM_ANDROID_KHR|vkCreateAndroidSurfaceKHR|VK_KHR_android_surface|"
    r"__android_log|AConfiguration|AInputEvent|ALooper|ASensorManager"
)
LINUX_MARKERS = re.compile(
    r"epoll_create|eventfd|signalfd|prctl\s*\(|SYS_tgkill|\btgkill\b|"
    r"pthread_getattr_np|sched_setaffinity|cpu_set_t"
)
APPLE_MARKERS = re.compile(r"TARGET_OS_IPHONE|CAMetalLayer|AudioUnit|__APPLE__")

def literal_assignment(tree: ast.Module, name: str):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise RuntimeError(f"Could not parse literal {name} from upstream builder")

def classify(path: str, source: Path, layer: str):
    if path in EXCLUDE:
        return "exclude", EXCLUDE[path], "explicit"
    if path in ADAPT_NAME:
        return "adapt", ADAPT_NAME[path], "explicit"
    if path.startswith("android/host/d3d9_") or path == "android/host/d3dx9.c":
        return "adapt", "This D3D9 host path includes the upstream GLES 3.2 implementation; iOS does not provide that GLES 3.2 header/API. Route through a separate Metal/MoltenVK renderer boundary.", "explicit"
    try:
        data = source.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return "adapt", f"Source unreadable during classification: {error}", "conservative"
    markers = []
    if ANDROID_MARKERS.search(data):
        markers.append("Android API/WSI")
    if LINUX_MARKERS.search(data):
        markers.append("Linux-specific API")
    if APPLE_MARKERS.search(data):
        markers.append("existing Apple conditional")
    if markers:
        return "adapt", "Contains " + ", ".join(markers) + "; isolate and implement Apple behavior.", "detected"
    if layer == "renderer":
        return "adapt", "Renderer source is not proven platform-neutral; verify graphics API and presentation dependencies before reuse.", "conservative"
    return "reuse", "No direct Android/Linux/Apple platform markers detected; candidate for reuse, subject to iOS compile/link and runtime tests.", "candidate"

def main():
    if not BUILDER.is_file():
        raise SystemExit("Pinned upstream tools/build_android.py is missing")
    builder_text = BUILDER.read_text(encoding="utf-8")
    tree = ast.parse(builder_text, filename=str(BUILDER))
    constants = {
        "MOJO_SOURCES": literal_assignment(tree, "MOJO_SOURCES"),
        "GLSLANG_SOURCES": literal_assignment(tree, "GLSLANG_SOURCES"),
    }
    # Assert the exact builder selection expressions we rely on. Fail closed if
    # upstream changes the build topology so this manifest cannot silently drift.
    host_fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "host_sources"), None)
    if host_fn is None:
        raise SystemExit("Upstream host_sources() function moved or was renamed; review manifest generator.")
    host_text = ast.get_source_segment(builder_text, host_fn) or ""
    if 'glob("*.c")' not in host_text or "zipmount.c" not in host_text:
        raise SystemExit("Upstream host source-selection rule changed; update this generator explicitly.")
    if 'RENDER_DIR.glob("*.c")' not in builder_text:
        raise SystemExit("Upstream renderer source-selection rule changed; update this generator explicitly.")

    host_dir = ROOT / "android/host"
    host_excludes = set()
    # This manifest models the ordinary Legacy Collection build (not a release
    # build and without optional Castaway generated reports).
    if not (ROOT / "generated/castaway-x86/report.json").is_file():
        host_excludes.add("castaway_resolver.c")
    host_files = sorted(p for p in host_dir.glob("*.c") if p.name not in host_excludes)
    host_files.append(ROOT / "android/launcher/native/zipmount.c")
    render_files = sorted((ROOT / "android/render").glob("*.c"))
    glslang_files = [ROOT / "android/render/s2r_glslang.cpp"] + [
        ROOT / "reference/ndk-glslang" / name for name in constants["GLSLANG_SOURCES"]
    ]
    mojo_files = [ROOT / "reference/mojoshader" / name for name in constants["MOJO_SOURCES"]]

    entries = []
    for layer, files in (
        ("host", host_files),
        ("renderer", render_files),
        ("shader_compiler", glslang_files),
        ("shader_translation", mojo_files),
    ):
        for source in files:
            if not source.is_file():
                # Third-party glslang sources are supplied by the pinned NDK in
                # upstream builds, not the checked-in submodule tree. Record
                # them as an external build input rather than a missing source.
                if layer == "shader_compiler" and "reference/ndk-glslang" in source.as_posix():
                    rel = "NDK_SHADERC_GLSLANG/" + source.name
                    entries.append({
                        "path": rel, "layer": layer, "classification": "adapt",
                        "reason": "Source is supplied by the Android NDK shaderc tree in upstream; pin an Apple-compatible glslang source/revision and build configuration.",
                        "basis": "external_dependency",
                    })
                    continue
                raise SystemExit(f"Builder-selected source missing: {source}")
            rel = source.relative_to(ROOT).as_posix()
            category, reason, basis = classify(rel, source, layer)
            entries.append({
                "path": rel, "layer": layer, "classification": category,
                "reason": reason, "basis": basis,
            })

    # Android main is in the upstream host glob; ensure it is visible as an
    # explicit exclusion rather than silently disappearing from the manifest.
    android_main = host_dir / "android_main.c"
    if android_main.is_file() and not any(e["path"] == "android/host/android_main.c" for e in entries):
        entries.append({
            "path": "android/host/android_main.c", "layer": "host",
            "classification": "exclude", "reason": EXCLUDE["android/host/android_main.c"],
            "basis": "explicit",
        })

    entries.sort(key=lambda e: (e["layer"], e["path"]))
    counts = {key: sum(e["classification"] == key for e in entries) for key in ("reuse", "adapt", "exclude")}
    result = {
        "schema": 1,
        "upstream": "https://github.com/phys-winner/pc_decomp_ts2",
        "upstream_commit": PIN,
        "scope": "Source candidates selected by pinned Android builder rules. This is not a complete iOS link manifest and not a compatibility certification.",
        "builder_rules": {
            "host": "tools/build_android.py host_sources(): android/host/*.c minus conditional exclusions, plus android/launcher/native/zipmount.c",
            "renderer": "tools/build_android.py: android/render/*.c (C files only)",
            "shader_compiler": "s2r_glslang.cpp plus explicit GLSLANG_SOURCES from build_android.py; glslang source tree comes from Android NDK shaderc",
            "shader_translation": "Explicit MOJO_SOURCES from build_android.py",
            "generated_game_code": "Not enumerated: requires the user's compatible original executable/DLL, port.json and private generated report.json source lists.",
        },
        "counts": counts,
        "entries": entries,
        "warnings": [
            "reuse means candidate for reuse only; it does not assert iOS compilation or runtime compatibility.",
            "all renderer sources are conservatively classified adapt until a platform-neutral boundary is proven.",
            "this manifest does not include generated Sims2EP9 C files, app launcher sources, UIKit, CoreAudio, MoltenVK, or the final link graph.",
            "do not commit original game binaries or generated proprietary game code to this public repository.",
        ],
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"upstream_commit": PIN, "counts": counts, "output": str(OUT)}, indent=2))
    if counts["exclude"] == 0 or not any(e["path"] == "android/host/android_main.c" and e["classification"] == "exclude" for e in entries):
        raise SystemExit("Android lifecycle source was not explicitly excluded.")

if __name__ == "__main__":
    main()
