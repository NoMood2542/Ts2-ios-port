# iOS APK-parity and performance closure status

Date: 2026-12-05  
Branch: `work/ios-apk-touch-port`  
Android reference: `phys-winner/pc_decomp_ts2@3bebe11e1067af564a3e43e3b943a6a8ed82413b`  
Main branch is unchanged; no merge has been made.

## What is now implemented in source

### Performance

- The iOS launcher prepares the upstream S2TC ETC2 texture cache before starting the game engine. It reuses `s2texconv` and the shared cache format, validates the full game package-set signature, and limits conversion workers on devices below 6 GiB physical memory.
- The renderer is patched to use the statically linked ETC2 codec on Apple platforms and retains RGBA8 fallback for cache misses.
- The checked guest-memory path no longer takes the global VM mutex and walks page metadata for every common single-page access. It now uses an epoch-invalidated thread-local page-permission cache protected by a reader gate. VM mutations close the gate and drain readers before changing mappings or permissions. Cross-page operations retain the exact slow validator.
- The game loop runs on a dedicated `QOS_CLASS_USER_INTERACTIVE` serial queue, with a named `sims2-engine` thread.
- The branch has a regression script for the fast-path gate and cache invariants.

### Touch parity

- The iOS overlay implements the Android-oriented scroll/fling lifecycle, widget swipes, time-speed swipes and feedback, three-finger floor switching, object-height repeat, radial Build/Buy tools, text-edit bridge, photo-mode controls, and related preferences.
- The radial tools menu opens by tap or long-press, blocks underlying input while active, and revalidates context/game-size/layout epoch every 250 ms.
- Town-lot pointer motion is routed as mouse movement; the iOS-only long-press haptic was removed.
- The source implementation and CI checks are not equivalent to physical-device input validation.

## Verification

| Gate | Result | Evidence |
|---|---|---|
| Touch parity regression | PASS | [GitHub Actions #30](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47388611829) |
| iOS Obj-C/native bridge syntax | PASS | [GitHub Actions #28](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47451602951) |
| VM fast-path invariant regression | PASS | [GitHub Actions #28](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47451602951) |
| Patched `memory.c` iOS ARM64 SDK syntax compile | PASS | [GitHub Actions #28](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47451602951) |
| Full generated engine build/link | UNKNOWN / not yet verified | No completed Codemagic result attached to this branch |
| Unsigned IPA from this exact branch head | UNKNOWN / not yet verified | No verified artifact |
| iPhone 12 runtime FPS/frametime comparison | UNKNOWN / not yet verified | Requires a new device log after this branch's changes |
| ETC2 cache hit/commit on device | UNKNOWN / not yet verified | Requires new runtime `[texcache]` lines |
| Touch behavior on physical device | UNKNOWN / not yet verified | Requires install and gesture test |

## Performance interpretation

The earlier iPhone log reported Game CPU around 59–246 ms per selected frame and GPU around 3–6 ms. This indicates the main problem was not simply GPU fill rate. The same log reported no converted `textures.s2tc` cache. The new source addresses two plausible high-cost paths: repeated checked guest-memory access overhead and DXT-to-RGBA8 texture fallback. The QoS change also reduces the risk of Darwin scheduling the long-running game loop as background work.

These changes are source-backed and compile-checked, but **no measured FPS gain is claimed**. The full engine must build and the new IPA must be tested on the same iPhone and scene before performance closure.

## Remaining closure gates

1. Build the full generated engine and link the unsigned IPA from this branch head.
2. Verify runtime logs show successful ETC2 cache scan/commit and no fallback-only startup.
3. Run the same Neighborhood and Live Mode scenario used for the previous log; compare Game CPU, machine wait, render CPU, GPU, upload bytes, RSS/physical footprint and frame pacing.
4. Stress checked guest-memory operations across same-page, cross-page, protect/decommit and concurrent writer cases before merging.
5. Verify Android-parity touch controls on the physical iPhone.

No code is merged to `main` until all required gates pass.
