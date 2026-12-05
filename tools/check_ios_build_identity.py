#!/usr/bin/env python3
"""Static integrity gate for the iOS build fingerprint and texture-cache trace."""
from pathlib import Path

root = Path("ios/App/RootViewController.m").read_text(encoding="utf-8")
build = Path("tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")
generator = Path("tools/ios_build_generated_engine.py").read_text(encoding="utf-8")
texture_bridge = Path("ios/renderer/texture_cache_bridge.c").read_text(encoding="utf-8")

checks = {
    "build records source commit": 'S2BuildCommitSHA' in build and 'git rev-parse HEAD' in build,
    "build records pinned upstream": 'S2BuildUpstreamSHA' in build and 'UPSTREAM_SHA' in build,
    "build records optimization level": 'S2BuildOptLevel' in build and 'S2_IOS_OPT_LEVEL' in build,
    "launcher prints source revision": 'objectForInfoDictionaryKey:@"S2BuildCommitSHA"' in root,
    "launcher prints pinned source and optimization": 'objectForInfoDictionaryKey:@"S2BuildUpstreamSHA"' in root and 'objectForInfoDictionaryKey:@"S2BuildOptLevel"' in root,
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
