#!/usr/bin/env python3
"""Fail-closed checks for early-log buffering and post-open build metadata."""
from pathlib import Path

core = Path("upstream/android/host/core.c").read_text(encoding="utf-8")
main = Path("upstream/android/host/main.c").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


require("#define IOS_EARLY_LOG_CAPACITY 64u" in core, "bounded early-log capacity missing")
require("ios_early_log_lines[IOS_EARLY_LOG_CAPACITY][2048]" in core, "early-log storage missing")
require("else if (ios_early_log_count < IOS_EARLY_LOG_CAPACITY)" in core,
        "void_log does not retain messages emitted before the log file opens")
require("ios_early_log_lines[ios_early_log_count++]" in core, "early log lines are not copied safely")
open_at = core.index("void void_log_open(const char *path)")
flush_at = core.index("for (unsigned i = 0; i < ios_early_log_count; ++i)", open_at)
unlock_at = core.index("pthread_mutex_unlock(&log_lock);", flush_at)
require(open_at < flush_at < unlock_at, "early lines must flush under log_lock immediately after the log opens")
require("ios_early_log_count = 0;" in core[flush_at:unlock_at], "early log buffer is not reset after flush")

open_main = main.index("void_log_open(log_path);")
build_log = main.index('void_log("[build] source_sha=%s')
require("main_slice_ns=%s" in main[build_log:cache_log if "cache_log" in locals() else len(main)], "session log does not record configured main slice")
cache_log = main.index('void_log("[texcache] launcher prepare result=%s')
first_host_log = main.index('void_log("[void] The Sims 2 ARM64 host')
require(open_main < build_log < cache_log < first_host_log,
        "build/cache metadata must be logged after the session file is opened")
for token in ("S2_BUILD_COMMIT_SHA", "S2_BUILD_UPSTREAM_SHA", "S2_BUILD_OPT_LEVEL", "S2_IOS_MAIN_SLICE_NS",
              "S2_TEXCACHE_PREPARE_RESULT", "S2_TEXCACHE_GAME_DIR"):
    require(token in main, "main.c does not read " + token)

print("PASS: pre-open texture-cache diagnostics are buffered and copied into sims2.log")
print("PASS: source SHA, pinned upstream SHA, optimization level and cache result are logged")
