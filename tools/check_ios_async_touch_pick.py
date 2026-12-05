#!/usr/bin/env python3
"""Fail-closed checks for asynchronous iOS touch picking and camera telemetry."""
from pathlib import Path

root = Path("upstream")
header = (root / "android/host/sims2_settings.h").read_text(encoding="utf-8")
touch = (root / "android/host/sims2_touch.c").read_text(encoding="utf-8")

required = [
    "s2_touch_ui_pick_begin", "s2_touch_ui_pick_poll", "s2_touch_ui_pick_cancel",
    "void_input_touch_barrier(serial)", "pick_radius = -side", "pick_done == serial", "pick_running == serial", "if (pending && !command && !step) { pick_pending = 0; pick_running = serial; }", "if (pick_running == serial) pick_running = 0",
    "pick_serial != serial || (!pick_pending && pick_running != serial)", "camera_queue_trace_logs",
    "[touch-ui-async] queued", "[touch-ui-async] complete", "[camera-queue]", "[camera-apply]", "touch_camera_apply(camera_dx",
]
required += ["S2_IOS_ASYNC_PICK_SLOT_GUARDS","!pick_running && (!pick_pending || ui_command_kind == S2_UI_CAMERA)","!pick_pending && !pick_running","pick_running || (pick_pending && !ui_command_kind)","pick_pending || pick_running","reason=queryBusy"]
for token in required:
    if token not in header + touch:
        raise SystemExit("FAIL: missing async touch/camera diagnostic token: " + token)

# The synchronous API remains available for existing Android callers. The async API
# must not introduce a timed wait, sleep, or guest hit-test on the UIKit producer.
begin = touch.split("uint32_t s2_touch_ui_pick_begin", 1)[1].split("int s2_touch_ui_pick_poll", 1)[0]
poll = touch.split("int s2_touch_ui_pick_poll", 1)[1].split("void s2_touch_ui_pick_cancel", 1)[0]
for forbidden in ("pthread_cond_timedwait", "usleep(", "nanosleep(", "touch_input_pick("):
    if forbidden in begin or forbidden in poll:
        raise SystemExit("FAIL: async producer/poll path performs blocking or guest hit testing: " + forbidden)
if "return point && side > 0 && side <= 512 ? touch_query(x, y, -side, point, 0, NULL) : 0;" not in touch:
    raise SystemExit("FAIL: original synchronous API semantics were unexpectedly changed")
if "void_input_touch_barrier(serial)" not in begin:
    raise SystemExit("FAIL: async query is not routed through the input owner's existing barrier")
print("PASS: iOS async UI-pick queues through the native owner and never blocks while polling")
print("PASS: Android synchronous UI-pick behavior is retained")
print("PASS: bounded camera queue/apply diagnostics are present")
