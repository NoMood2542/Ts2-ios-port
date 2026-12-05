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


## Deep audit update — 2026-12-05

### Re-parsed iPhone A14 frame tail

The latest 78 [s2r-frame] samples from the supplied log (frames 3600 onward) show:

| Metric | Median | P90 | Maximum |
|---|---:|---:|---:|
| Frame cadence | 175.9 ms | 501.2 ms | 5,682.3 ms |
| Game CPU | 112.2 ms | 329.6 ms | 4,364 ms |
| Machine wait | 39.0 ms | 173.2 ms | 1,282.3 ms |
| Render CPU | 2.3 ms | 2.7 ms | 20.4 ms |

GPU samples remain around 3.9–5.2 ms. The bottleneck is not explained by GPU execution time alone. Large CPU and machine-wait spikes remain the priority. These are iOS observations, not a same-device comparison against Android.

### Root-cause diagnostics added to this branch

- **Touch query:** The upstream hit-test request uses a 500 ms condition-variable deadline. UIKit touchesBegan reaches that synchronous bridge on the main thread. The old wait=60 values are Darwin ETIMEDOUT. The new diagnostic adds serials for input-pump delivery, target HWND, barrier entry/completion, manager rejection reason and guest/manager thread IDs. The timeout and hit-test behavior are unchanged.
- **Startup log persistence:** The texture-cache preparation runs before void_game_main() opens sims2.log. Therefore its earlier void_log() messages were emitted before the file existed and were not included in that file. A bounded 64-line early-log buffer now flushes those messages when the session log opens. The launcher also passes the build SHA, pinned upstream SHA, optimization level and texture-cache result into the engine log.
- **Machine wait:** The old source only attributed waits after the urgent-path threshold; ordinary FIFO waiters used pthread_cond_wait and had no holder attribution. The iOS build-only patch now snapshots the initial holder, guest function and last indirect call for ordinary waits, then logs waits of at least 1 ms, capped at 40 records. It does not change ticket order, the condition-variable wait policy or scheduling.

### Latest CI evidence

- [iOS Touch Objective-C Syntax #47462248812](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47462248812) — PASS on 37e685401f25f4163a5102f981de1a6dbd1617e5. This applied the diagnostic patches to the pinned upstream tree, passed all diagnostic regression checks, and syntax-compiled input.c, sims2_touch.c, core.c, main.c, threads.c, memory.c, and the iOS Objective-C bridge/overlay for the iOS SDK.
- [iOS Touch Gesture Parity #47462212323](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47462212323) — PASS for the touch-parity regression and build-script shell syntax.
- [iOS Touch Gesture Parity #47461961937](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47461961937) — PASS for the build identity/cache trace regression.

These are patch, regression and syntax gates. They are not a generated-engine link, IPA installation, physical iPhone test or measured performance gain.

### Optimization policy

The generated engine default is back to -O2. -O3 remains available as an explicit A/B setting only. No performance benefit is claimed until both builds are measured on the same device, save, scene and capture interval, including binary size and physical footprint.

## Current closure boundary

- Source diagnostics and their iOS ARM64 syntax gates: **PASS**.
- Full generated engine link from the current head: **UNKNOWN**.
- Unsigned IPA from the current head: **UNKNOWN**.
- Runtime touch-query cause: **UNKNOWN until the new serial-stage fields are present in a device log**.
- Runtime machine-wait holder/function: **UNKNOWN until the new [machine] guest wait records are present in a device log**.
- ETC2 cache preparation result: **UNKNOWN**. The renderer previously reported no converted textures, but the reason was not logged in sims2.log because preparation diagnostics happened before log-file creation. The new early-log buffer fixes observability; it does not itself prove a cache hit or successful conversion.

Main remains unchanged; no merge has been made.


### Machine-lock wait quantified from iostat

The last 50 two-second [iostat] windows in the supplied log report main-thread machine-lock wait as:

| Main guest-thread metric | Median | P90 | Maximum |
|---|---:|---:|---:|
| Time waiting per 2 s window | 0.44 s | 0.56 s | 0.95 s |
| Lock acquisitions that had to wait per 2 s | 359 | 408 | 735 |

The main thread therefore spent about 22% of the sampled wall interval waiting on the machine lock at the median, with a maximum of about 47.5% in one interval. Across all guest threads, the median aggregate wait was about 2.00 seconds per two-second window; that figure can exceed wall time because guest threads wait concurrently. The average main-thread wait per recorded acquisition across those 50 windows is approximately 1.2 ms.

This is direct source-backed evidence of frequent machine-lock contention, not proof of which thread or function is responsible. The new iOS diagnostics sample the initial holder and last indirect call on ordinary waits of at least 1 ms so the next device log can attribute those stalls. The snapshot is an initial-holder observation; queued tickets may mean more than one holder was involved before a waiter was served.



### Handoff profile and controlled scheduler experiment

The existing log contains 57 ten-second machine-handoff reports. Handoffs have a median of 5,227 per 10 seconds (about 523/s), P90 10,616 and a maximum 12,467. The slowest handoff has median 1.3 ms, P90 11.9 ms and maximum 18.1 ms. This frequent handoff cadence, together with main-thread machine wait around 22% of sampled wall time, justifies testing the 2 ms main-thread slice. It does not by itself prove that changing the slice increases FPS.

The isolated iOS build now supports a reversible A/B variable: S2_IOS_MAIN_SLICE_NS (1,000,000–10,000,000 ns). It applies only to the non-urgent main guest thread. Urgent audio/worker slices and Android retain the upstream 2 ms policy. Default remains 2,000,000 ns. Invalid or oversized values are rejected by the build script; the effective value is written to the app Info.plist and session log.

Required experiment:
- A: same source SHA, S2_IOS_MAIN_SLICE_NS=2000000, S2_IOS_OPT_LEVEL=-O2
- B: same source SHA, S2_IOS_MAIN_SLICE_NS=4000000, S2_IOS_OPT_LEVEL=-O2
- Use the same iPhone, save, scene, graphics settings and capture interval.
- Compare frame cadence/game CPU/main machine wait/all-thread wait/handoff count and tail, audio underruns/response, touch latency and physical footprint.
- Reject B if it causes audio underruns, delayed touch/input, worse p90/p95 frame pacing or memory regressions, even if median throughput improves.

No scheduler setting has been promoted to a faster default. The measured winner must be selected by device evidence.


## Latest A/B hardening and CI snapshot — 2026-12-05

- The iOS-only main-slice override is now restricted to the non-urgent main guest thread. Urgent audio/worker handoffs retain the upstream 2 ms slice.
- Build validation accepts only decimal input, rejects strings longer than 8 digits before shell arithmetic, and then enforces 1–10 ms. The default remains 2 ms.
- [iOS Touch Objective-C Syntax #47462925083](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47462925083) passed the iOS ARM64 syntax build for the patched host/guest C translation units and iOS Objective-C touch bridge/overlay with the main-slice patch in place.
- [iOS Touch Gesture Parity #47463025869](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47463025869) passed after the shell input-length guard was added, including build identity/cache checks and bash syntax.

Current feature branch head: cd2e860ef490c84250c85f66081140048edd5862.
Verified main branch SHA remains: b1c09eadacffba8a59cf9821a105bd294162d1b0.

The latest full generated-engine link and unsigned IPA are still **UNKNOWN**; Codemagic build #40 was from an older commit. No 2 ms vs 4 ms iPhone runtime comparison exists yet. The instrumentation is ready to produce the missing evidence; it does not substitute for that evidence.
