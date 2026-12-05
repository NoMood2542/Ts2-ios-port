#!/usr/bin/env python3
"""Static integrity gate for the iOS build fingerprint and texture-cache trace."""
from pathlib import Path

root = Path("ios/App/RootViewController.m").read_text(encoding="utf-8")
build = Path("tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")
generator = Path("tools/ios_build_generated_engine.py").read_text(encoding="utf-8")
startup_patch = Path("tools/ios_runtime_startup_log.py").read_text(encoding="utf-8")
main_slice_patch = Path("tools/ios_main_slice_tuning.py").read_text(encoding="utf-8")
texture_bridge = Path("ios/renderer/texture_cache_bridge.c").read_text(encoding="utf-8")

checks = {
    "build records source commit": 'S2BuildCommitSHA' in build and 'git rev-parse HEAD' in build,
    "build records pinned upstream": 'S2BuildUpstreamSHA' in build and 'UPSTREAM_SHA' in build,
    "build records optimization level": 'S2BuildOptLevel' in build and 'S2_IOS_OPT_LEVEL' in build,
    "build records main slice": 'S2BuildMainSliceNS' in build and 'S2_IOS_MAIN_SLICE_NS' in build,
    "build validates main slice range": '1000000 || S2_IOS_MAIN_SLICE_NS > 10000000' in build,
    "build rejects oversized main slice input before arithmetic": ' ${#S2_IOS_MAIN_SLICE_NS} > 8 ' in build,
    "launcher prints source revision": 'objectForInfoDictionaryKey:@"S2BuildCommitSHA"' in root,
    "launcher prints pinned source and optimization": 'objectForInfoDictionaryKey:@"S2BuildUpstreamSHA"' in root and 'objectForInfoDictionaryKey:@"S2BuildOptLevel"' in root,
    "launcher passes selected main slice to runtime": 'objectForInfoDictionaryKey:@"S2BuildMainSliceNS"' in root and 'setenv("S2_IOS_MAIN_SLICE_NS"' in root,
    "launcher passes build identity to the native log": all(x in root for x in (
        'setenv("S2_BUILD_COMMIT_SHA"', 'setenv("S2_BUILD_UPSTREAM_SHA"', 'setenv("S2_BUILD_OPT_LEVEL"')),
    "launcher passes texture-cache result to the native log": all(x in root for x in (
        'setenv("S2_TEXCACHE_PREPARE_RESULT"', 'setenv("S2_TEXCACHE_GAME_DIR"')),
    "Codemagic applies the early-log persistence patch": 'python tools/ios_runtime_startup_log.py' in build,
    "Codemagic gates the early-log persistence patch": 'python tools/check_ios_runtime_startup_log.py' in build,
    "session log records selected main slice": 'getenv("S2_IOS_MAIN_SLICE_NS")' in startup_patch and 'main_slice_ns=%s' in startup_patch,
    "main slice patch is applied and checked by Codemagic": 'python tools/ios_main_slice_tuning.py' in build and 'python tools/check_ios_main_slice_tuning.py' in build,
    "main slice patch retains 2 ms default": '#define MAIN_SLICE_NS 2000000ull' in main_slice_patch and 'S2_IOS_MAIN_SLICE_NS' in main_slice_patch,
    "startup logger preserves pre-open lines": all(x in startup_patch for x in (
        'IOS_EARLY_LOG_CAPACITY', 'ios_early_log_lines', 'void_log_open(log_path)')),
    "texture preparation start is observable": '[texcache] launcher prepare begin' in root,
    "texture preparation result is observable": '[texcache] launcher prepare result=%d' in root,
    "cache bridge success/failure paths remain instrumented": all(x in texture_bridge for x in (
        '[texcache] iOS scan failed', '[texcache] iOS ETC2 cache valid',
        '[texcache] building ETC2 cache', '[texcache] iOS conversion failed',
        '[texcache] iOS ETC2 cache committed')),
    "generated engine default is benchmark-safe O2": 'os.environ.get("S2_IOS_OPT_LEVEL", "-O2")' in generator,
}
missing = [name for name, ok in checks.items() if not ok]
if missing:
    raise SystemExit("FAIL: " + "; ".join(missing))
print("PASS: every IPA carries source/upstream/optimization identity in Info.plist")
print("PASS: launcher logs texture preparation entry/result and converter emits terminal state")
print("PASS: -O2 remains the reproducible default; -O3 is explicit A/B opt-in")
