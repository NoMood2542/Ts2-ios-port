#!/usr/bin/env python3
"""Guard the iOS-only main machine-slice A/B control."""
from pathlib import Path

source = Path("upstream/android/host/threads.c").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


for token, label in (
    ("#define MAIN_SLICE_NS 2000000ull", "unchanged 2 ms baseline"),
    ("static _Atomic uint64_t ios_main_slice_ns = MAIN_SLICE_NS;", "iOS atomic setting"),
    ('getenv("S2_IOS_MAIN_SLICE_NS")', "runtime setting"),
    ("parsed >= 1000000ull && parsed <= 10000000ull", "1–10 ms safety bounds"),
    ("main_slice_ns = atomic_load_explicit(&ios_main_slice_ns", "yield hook reads iOS setting"),
    ("source = \"invalid-using-default\"", "invalid setting falls back safely"),
    ('void_log("[perf] main_slice_ns=%llu source=%s requested=%s', "effective-value log"),
    ("ios_configure_main_slice();", "setting parsed once during thread initialization"),
    ("urgent || !atomic_load_explicit(&machine_urgent", "urgent waiter priority retained"),
):
    require(token in source, label + " missing")

yield_hook = source[source.index("static void yield_hook(void)"):source.index("uint32_t void_thread_id(void)")]
require("if (t_main_thread && !urgent)" in yield_hook,
        "A/B override must be isolated to non-urgent main guest thread")
require("uint64_t main_slice_ns = MAIN_SLICE_NS;" in yield_hook,
        "urgent/non-main path must retain upstream 2 ms slice")
require("main_slice_ns = atomic_load_explicit(&ios_main_slice_ns" in yield_hook,
        "main-thread override is not loaded")
require("void_threads_init(void)" in source, "thread initialization entry missing")
require("recomp_yield_hook = yield_hook;" in source, "yield hook registration changed")
require("pthread_cond_wait(registered ? &t_machine_cond : &mcond, &mlock);" in source,
        "machine wait behavior changed")
require("ticket_next" in source and "ticket_serving" in source,
        "FIFO ticket state missing")

print("PASS: baseline remains 2 ms; only non-urgent main thread accepts 1–10 ms override")
print("PASS: non-Apple path retains MAIN_SLICE_NS compile-time default")
print("PASS: urgent audio/worker slice remains 2 ms; urgent handoff and FIFO lock are unchanged")
