#!/usr/bin/env python3
"""Static regression gate for the iOS ETC2 texture-cache and memory telemetry path."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)


bridge = (ROOT / "ios/renderer/texture_cache_bridge.c").read_text(encoding="utf-8")
renderer = (ROOT / "tools/ios_build_renderer_objects.py").read_text(encoding="utf-8")
renderer_patch = (ROOT / "tools/ios_patch_renderer.py").read_text(encoding="utf-8")
upstream_patch = (ROOT / "tools/ios_patch_upstream.py").read_text(encoding="utf-8")
controller = (ROOT / "ios/App/RootViewController.m").read_text(encoding="utf-8")
build = (ROOT / "tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")
texture_patch = (ROOT / "tools/ios_patch_texture_cache.py").read_text(encoding="utf-8")
upstream_converter = (ROOT / "upstream/android/texconv/s2texconv.cpp").read_text(encoding="utf-8")
upstream_s2tc = (ROOT / "upstream/android/texconv/s2tc.h").read_text(encoding="utf-8")
upstream_api = (ROOT / "upstream/android/texconv/s2texconv.h").read_text(encoding="utf-8")

require('"android/texconv/s2texconv.cpp"' in renderer, "upstream s2texconv.cpp is not compiled for iOS")
for source in ("ProcessRGB.cpp", "Tables.cpp", "Dither.cpp", "Decode.cpp"):
    require(f'"reference/etcpak/{source}"' in renderer, f"ETC2 encoder source missing: {source}")
require('"ios/renderer/texture_cache_bridge.c"' in renderer, "iOS cache bridge is not included in renderer objects")
require("-DS2TC_NO_ASTC=1" in renderer and "-std=c++17" in renderer, "ETC2-only C++ converter flags missing")

require("s2texconv_scan(game_dir" in bridge, "cache scan is not performed")
require("s2texconv_get_progress" in bridge and "s2r_ios_texture_cache_progress" in bridge, "converter progress is not exposed to iOS")
require("s2texconv_convert_sources" in bridge, "cache conversion is not performed")
require("S2TC_FORMAT_ETC2" in bridge and "S2TC_SOURCES_ALL" in bridge, "ETC2/all-DXT conversion policy missing")
require("requested > 2" in bridge and "workers = 1" in bridge,
        "converter worker count is not capped for iPhone memory/thermal budget")
require("status.stale" in bridge, "stale cache is not invalidated")
require("s2r_ios_texture_worker_count" in bridge and "hw.memsize" in bridge,
        "texture conversion is not bounded by physical device memory")
require("timing: cache scan" in bridge and "warm scan" in bridge,
        "texture cache warm/cold timings are not reported")
require("S2TEXCONV_DONE" in bridge and "conversion+commit" in bridge,
        "conversion commit is not verified without repeating the full package scan")
require("post-write verification" not in bridge,
        "cold cache creation repeats a full package inventory after successful atomic commit")
require("ios_patch_texture_cache.py" in build and "S2TC-PACKAGE-SET-V2" in texture_patch,
        "complete package-set cache signature patch is not wired")
require("S2TC_WRITE_FAILURE_DIAGNOSTICS" in texture_patch, "precise cache write diagnostics patch is missing")
for token in ("int *write_error = nullptr", "write_error_offset", "write_error_bytes",
              "statvfs(directory.c_str()", "errno=%d (%s)", "available_bytes="):
    require(token in upstream_converter, f"cache write failure detail missing: {token}")
require("#define S2TC_VERSION 2u" in upstream_s2tc,
        "legacy single-package S2TC cache version is not invalidated")
require("packages_signature(const Source &source, const std::vector<std::string> &files)" in upstream_converter,
        "cache fingerprint is not calculated from the full package inventory")
scan_start = upstream_converter.index("int scan(const Source &source")
scan_end = upstream_converter.index("int remove_conversion(", scan_start)
scan_body = upstream_converter[scan_start:scan_end]
require("game_packages(source)" in scan_body and "packages_signature(source, files)" in scan_body,
        "warm cache scan does not validate the full package set")
require("read_index(" not in scan_body and "texture_probe(source)" not in upstream_converter,
        "cache validation still parses the large probe package index unnecessarily")
require(upstream_converter.count("packages_signature(source, files)") >= 2,
        "conversion and warm-cache validation do not share the package inventory")
require("st_mtimespec" in upstream_converter and "st_mtim" in upstream_converter,
        "cache fingerprint omits high-resolution package modification metadata")
require("package-set signature changed" in upstream_api,
        "converter API still documents single-package cache validity")
require("s2tc_covered(status.converted_sources)" in bridge, "legacy all-source cache headers are not handled")

require("maxVertexInputBindings" in renderer_patch and "default_binding" in renderer_patch,
        "Vulkan constant vertex attributes may still use a hard-coded out-of-range binding")
require("s2texconv_encode_rgba" in renderer_patch and "s2texconv_decode_dxt" in renderer_patch,
        "Apple static codec bindings are missing")
require("Disable optional S2TC cache" not in renderer_patch, "iOS still disables the upstream texture cache")
require("return 0; /* iOS: no Android .so encoder" not in renderer_patch,
        "iOS cache open still forces the RGBA8 fallback")

prepare_at = controller.find("s2r_ios_prepare_texture_cache(game.UTF8String, 2)")
launch_at = controller.find("void_game_main(game.UTF8String")
require(prepare_at >= 0 and launch_at > prepare_at, "texture cache is not prepared before game startup")
require("first launch only" in controller, "first-run texture preparation is not communicated to the user")
require("Preparing textures · %d%% · %lld mip levels" in controller and "dispatch_source_set_event_handler" in controller, "first-run conversion progress is not shown in the launcher")

require("TASK_VM_INFO" in upstream_patch and "phys_footprint" in upstream_patch,
        "Darwin physical-footprint telemetry patch is missing")
require("check_ios_texture_cache.py" in build, "Codemagic full-engine build does not run this regression gate")

print("PASS: iOS ETC2 cache build, preparation, static codec, and phys_footprint telemetry are wired")
