#!/usr/bin/env python3
"""Preserve pre-engine startup diagnostics in the real per-session sims2.log."""
from pathlib import Path

ROOT = Path("upstream")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


core_path = ROOT / "android/host/core.c"
core = core_path.read_text(encoding="utf-8")
queue_path = ROOT / "android/host/log_queue.inc"
queue = queue_path.read_text(encoding="utf-8") if queue_path.is_file() else ""

if "IOS_EARLY_LOG_CAPACITY" not in core and "IOS_EARLY_LOG_CAPACITY" not in queue:
    old_core_anchor = """static pthread_mutex_t log_lock = PTHREAD_MUTEX_INITIALIZER;
static FILE *log_file;
static atomic_int log_in_signal;"""
    if old_core_anchor in core:
        core = replace_once(
            core,
            old_core_anchor,
            """static pthread_mutex_t log_lock = PTHREAD_MUTEX_INITIALIZER;
static FILE *log_file;
static atomic_int log_in_signal;

/* Texture conversion and launcher setup can log before void_game_main opens
 * sims2.log. Retain a small bounded prefix and flush it when the file opens. */
#define IOS_EARLY_LOG_CAPACITY 64u
static char ios_early_log_lines[IOS_EARLY_LOG_CAPACITY][2048];
static unsigned ios_early_log_count;""",
            "core.c early-log storage",
        )
        core = replace_once(
            core,
            """    if (log_file) setvbuf(log_file, NULL, _IOLBF, 0);
    pthread_mutex_unlock(&log_lock);""",
            """    if (log_file) {
        setvbuf(log_file, NULL, _IOLBF, 0);
        for (unsigned i = 0; i < ios_early_log_count; ++i)
            fprintf(log_file, "%s\\n", ios_early_log_lines[i]);
        if (ios_early_log_count) fflush(log_file);
        ios_early_log_count = 0;
    }
    pthread_mutex_unlock(&log_lock);""",
            "core.c logger-open flush",
        )
        core = replace_once(
            core,
            """    if (log_file) fprintf(log_file, "%s\\n", line);
#ifdef __ANDROID__""",
            """    if (log_file) fprintf(log_file, "%s\\n", line);
    else if (ios_early_log_count < IOS_EARLY_LOG_CAPACITY)
        snprintf(ios_early_log_lines[ios_early_log_count++],
            sizeof ios_early_log_lines[0], "%s", line);
#ifdef __ANDROID__""",
            "core.c pre-open capture",
        )
        core_path.write_text(core, encoding="utf-8", newline="\n")
    elif queue:
        queue = replace_once(
            queue,
            "static int log_writer_state; /* 0 stopped, 1 running, 2 starting */",
            """static int log_writer_state; /* 0 stopped, 1 running, 2 starting */

/* UIKit texture preparation can log before the engine opens sims2.log.
 * The queue lock also protects this bounded pre-open buffer. */
#define IOS_EARLY_LOG_CAPACITY 64u
static char ios_early_log_lines[IOS_EARLY_LOG_CAPACITY][2048];
static unsigned ios_early_log_count;""",
            "log_queue.inc early-log storage",
        )
        queue = replace_once(
            queue,
            """        }
    }
#ifdef __ANDROID__
    __android_log_write(ANDROID_LOG_INFO, "Sims2", line);""",
            """        }
    } else {
        pthread_mutex_lock(&log_q);
        if (__atomic_load_n(&log_fd, __ATOMIC_ACQUIRE) < 0) {
            if (ios_early_log_count < IOS_EARLY_LOG_CAPACITY)
                snprintf(ios_early_log_lines[ios_early_log_count++],
                    sizeof ios_early_log_lines[0], "%s", line);
        } else {
            (void)lq_push_line(line, length);
        }
        pthread_mutex_unlock(&log_q);
    }
#ifdef __ANDROID__
    __android_log_write(ANDROID_LOG_INFO, "Sims2", line);""",
            "log_queue.inc pre-open capture",
        )
        queue = replace_once(
            queue,
            """    __atomic_store_n(&log_fd, log_file ? fileno(log_file) : -1, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&log_io);""",
            """    __atomic_store_n(&log_fd, log_file ? fileno(log_file) : -1, __ATOMIC_RELEASE);
    if (log_file) {
        pthread_mutex_lock(&log_q);
        for (unsigned i = 0; i < ios_early_log_count; ++i)
            log_write_line_io(ios_early_log_lines[i], strlen(ios_early_log_lines[i]));
        ios_early_log_count = 0;
        pthread_mutex_unlock(&log_q);
    }
    pthread_mutex_unlock(&log_io);""",
            "log_queue.inc logger-open flush",
        )
        queue_path.write_text(queue, encoding="utf-8", newline="\n")
    else:
        raise SystemExit("no supported logger implementation found for early-log buffering")
elif "ios_early_log_lines" not in core and "ios_early_log_lines" not in queue:
    raise SystemExit("partial early-log patch detected")

main_path = ROOT / "android/host/main.c"
main = main_path.read_text(encoding="utf-8")
if "[build] source_sha=%s" not in main:
    if "#include <stdlib.h>" not in main:
        main = replace_once(
            main,
            "#include <unistd.h>",
            """#include <stdlib.h>
#include <unistd.h>""",
            "main.c stdlib include",
        )
    main = replace_once(
        main,
        """    void_log_open(log_path);
    void_log("[void] The Sims 2 ARM64 host: game=%s data=%s images=%s", game, data, images);""",
        """    void_log_open(log_path);
    const char *ios_build_sha = getenv("S2_BUILD_COMMIT_SHA");
    const char *ios_upstream_sha = getenv("S2_BUILD_UPSTREAM_SHA");
    const char *ios_build_opt = getenv("S2_BUILD_OPT_LEVEL");
    const char *ios_main_slice_ns = getenv("S2_IOS_MAIN_SLICE_NS");
    const char *ios_texcache_result = getenv("S2_TEXCACHE_PREPARE_RESULT");
    const char *ios_texcache_game = getenv("S2_TEXCACHE_GAME_DIR");
    void_log("[build] source_sha=%s upstream_sha=%s opt=%s main_slice_ns=%s",
        ios_build_sha ? ios_build_sha : "unknown",
        ios_upstream_sha ? ios_upstream_sha : "unknown",
        ios_build_opt ? ios_build_opt : "unknown",
        ios_main_slice_ns ? ios_main_slice_ns : "unknown");
    void_log("[texcache] launcher prepare result=%s game=%s",
        ios_texcache_result ? ios_texcache_result : "unknown",
        ios_texcache_game ? ios_texcache_game : game);
    void_log("[void] The Sims 2 ARM64 host: game=%s data=%s images=%s", game, data, images);""",
        "main.c post-open identity log",
    )
    main_path.write_text(main, encoding="utf-8", newline="\n")
elif "ios_texcache_result" not in main:
    raise SystemExit("main.c: partial build/cache identity patch detected")

print("PASS: pre-open void_log messages are buffered and flushed into sims2.log")
print("PASS: session log records source SHA, pinned upstream SHA, optimization and cache result")
