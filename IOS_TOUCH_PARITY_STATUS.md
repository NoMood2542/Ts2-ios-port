# iOS Touch Parity — verified checkpoint

Date: 2026-12-04  
Branch: `work/ios-audit-closure`  
Current branch HEAD: `9c29fdf36f1287128e1c8018e2239c4d4db6e329`  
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
- Three-finger floor switching is implemented: the third touch must arrive within 250 ms; all three current touch points must hit the world; the initial chord must remain within the Android-compatible movement tolerance; and all three fingers must move at least 48 points vertically in the same direction with limited horizontal deviation. It sends one Page Up (`0x21`) or Page Down (`0x22`) key event and consumes the pointer release.
- A second finger cancels widget-swipe mode, and a released/cancelled chord cannot be reused to start a late floor gesture.
- The launcher now exposes a persisted **UI swipe controls** switch. It defaults to ON to match Android's `ui_swipe_controls=true`; changing it is saved through `NSUserDefaults`, and the touch overlay respects the saved value.

## Verification evidence

- GitHub Actions `iOS Touch Gesture Parity`, run [47372419253](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372419253): **SUCCESS** on current branch HEAD `9c29fdf36f1287128e1c8018e2239c4d4db6e329`. The regression checks scroll/fling lifecycle, widget swipe, time-speed UI, native swipe receipt, three-finger floor gesture guards, and the persisted launcher preference.
- GitHub Actions `iOS Touch Objective-C Syntax`, run [47372412245](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372412245): **SUCCESS** on workflow commit `a5045ca89c95228fbe60a8185f52fc14eb8028c8`. Xcode 16.4 / iOS 18.5 SDK syntax-compiled `S2TouchOverlay.m`, `S2NativeTouchBridge.m` in launcher-only stub mode, and `RootViewController.m` for `arm64-apple-ios16.0`.
- Compile warnings only: existing deprecated `UIButton.contentEdgeInsets` and missing nullability annotations in `S2ZipImporter.h`. No compile errors. The full-engine branch of `S2NativeTouchBridge.m` has not yet been compiled in the full engine build.
- GitHub Actions `iOS CopyFile Lock Release Regression`, run [47365544681](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47365544681): **SUCCESS** for the pinned upstream file-copy patch and C harness.
- GitHub Actions `iOS Cleanup Diagnostic Regression`, run [47312660715](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47312660715): **SUCCESS** for the separate cleanup-diagnostic work.

## Not yet verified / remaining gaps

- No full engine rebuild, final link, IPA packaging or Codemagic run was performed in this checkpoint.
- No new IPA was installed or exercised on a physical iPhone. Scrolling, fling feel, time-speed changes, section feedback, three-finger floor switching, the preference switch and camera interaction remain device-unverified.
- The launcher preference is currently changed before entering gameplay; there is no in-game settings panel for changing it mid-session.
- Three-finger floor switching and time-speed UI have source-level regression coverage and Objective-C syntax coverage, not end-to-end guest-game verification.
- CopyFile wrapper timing (`files_flush_all` versus copy body) is instrumented, but the diagnostic log has not yet been collected from a rebuilt iOS app. Therefore the runtime Machine-Lock stall's exact stage remains **UNKNOWN**.
- Passing source/CI tests does not prove that every native widget, screen context or guest layout behaves correctly at runtime.

## Safety / branch policy

All changes remain isolated on `work/ios-audit-closure`. Nothing in this checkpoint has been merged into `main`. Keep full-build and device claims separate from the source/CI evidence above.
