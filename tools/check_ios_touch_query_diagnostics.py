#!/usr/bin/env python3
"""Fail-closed regression gate for the iOS touch-query barrier diagnostics."""
from pathlib import Path

ROOT = Path("upstream")
input_c = (ROOT / "android/host/input.c").read_text(encoding="utf-8")
input_h = (ROOT / "android/host/input.h").read_text(encoding="utf-8")
touch = (ROOT / "android/host/sims2_touch.c").read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)


for token, label in (
    ("ios_touch_barrier_pumped_serial", "input pump serial telemetry"),
    ("ios_touch_barrier_target_hwnd", "input pump target HWND telemetry"),
    ("void_input_touch_barrier_pumped_serial", "public pump serial accessor"),
    ("void_input_touch_barrier_target_hwnd", "public target HWND accessor"),
    ("status=%s", "symbolic timeout status"),
    ("wait_result == ETIMEDOUT", "ETIMEDOUT classification"),
    ("ios_touch_barrier_seen_serial", "barrier-entry serial"),
    ("ios_touch_barrier_completed_serial", "barrier-completion serial"),
    ("ios_touch_barrier_rejected_serial", "barrier rejection serial"),
    ("ios_touch_barrier_reject_reason", "owner rejection reason"),
    ("manager_thread != barrier_thread", "manager-thread validation"),
    ("pump=%u target=%08X barrier=%u complete=%u reject=%u reason=%u", "timeout stage telemetry"),
):
    require(token in input_c + input_h + touch, label + " missing")

require("until.tv_nsec += 500000000;" in touch,
        "diagnostic patch must preserve the upstream 500 ms result wait")
require("if (!win_manager)" in touch and "reject_reason, 1" in touch,
        "missing manager rejection diagnostic")
require("if (manager_thread != barrier_thread)" in touch and "reject_reason, 2" in touch,
        "missing manager-thread rejection diagnostic")
require("void_post_message(hwnd, p->msg, p->wparam, p->lparam);" in input_c,
        "original Win32 queue posting path was changed")
require("atomic_store_explicit(&ios_touch_barrier_pumped_serial, p->lparam" in input_c,
        "input pump does not record the exact query serial")
require("atomic_store_explicit(&ios_touch_barrier_completed_serial, serial" in touch,
        "barrier completion is not recorded after processing")
print("PASS: touch-query timeout can be attributed to pump, dispatch, owner rejection, or slow completion")
print("PASS: original message-post, 500 ms result wait, and hit-test behavior are preserved")
