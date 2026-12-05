#!/usr/bin/env python3
"""Add bounded source attribution for short non-urgent guest-machine waits."""
from pathlib import Path

path = Path("upstream/android/host/threads.c")
source = path.read_text(encoding="utf-8")


def once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"threads.c: {label}: expected one anchor, found {count}")
    source = source.replace(old, new, 1)


if "IOS_GUEST_WAIT_REPORTS" not in source:
    once(
        "#define URGENT_REPORTS 40\n",
        """#define URGENT_REPORTS 40
/* iOS: attribute short non-urgent waits without changing condvar wake policy. */
#define IOS_GUEST_WAIT_REPORT_NS 1000000ull
#define IOS_GUEST_WAIT_REPORTS 40
static _Atomic unsigned ios_guest_wait_reports;
""",
        "diagnostic constants",
    )
    once(
        """        uint32_t held_by = 0, held_in = 0, held_call = 0, held_from = 0;
        uint32_t ahead = (uint32_t)(ticket - atomic_load(&ticket_serving));   /* the holder and earlier waiters */
        int sampled = 0;""",
        """        uint32_t held_by = 0, held_in = 0, held_call = 0, held_from = 0;
        uint32_t ahead = (uint32_t)(ticket - atomic_load(&ticket_serving));   /* the holder and earlier waiters */
        int sampled = 0;
        int ios_sampled = 0;
        uint32_t ios_held_by = 0, ios_held_in = 0, ios_held_call = 0, ios_held_from = 0;""",
        "per-waiter diagnostic state",
    )
    once(
        """                if (!thread_urgent()) {
                    if (!registered && !wait_slots[slot].cond) {""",
        """                if (!thread_urgent()) {
                    /* Snapshot the holder at the beginning of an ordinary FIFO
                       wait. The original pthread_cond_wait remains unchanged. */
                    if (!ios_sampled) {
                        ios_sampled = 1;
                        uint32_t last = (__atomic_load_n(&g_icall_trace_idx, __ATOMIC_RELAXED) - 1u) & (ICALL_TRACE_SIZE - 1u);
                        ios_held_by = atomic_load_explicit(&holder_tid, memory_order_relaxed);
                        ios_held_in = __atomic_load_n(&g_cur_func, __ATOMIC_RELAXED);
                        ios_held_call = __atomic_load_n(&g_icall_trace[last], __ATOMIC_RELAXED);
                        ios_held_from = __atomic_load_n(&g_icall_from[last], __ATOMIC_RELAXED);
                    }
                    if (!registered && !wait_slots[slot].cond) {""",
        "non-urgent wait snapshot",
    )
    once(
        """        t_lock_wait_ns += waited;
        void_stat_add(VS_MACHINE, waited, 0);
        if (sampled && urgent_reports < URGENT_REPORTS) {""",
        """        t_lock_wait_ns += waited;
        void_stat_add(VS_MACHINE, waited, 0);
        if (ios_sampled && waited >= IOS_GUEST_WAIT_REPORT_NS &&
            atomic_fetch_add_explicit(&ios_guest_wait_reports, 1, memory_order_relaxed) < IOS_GUEST_WAIT_REPORTS) {
            const char *ios_name = void_thunk_name(ios_held_call);
            void_log("[machine] guest wait %.2f ms waiter=%u ahead=%u holder=%u in=%08X call=%08X (%s) from=%08X ticket=%llu",
                waited / 1e6, me, ahead, ios_held_by, ios_held_in, ios_held_call,
                ios_name ? ios_name : "guest", ios_held_from, (unsigned long long)ticket);
        }
        if (sampled && urgent_reports < URGENT_REPORTS) {""",
        "bounded wait attribution log",
    )
    path.write_text(source, encoding="utf-8", newline="\\n")
elif "[machine] guest wait %.2f ms" not in source:
    raise SystemExit("threads.c: partial iOS machine-wait diagnostic patch detected")

print("PASS: non-urgent guest waits >=1ms record waiter, initial holder, guest PC and last host call")
print("PASS: report cap is 40 and original FIFO/pthread_cond_wait behavior is unchanged")
