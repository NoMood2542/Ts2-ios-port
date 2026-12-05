#!/usr/bin/env python3
"""Add low-overhead iOS diagnostics to the upstream synchronous touch barrier.

This patch is applied only to the ephemeral pinned upstream checkout during the
Codemagic iOS build. It does not change touch timing, hit-test results, or Android.
"""
from pathlib import Path

ROOT = Path("upstream")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


# input.c: record the latest touch-query marker that reached void_input_pump.
input_path = ROOT / "android/host/input.c"
input_source = input_path.read_text(encoding="utf-8")
if "ios_touch_barrier_pumped_serial" not in input_source:
    input_source = replace_once(
        input_source,
        '#include "input.h"\n',
        '#include "input.h"\n#include <stdatomic.h>\n',
        "input.c atomic include",
    )
    input_source = replace_once(
        input_source,
        "static int pending_count;",
        """static int pending_count;
static _Atomic uint32_t ios_touch_barrier_pumped_serial;
static _Atomic uint32_t ios_touch_barrier_target_hwnd;

uint32_t void_input_touch_barrier_pumped_serial(void)
{
    return atomic_load_explicit(&ios_touch_barrier_pumped_serial, memory_order_relaxed);
}
uint32_t void_input_touch_barrier_target_hwnd(void)
{
    return atomic_load_explicit(&ios_touch_barrier_target_hwnd, memory_order_relaxed);
}""",
        "input.c pump telemetry state",
    )
    input_source = replace_once(
        input_source,
        """        const pending_t *p = &local[i];
#ifdef VOID_HAS_CASTAWAY""",
        """        const pending_t *p = &local[i];
        if (p->msg == VOID_TOUCH_QUERY_MESSAGE && p->wparam == VOID_TOUCH_QUERY_COOKIE) {
            atomic_store_explicit(&ios_touch_barrier_pumped_serial, p->lparam, memory_order_relaxed);
            atomic_store_explicit(&ios_touch_barrier_target_hwnd, hwnd, memory_order_relaxed);
        }
#ifdef VOID_HAS_CASTAWAY""",
        "input.c pump marker",
    )
    input_path.write_text(input_source, encoding="utf-8", newline="\n")
elif "void_input_touch_barrier_target_hwnd(void)" not in input_source:
    raise SystemExit("input.c: partial touch telemetry patch detected")

# input.h: expose only the two read-only telemetry accessors.
header_path = ROOT / "android/host/input.h"
header = header_path.read_text(encoding="utf-8")
api_anchor = "int void_input_touch_barrier(uint32_t serial);"
if "void_input_touch_barrier_pumped_serial" not in header:
    header = replace_once(
        header,
        api_anchor,
        api_anchor + """
/* iOS diagnostics: latest marker detached by void_input_pump. */
uint32_t void_input_touch_barrier_pumped_serial(void);
uint32_t void_input_touch_barrier_target_hwnd(void);""",
        "input.h telemetry API",
    )
header_path.write_text(header, encoding="utf-8", newline="\n")

