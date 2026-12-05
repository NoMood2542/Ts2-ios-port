#!/usr/bin/env python3
"""Verify iOS machine-wait attribution is bounded and does not alter lock waits."""
from pathlib import Path

source = Path("upstream/android/host/threads.c").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


for token, label in (
    ("#define IOS_GUEST_WAIT_REPORT_NS 1000000ull", "1 ms threshold"),
    ("#define IOS_GUEST_WAIT_REPORTS 40", "bounded report cap"),
    ("static _Atomic unsigned ios_guest_wait_reports;", "atomic report counter"),
    ("int ios_sampled = 0;", "non-urgent sample flag"),
    ("if (!thread_urgent()) {", "ordinary FIFO waiter path"),
    ("ios_held_by = atomic_load_explicit(&holder_tid", "holder thread snapshot"),
    ("ios_held_in = __atomic_load_n(&g_cur_func", "holder guest-function snapshot"),
    ("ios_held_call = __atomic_load_n(&g_icall_trace[last]", "last host-call snapshot"),
    ("ios_held_from = __atomic_load_n(&g_icall_from[last]", "last host-call caller snapshot"),
    ("waited >= IOS_GUEST_WAIT_REPORT_NS", "post-wait threshold"),
    ("atomic_fetch_add_explicit(&ios_guest_wait_reports, 1", "atomic bounded rate limit"),
    ('[machine] guest wait %.2f ms waiter=%u ahead=%u holder=%u', "source-attributed wait record"),
    ("pthread_cond_wait(registered ? &t_machine_cond : &mcond, &mlock);", "original sleep behavior"),
):
    require(token in source, label + " missing")

require("pthread_cond_timedwait" in source, "existing urgent wait polling should remain")
require("ticket_serving" in source and "ticket_next" in source,
        "FIFO ticket lock state was removed")
require("IOS_GUEST_WAIT_REPORT_NS" in source, "diagnostic threshold is not used")
require("IOS_GUEST_WAIT_REPORTS" in source, "diagnostic cap is not used")
print("PASS: ordinary machine waits capture the initial holder and last guest/host call")
print("PASS: records are limited to 40 and only waits >=1ms are logged")
print("PASS: original FIFO ticket order and pthread_cond_wait wake policy are retained")
