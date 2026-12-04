# iOS Touch Parity — verified checkpoint

Date: 2026-12-04  
Branch: `work/ios-audit-closure`  
Latest recorded branch commit before this report update: `aeb4724801f3d1393857940aebb44b9af9f3e888`  
Pinned Android upstream: `phys-winner/pc_decomp_ts2@3bebe11e1067af564a3e43e3b943a6a8ed82413b`

## Implemented on iOS

The iOS `S2TouchOverlay` now covers these Android touch behaviors:

- Scrollable UI targets use the same `hitKind & 9` eligibility rule.
- UI hit-test calls during movement are limited to catalog-origin drags; ordinary world/camera drags do not issue a native UI pick on every move.
- Lot-info scrolling uses native catalog scroll; other scrollable widgets use mouse-wheel events, positioned with relative mouse motion.
- Scroll increments match Android's 120/256-unit steps and the accumulator is bounded to eight steps.
- Inertial scrolling captures the native scroll-owner token on touch-down, samples coalesced UIKit touch positions, submits owner-validated native fling events on a 60 Hz display link, and cancels on new touch or invalid origin.
- Fling speed is capped at 4,000 points/second; unaccepted pending scroll distance is bounded to eight steps.
- Native widget swipe flags 256/512 enable horizontal/vertical swipes, with Android's 64/40-point steps, bounded accumulation and the one-page neighborhood chooser rule.
- Time-speed swipe reads the current speed from native hit flags, updates the 0–3 speed state only after an accepted native scroll, and displays a centered 4-level time-speed indicator while the gesture is active.
- A native swipe-feedback bridge exposes the source engine's atomic swipe receipt to UIKit. The overlay polls briefly after a successful swipe and displays the accepted section/speed label with position/count feedback and an accessibility announcement.
- Three-finger floor switching is implemented: the third touch must arrive within 250 ms; all three current touch points must hit the world; the initial chord must remain within Android-compatible movement tolerance; and all three fingers must move at least 48 points vertically in the same direction with limited horizontal deviation. It sends one Page Up (`0x21`) or Page Down (`0x22`) key event and consumes the pointer release.
- A second finger cancels widget-swipe mode, and a released/cancelled chord cannot be reused to start a late floor gesture.
- The launcher exposes a persisted **UI swipe controls** switch. It defaults to ON to match Android's `ui_swipe_controls=true`; changing it is saved through `NSUserDefaults`, and the touch overlay respects the saved value.

## Verification evidence

- GitHub Actions `iOS Touch Gesture Parity`, run [47373201736](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47373201736): **SUCCESS**. It validates scroll/fling lifecycle, widget/time swipes, native swipe-feedback bridge declaration, persisted launcher preference, and `bash -n tools/codemagic_full_engine_build.sh`.
- GitHub Actions `iOS Touch Gesture Parity`, run [47372419253](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372419253): **SUCCESS** on the implementation checkpoint; five test groups passed.
- GitHub Actions `iOS Touch Objective-C Syntax`, run [47372412245](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372412245): **SUCCESS**. Xcode 16.4 / iOS 18.5 SDK syntax-compiled `S2TouchOverlay.m`, the launcher-only `S2NativeTouchBridge.m` stub, and `RootViewController.m` for `arm64-apple-ios16.0`.
- A new macOS workflow run [47373193094](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47373193094) was queued to compile the **full-engine** (non-launcher-stub) `S2NativeTouchBridge.m` against headers from the pinned upstream commit. Its result is **PENDING** at this checkpoint; it must not be treated as a pass.
- Compile warnings on the prior launcher compile only: deprecated `UIButton.contentEdgeInsets` and missing nullability annotations in `S2ZipImporter.h`. No compile errors on that run.
- GitHub Actions `iOS CopyFile Lock Release Regression`, run [47365544681](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47365544681): **SUCCESS** for the pinned upstream file-copy patch and C harness.
- GitHub Actions `iOS Cleanup Diagnostic Regression`, run [47312660715](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47312660715): **SUCCESS** for the separate cleanup-diagnostic work.

## Full-build readiness

- `codemagic.yaml` includes `work/ios-audit-closure` in the push-trigger branch patterns for `ios-full-engine-build`.
- `tools/codemagic_full_engine_build.sh` now runs `tools/test_ios_touch_gesture.py` and compiles the non-launcher-stub native bridge against the pinned upstream host headers before code generation. It also syntax-checks `RootViewController.m`.
- GitHub Actions run [47373201736](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47373201736) validates the full-build script's Bash syntax.
- No completed Codemagic full-engine run, final link, unsigned IPA artifact, or physical-device test has been verified in this checkpoint.

## Remaining gaps / unknowns

- No full generated engine build, final link, IPA packaging or Codemagic result is confirmed yet.
- The full-engine native bridge syntax job [47373193094](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47373193094) remains pending; this specifically guards the native `s2_touch_swipe_feedback()` call in the full-engine branch.
- No new IPA has been installed or exercised on a physical iPhone. Scrolling, fling feel, time-speed changes, section feedback, three-finger floor switching, preference toggle and camera interaction remain device-unverified.
- The launcher preference is changed before entering gameplay; there is no in-game settings panel for changing it mid-session.
- CopyFile wrapper timing (`files_flush_all` versus copy body) is instrumented, but the diagnostic log has not been collected from a rebuilt iOS app. The runtime Machine-Lock stall's exact stage remains **UNKNOWN**.
- Passing source/CI tests does not prove every native widget, screen context or guest layout behaves correctly at runtime.

## Safety / branch policy

All changes remain isolated on `work/ios-audit-closure`. Nothing has been merged into `main`. Keep full-build and device claims separate from source/CI evidence.
