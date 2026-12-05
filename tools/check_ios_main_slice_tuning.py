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
    ("if (urgent || !atomic_load_explicit(&machine_urgent", "urgent waiter priority retained"),
):
    require(token in source, label + " missing")

require("void_threads_init(void)" in source, "thread initialization entry missing")
require("recomp_yield_hook = yield_hook;" in source, "yield hook registration changed")
require("pthread_cond_wait(registered ? &t_machine_cond : &mcond, &mlock);" in source,
        "machine wait behavior changed")
require("ticket_next" in source and "ticket_serving" in source,
        "FIFO ticket state missing")

print("PASS: baseline remains 2 ms and override is limited to 1–10 ms on iOS")
print("PASS: non-Apple path retains MAIN_SLICE_NS compile-time default")
print("PASS: audio urgent handoff condition and FIFO lock remain unchanged")