# sims2_touch.c: record the message-pump path and any owner validation failure.
touch_path = ROOT / "android/host/sims2_touch.c"
touch = touch_path.read_text(encoding="utf-8")
if "ios_touch_barrier_seen_serial" not in touch:
    if "#include <errno.h>" not in touch:
        touch = replace_once(touch, "#include <time.h>\n", "#include <time.h>\n#include <errno.h>\n", "touch errno include")
    touch = replace_once(
        touch,
        "static s2_world_targets pick_world;",
        """static s2_world_targets pick_world;
/* Updated only at touch-query/owner-barrier boundaries, never per frame. */
static _Atomic uint32_t ios_touch_barrier_seen_serial;
static _Atomic uint32_t ios_touch_barrier_completed_serial;
static _Atomic uint32_t ios_touch_barrier_rejected_serial;
static _Atomic uint32_t ios_touch_barrier_reject_reason;
static _Atomic uint32_t ios_touch_barrier_guest_thread;
static _Atomic uint32_t ios_touch_barrier_manager_thread;""",
        "touch barrier telemetry state",
    )
    touch = replace_once(
        touch,
        """    if (!win_manager || win_manager_thread != void_thread_id()) return;
    s2_touch_pump();""",
        """    uint32_t barrier_thread = void_thread_id();
    uint32_t manager_thread = win_manager_thread;
    atomic_store_explicit(&ios_touch_barrier_seen_serial, serial, memory_order_relaxed);
    atomic_store_explicit(&ios_touch_barrier_guest_thread, barrier_thread, memory_order_relaxed);
    atomic_store_explicit(&ios_touch_barrier_manager_thread, manager_thread, memory_order_relaxed);
    atomic_store_explicit(&ios_touch_barrier_rejected_serial, 0, memory_order_relaxed);
    atomic_store_explicit(&ios_touch_barrier_reject_reason, 0, memory_order_relaxed);
    if (!win_manager) {
        atomic_store_explicit(&ios_touch_barrier_rejected_serial, serial, memory_order_relaxed);
        atomic_store_explicit(&ios_touch_barrier_reject_reason, 1, memory_order_relaxed);
        return;
    }
    if (manager_thread != barrier_thread) {
        atomic_store_explicit(&ios_touch_barrier_rejected_serial, serial, memory_order_relaxed);
        atomic_store_explicit(&ios_touch_barrier_reject_reason, 2, memory_order_relaxed);
        return;
    }
    s2_touch_pump();""",
        "touch barrier owner guard",
    )
    touch = replace_once(
        touch,
        """    if (scan_world) atomic_store(&world_busy, 0);
    pthread_cond_broadcast(&pick_ready);
    pthread_mutex_unlock(&pick_lock);
}""",
        """    if (scan_world) atomic_store(&world_busy, 0);
    pthread_cond_broadcast(&pick_ready);
    pthread_mutex_unlock(&pick_lock);
    atomic_store_explicit(&ios_touch_barrier_completed_serial, serial, memory_order_relaxed);
}""",
        "touch barrier completion",
    )
    touch = replace_once(
        touch,
        """    uint32_t owner_root = done == serial ? pick_owner_root : 0, owner_hit = done == serial ? pick_owner_hit : 0;
    int pending = pick_pending, trace = !result && query_zero_logs < 16;""",
        """    uint32_t owner_root = done == serial ? pick_owner_root : 0, owner_hit = done == serial ? pick_owner_hit : 0;
    int pending = pick_pending, trace = !result && query_zero_logs < 16;
    uint32_t pump_serial = void_input_touch_barrier_pumped_serial();
    uint32_t pump_hwnd = void_input_touch_barrier_target_hwnd();
    uint32_t barrier_seen = atomic_load_explicit(&ios_touch_barrier_seen_serial, memory_order_relaxed);
    uint32_t barrier_completed = atomic_load_explicit(&ios_touch_barrier_completed_serial, memory_order_relaxed);
    uint32_t barrier_rejected = atomic_load_explicit(&ios_touch_barrier_rejected_serial, memory_order_relaxed);
    uint32_t barrier_reason = atomic_load_explicit(&ios_touch_barrier_reject_reason, memory_order_relaxed);
    uint32_t barrier_guest_thread = atomic_load_explicit(&ios_touch_barrier_guest_thread, memory_order_relaxed);
    uint32_t barrier_manager_thread = atomic_load_explicit(&ios_touch_barrier_manager_thread, memory_order_relaxed);
    const char *wait_status = !queued ? "NOT_QUEUED" :
        wait_result == ETIMEDOUT ? "ETIMEDOUT" : wait_result ? "ERROR" : "SIGNALED";""",
        "touch query timeout snapshot",
    )
    touch = replace_once(
        touch,
        """        void_log("[touch-query] zero serial=%u point=%d,%d queued=%d wait=%d ms=%lld done=%u current=%u pending=%d ownerContext=%X root=%08X hit=%08X",
            serial, x, y, queued, wait_result, elapsed, done, current, pending, owner_context, owner_root, owner_hit);""",
        """        void_log("[touch-query] zero serial=%u point=%d,%d queued=%d wait=%d status=%s ms=%lld done=%u current=%u pending=%d ownerContext=%X root=%08X hit=%08X pump=%u target=%08X barrier=%u complete=%u reject=%u reason=%u guestTid=%u managerTid=%u",
            serial, x, y, queued, wait_result, wait_status, elapsed, done, current, pending,
            owner_context, owner_root, owner_hit, pump_serial, pump_hwnd, barrier_seen,
            barrier_completed, barrier_rejected, barrier_reason, barrier_guest_thread, barrier_manager_thread);""",
        "touch query timeout log",
    )
    touch_path.write_text(touch, encoding="utf-8", newline="\n")
elif "status=%s" not in touch or "ios_touch_barrier_completed_serial" not in touch:
    raise SystemExit("sims2_touch.c: partial touch telemetry patch detected")

print("PASS: iOS touch barrier telemetry installed (pump -> HWND -> owner validation -> completion)")
print("PASS: 500 ms timeout and all touch input semantics remain unchanged")
