#!/usr/bin/env python3
"""Fail-closed checks for early-log buffering and post-open build metadata."""
from pathlib import Path

core = Path("upstream/android/host/core.c").read_text(encoding="utf-8")
queue_path = Path("upstream/android/host/log_queue.inc")
queue = queue_path.read_text(encoding="utf-8") if queue_path.is_file() else ""
main = Path("upstream/android/host/main.c").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


if "#define IOS_EARLY_LOG_CAPACITY 64u" in core:
    require("ios_early_log_lines[IOS_EARLY_LOG_CAPACITY][2048]" in core, "early-log storage missing from core.c")
    require("else if (ios_early_log_count < IOS_EARLY_LOG_CAPACITY)" in core,
            "core.c void_log does not retain pre-open messages")
    require("ios_early_log_lines[ios_early_log_count++]" in core, "core.c early lines are not copied safely")
    open_at = core.index("void void_log_open(const char *path)")
    flush_at = core.index("for (unsigned i = 0; i < ios_early_log_count; ++i)", open_at)
    unlock_at = core.index("pthread_mutex_unlock(&log_lock);", flush_at)
    require(open_at < flush_at < unlock_at, "core.c early lines must flush under log_lock")
    require("ios_early_log_count = 0;" in core[flush_at:unlock_at], "core.c early buffer is not reset")
elif "#define IOS_EARLY_LOG_CAPACITY 64u" in queue:
    require("ios_early_log_lines[IOS_EARLY_LOG_CAPACITY][2048]" in queue, "early-log storage missing from log_queue.inc")
    require("if (__atomic_load_n(&log_fd, __ATOMIC_ACQUIRE) < 0)" in queue,
            "queued logger does not distinguish pre-open from post-open messages")
    require("ios_early_log_lines[ios_early_log_count++]" in queue, "queued logger does not copy early lines")
    open_at = queue.index("void void_log_open(const char *path)")
    flush_at = queue.index("for (unsigned i = 0; i < ios_early_log_count; ++i)", open_at)
    unlock_at = queue.index("pthread_mutex_unlock(&log_q);", flush_at)
    require(open_at < flush_at < unlock_at, "queued early lines must flush while holding log_q")
    require("log_write_line_io(ios_early_log_lines[i], strlen(ios_early_log_lines[i]))" in queue[flush_at:unlock_at],
            "queued early lines are not written to the opened log")
    require("ios_early_log_count = 0;" in queue[flush_at:unlock_at], "queued early buffer is not reset")
else:
    raise SystemExit("FAIL: no bounded early-log implementation found")

open_main = main.index("void_log_open(log_path);")
build_log = main.index('void_log("[build] source_sha=%s')
cache_log = main.index('void_log("[texcache] launcher prepare result=%s')
first_host_log = main.index('void_log("[void] The Sims 2 ARM64 host')
require(open_main < build_log < cache_log < first_host_log,
        "build/cache metadata must be logged after the session file is opened")
for token in ("S2_BUILD_COMMIT_SHA", "S2_BUILD_UPSTREAM_SHA", "S2_BUILD_OPT_LEVEL", "S2_IOS_MAIN_SLICE_NS",
              "S2_TEXCACHE_PREPARE_RESULT", "S2_TEXCACHE_GAME_DIR"):
    require(token in main, "main.c does not read " + token)

print("PASS: pre-open texture-cache diagnostics are buffered and copied into sims2.log")
print("PASS: source SHA, pinned upstream SHA, optimization level and cache result are logged")
