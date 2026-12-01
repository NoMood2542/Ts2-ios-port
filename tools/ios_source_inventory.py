#!/usr/bin/env python3
"""Static inventory of upstream source files relevant to an iOS build.

This deliberately does not compile or claim that a source is iOS-compatible.
It records the upstream Android builder's host-source rule and inventories the
renderer/platform boundary so the next implementation step is evidence-based.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "upstream"
OUT = Path("ios-source-inventory.json")

def rels(paths):
    return sorted(p.relative_to(ROOT).as_posix() for p in paths if p.is_file())

def platform_hits(path: Path):
    try:
        data = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    patterns = {
        "android_headers": r"#\s*include\s*[<\"](android/|jni\.h|android_native_app_glue)",
        "android_api": r"\b(ANativeWindow|AAssetManager|JNIEnv|JavaVM|AAudio|AUDIO_FORMAT_PCM)\b",
        "linux_api": r"\b(epoll_create|eventfd|signalfd|prctl|tgkill)\b",
        "vulkan_android_wsi": r"VK_USE_PLATFORM_ANDROID_KHR|vkCreateAndroidSurfaceKHR|VK_KHR_android_surface",
        "darwin_existing": r"__APPLE__|TARGET_OS_IPHONE|CAMetalLayer|AudioUnit",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, data)]

def main():
    builder = ROOT / "tools/build_android.py"
    if not builder.is_file():
        raise SystemExit("Pinned upstream tools/build_android.py is missing")
    host = sorted((ROOT / "android/host").glob("*.c"))
    # Default build candidates; release-specific exclusions are conditional upstream.
    # Castaway resolver is only excluded when no Castaway lift report exists.
    host.append(ROOT / "android/launcher/native/zipmount.c")
    render = sorted(list((ROOT / "android/render").glob("*.c")) +
                    list((ROOT / "android/render").glob("*.cpp")))
    critical = [
        "android/host/main.c", "android/host/memory.c", "android/host/guest_jmp.c",
        "android/host/system.c", "android/host/threads.c",
        "android/render/s2r_vulkan.c", "android/render/s2r_vkdriver.c",
        "android/launcher/native/zipmount.c",
    ]
    missing = [p for p in critical if not (ROOT / p).is_file()]
    all_paths = sorted(set(host + render + [builder]))
    inventory = {
        "scope": "static source inventory only; not an iOS build or compatibility verdict",
        "upstream_root": "phys-winner/pc_decomp_ts2",
        "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
        "builder_rule": "tools/build_android.py host_sources(): android/host/*.c minus release/castaway exclusions, plus android/launcher/native/zipmount.c",
        "host_source_candidates": rels(host),
        "renderer_source_candidates": rels(render),
        "platform_markers": {
            p.relative_to(ROOT).as_posix(): platform_hits(p)
            for p in all_paths if platform_hits(p)
        },
        "critical_path_missing": missing,
        "known_nonportable_boundaries": [
            "android/render/s2r_vulkan.c: Android surface extension and ANativeWindow WSI",
            "android/host/android_main.c: Android lifecycle/window/input glue; not a generic host source",
            "android/launcher/native/replacements/aaudio_output.c: Android AAudio backend",
            "android/host/memory.c and guest_jmp.c: guest address reservation and signal/ucontext behavior require Darwin validation",
        ],
        "next_required_work": [
            "Derive an explicit iOS source manifest; do not compile every Android host/render source blindly",
            "Implement Darwin guest-memory/fault-handler compatibility and test on 16 KiB pages",
            "Implement MoltenVK Metal-surface WSI and iOS lifecycle/input/audio adapters",
            "Only then run an arm64-apple-ios compile and link",
        ],
    }
    OUT.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(inventory, indent=2))
    if missing:
        raise SystemExit("Critical upstream paths missing: " + ", ".join(missing))

if __name__ == "__main__":
    main()
