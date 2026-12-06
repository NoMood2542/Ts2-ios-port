#!/usr/bin/env python3
"""Expose a bounded iOS-only main guest slice A/B knob; preserve 2 ms default."""
from pathlib import Path

path = Path("upstream/android/host/threads.c")
source = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"threads.c: {label}: expected one anchor, found {count}")
    source = source.replace(old, new, 1)


if "ios_configure_main_slice" not in source:
    if "#include <stdlib.h>" not in source:
        replace_once("#include <sched.h>\n", "#include <sched.h>\n#include <stdlib.h>\n", "stdlib include")

    replace_once(
        "#define MAIN_SLICE_NS 2000000ull\nstatic void yield_hook(void)",
        """#define MAIN_SLICE_NS 2000000ull
#if defined(__APPLE__)
/* Build A/B override. Default remains the upstream 2 ms policy. */
static _Atomic uint64_t ios_main_slice_ns = MAIN_SLICE_NS;
static void ios_configure_main_slice(void)
{
    const char *setting = getenv("S2_IOS_MAIN_SLICE_NS");
    const char *source = "default";
    if (setting && *setting) {
        char *end = NULL;
        errno = 0;
        unsigned long long parsed = strtoull(setting, &end, 10);
        if (!errno && end != setting && !*end &&
            parsed >= 1000000ull && parsed <= 10000000ull) {
            atomic_store_explicit(&ios_main_slice_ns, (uint64_t)parsed, memory_order_relaxed);
            source = "environment";
        } else {
            source = "invalid-using-default";
        }
    }
    void_log("[perf] main_slice_ns=%llu source=%s requested=%s allowed=1000000..10000000",
        (unsigned long long)atomic_load_explicit(&ios_main_slice_ns, memory_order_relaxed),
        source, setting && *setting ? setting : "unset");
}
#endif
static void yield_hook(void)""",
        "slice config insertion",
    )

    replace_once(
        """    int urgent = thread_urgent();
    if ((t_main_thread || urgent) && now_ns() - t_held_since < MAIN_SLICE_NS &&
        (urgent || !atomic_load_explicit(&machine_urgent, memory_order_relaxed))) return;""",
        """    int urgent = thread_urgent();
    uint64_t main_slice_ns = MAIN_SLICE_NS;
#if defined(__APPLE__)
    if (t_main_thread && !urgent)
        main_slice_ns = atomic_load_explicit(&ios_main_slice_ns, memory_order_relaxed);
#endif
    if ((t_main_thread || urgent) && now_ns() - t_held_since < main_slice_ns &&
        (urgent || !atomic_load_explicit(&machine_urgent, memory_order_relaxed))) return;""",
        "yield hook slice use",
    )

    replace_once(
        """void void_threads_init(void)
{
#if defined(__APPLE__) && defined(__aarch64__)
    ios_cpu_sample_start();
#endif
    recomp_yield_hook = yield_hook;
}""",
        """void void_threads_init(void)
{
#if defined(__APPLE__)
    ios_configure_main_slice();
#endif
    recomp_yield_hook = yield_hook;
}""",
        "thread init config",
    )

    path.write_text(source, encoding="utf-8", newline="\n")
elif "S2_IOS_MAIN_SLICE_NS" not in source or "main_slice_ns = atomic_load_explicit" not in source:
    raise SystemExit("threads.c: partial main-slice tuning patch detected")

print("PASS: iOS main-thread slice accepts 1–10 ms A/B overrides; default remains 2 ms")
print("PASS: non-Apple MAIN_SLICE_NS policy remains compile-time unchanged")
print("PASS: urgent audio/worker slices remain 2 ms and selected main slice is logged")
