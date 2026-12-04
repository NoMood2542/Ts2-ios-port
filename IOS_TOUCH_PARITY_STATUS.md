# iOS Touch Parity — verified checkpoint

Date: 2026-12-04  
Branch: `work/ios-audit-closure`  
Pinned Android upstream: `phys-winner/pc_decomp_ts2@3bebe11e1067af564a3e43e3b943a6a8ed82413b`

## Implemented on iOS

The iOS `S2TouchOverlay` now covers the following Android touch behaviors:

- Scrollable UI targets use the same `hitKind & 9` eligibility rule.
- UI hit-test calls during movement are limited to catalog-origin drags; normal world/camera drags no longer issue a native UI pick on every move.
- Lot-info scrolling uses native catalog scroll; other scrollable widgets use mouse-wheel events, positioned with relative mouse motion.
- Scroll increments match Android's 120/256-unit steps and the accumulator is bounded to eight steps.
- Inertial scrolling captures the native scroll-owner token on touch-down, samples coalesced UIKit touch positions, submits owner-validated native fling events on a 60 Hz display link, and cancels on new touch or invalid origin.
- Fling speed is capped at 4,000 points/second; unaccepted pending scroll distance is bounded to eight steps.
- Native widget swipe flags 256/512 enable horizontal/vertical swipes, with 64/40-point steps, bounded accumulation and the chooser one-page guard.
- Joining a second finger cancels widget-swipe mode so it cannot leak into a subsequent one-finger continuation.

The widget-swipe behavior currently follows Android's default `ui_swipe_controls=true`; the iOS app does not yet expose an equivalent preference toggle.

## Verification evidence

- GitHub Actions `iOS Touch Gesture Parity`, run [47368559932](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47368559932): **SUCCESS** on current branch HEAD `b30c3b675c90886463f02c62b421d5db36e72e95`.
- GitHub Actions `iOS Touch Objective-C Syntax`, run [47368542589](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47368542589): **SUCCESS** on `S2TouchOverlay.m` commit `c4df1fe1dac0e728af1a966d9e62ab8084e469d1`. The source file was unchanged between that compile and current HEAD; subsequent commit only strengthened the Python assertions.
- Objective-C compile emits one existing warning: `UIButton.contentEdgeInsets` is deprecated on iOS 15+. No compile errors.
- GitHub Actions `iOS CopyFile Lock Release Regression`, run [47365544681](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47365544681): **SUCCESS** for the pinned upstream file-copy patch and C harness.
- GitHub Actions `iOS Cleanup Diagnostic Regression`, run [47312660715](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47312660715): **SUCCESS** for the separate cleanup-diagnostic work.

## Not yet verified / remaining gaps

- No full engine rebuild, final link, IPA packaging or Codemagic run was performed in this checkpoint.
- No new IPA was installed or exercised on a physical iPhone; scrolling, fling feel, camera navigation and UI swipes remain device-unverified.
- The iOS overlay does not yet reproduce Android's swipe feedback/time-speed indicator, configurable swipe preference, or all multi-finger/floor-swipe gestures.
- CopyFile wrapper timing (`files_flush_all` versus copy body) is instrumented, but the new diagnostic log has not yet been collected from a rebuilt iOS app. Therefore the runtime Machine-Lock stall's exact stage remains **UNKNOWN**.
- A source-level regression pass does not prove that every native widget, screen context or guest layout behaves correctly at runtime.

## Safety / branch policy

All changes remain isolated on `work/ios-audit-closure`. Nothing in this checkpoint has been merged into `main`. Keep full-build and device claims separate from the source/CI evidence above.
