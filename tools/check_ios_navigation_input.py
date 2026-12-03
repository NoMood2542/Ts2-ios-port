#!/usr/bin/env python3
"""Regression checks for Android-equivalent Live Mode world-target input on iOS."""
from pathlib import Path

ios = Path("ios/renderer/S2TouchOverlay.m").read_text(encoding="utf-8")
bridge = Path("ios/renderer/S2NativeTouchBridge.m").read_text(encoding="utf-8")
# Skip the launcher-only ABI stubs; the full engine build compiles the branch below.\nbridge = bridge[bridge.index("#else\\n#import"): ]
android = Path("upstream/android/app/src/org/sims2/port/TouchLayer.java").read_text(encoding="utf-8")
jni = Path("upstream/android/host/android_main.c").read_text(encoding="utf-8")
input_c = Path("upstream/android/host/input.c").read_text(encoding="utf-8")


def section(source: str, start: str, end: str) -> str:
    a = source.find(start)
    if a < 0:
        raise SystemExit(f"missing source anchor: {start}")
    b = source.find(end, a + len(start))
    if b < 0:
        raise SystemExit(f"missing source boundary: {end}")
    return source[a:b]


# Android's pointTarget uses nativeMouseMove(..., false). That path creates a
# WM_MOUSEMOVE and DirectInput deltas; mouseWarp intentionally creates only a
# cursor-position message and is not equivalent for scene navigation.
android_click = section(
    android,
    "void pointTarget(GameActivity.WorldTarget target)",
    "void mouseDown(boolean worldTap)",
)
if "GameActivity.nativeMouseMove(" not in android_click or "nativeMouseWarp(" in android_click:
    raise SystemExit("Android pointTarget no longer matches the expected native mouse-move path")

move_jni = section(
    jni,
    "Java_org_sims2_port_GameActivity_nativeMouseMove(",
    "Java_org_sims2_port_GameActivity_nativeMouseWheel(",
)
if "void_input_mouse_move(nx - (int)cx, ny - (int)cy);" not in move_jni:
    raise SystemExit("Android absolute mouse move no longer emits DirectInput motion")

activate = section(
    ios,
    "- (void)activateWorldTarget:",
    "- (BOOL)tryWorldTargetTap",
)
if "s2i_touch_mouse_move(" not in activate or "s2i_touch_mouse_warp(" in activate:
    raise SystemExit("iOS world target must use the Android-equivalent mouse-move path")
if "dispatch_after" not in activate or "s2i_touch_mouse_button(0,0);" not in activate:
    raise SystemExit("iOS world-target click must retain its delayed release")

# touchesEnded used to release button 0 synchronously after finishTap(), which
# cancelled the delayed 90 ms world-target click before the game consumed it.
finish = section(ios, "- (BOOL)finishTap", "- (void)touchesEnded:")
if "if([self tryWorldTargetTap])return YES;" not in finish:
    raise SystemExit("finishTap must report ownership of the world-target click")
ended = section(ios, "- (void)touchesEnded:", "- (void)touchesCancelled:")
if ended.count("BOOL worldTargetTap=[self finishTap];") != 2:
    raise SystemExit("both touch-end paths must preserve world-target click ownership")
if ended.count("if(!worldTargetTap)s2i_touch_mouse_button(0,0);") != 2:
    raise SystemExit("both touch-end paths must avoid premature release of a world-target click")

# Confirm the iOS bridge implements absolute view motion as cursor-relative
# guest motion, just as Android's nativeMouseMove(..., false) does.
bridge_move = section(bridge, "void s2i_touch_mouse_move(", "void s2i_touch_mouse_button(")
if "void_input_cursor(&cx, &cy);" not in bridge_move or "void_input_mouse_move(gx - (int)cx, gy - (int)cy);" not in bridge_move:
    raise SystemExit("iOS bridge mouse-move mapping diverged from Android")

warp = section(input_c, "void void_input_mouse_warp(", "void void_input_mouse_button(")
if "mouse_dx" in warp or "DIMOFS_X" in warp:
    raise SystemExit("upstream mouseWarp unexpectedly changed semantics")

print("PASS: iOS Live Mode world-target navigation matches Android mouse motion and preserves its 90 ms click")
