#!/usr/bin/env python3
"""Static parity gate for Android pause/resume and neighborhood save tracking on iOS."""
from pathlib import Path

patch = Path("tools/ios_patch_upstream.py").read_text(encoding="utf-8")
root = Path("ios/App/RootViewController.m").read_text(encoding="utf-8")
bridge = Path("ios/renderer/S2NativeTouchBridge.m").read_text(encoding="utf-8")
touch = Path("ios/renderer/S2TouchOverlay.m").read_text(encoding="utf-8")
metal = Path("ios/renderer/metal_window.m").read_text(encoding="utf-8")
audio = Path("ios/renderer/audio_unit.m").read_text(encoding="utf-8")
build = Path("tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")

checks = {
    "iOS native neighborhood lifecycle API is generated": "int void_neighborhood_active(int interaction)" in patch and "int void_neighborhood_background(void)" in patch,
    "player input invalidates a clean save marker": "int void_neighborhood_input(const char *source)" in patch,
    "app pauses game clock on resign active": "UIApplicationWillResignActiveNotification" in root and "void_clock_pause(1)" in root,
    "app rearms save tracker before resume": "UIApplicationDidBecomeActiveNotification" in root and "void_neighborhood_active(0)" in root,
    "background flushes files and registry": "void_files_flush_for_pause();" in root and "void_registry_flush();" in root,
    "background only marks clean after flush while still backgrounded": "void_neighborhood_background()" in root and "UIApplicationStateBackground" in root,
    "normal game exit flushes and checks save tracker": "game exit flush complete" in root,
    "touch overlay reports first touch and controls": 's2i_touch_neighborhood_input("touch")' in touch and 's2i_touch_neighborhood_input("touch-control")' in touch,
    "synthetic touch cancellation does not invalidate save state": "s2i_touch_key_untracked(0x1Bu,1)" in touch,
    "native touch bridge invalidates on keys and mouse buttons": 'void_neighborhood_input("key")' in bridge and 'void_neighborhood_input("mouse button")' in bridge,
    "hardware keyboard input is tracked": 's2i_touch_neighborhood_input("hardware-key")' in metal,
    "audio producer is woken on pause transitions": "void_audio_wake();" in audio,
    "full build runs lifecycle parity gate": "python tools/check_ios_lifecycle.py" in build,
}
missing = [name for name, ok in checks.items() if not ok]
if missing:
    raise SystemExit("FAIL: " + "; ".join(missing))
print("PASS: iOS pause/resume, background save flush, and neighborhood tracker parity")
