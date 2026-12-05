# Android APK vs iOS Performance Audit

Date: 2026-12-05  
Android reference: `phys-winner/pc_decomp_ts2` at `3bebe11e1067af564a3e43e3b943a6a8ed82413b`  
Android source audits: `ANDROID_SOURCE_DEEP_AUDIT.md`, `IOS_ANDROID_REFERENCE_AUDIT.md`  
iOS runtime evidence: user-supplied `log sims2` Google Doc  
Scope: compare the Android APK design with the observed iOS runtime. This is not a same-device FPS benchmark.

## Executive result

The Android source audit does **not** contain an Android device frame-time/FPS trace that can support a numerical Android-vs-iOS performance ratio. Therefore this audit does not claim that the iOS port is a given percentage slower or faster than the APK.

The iOS log does, however, identify a clear performance problem: game/guest CPU work and machine wait dominate many steady-state frame samples, while GPU time is comparatively low. Separately, the log shows large texture-upload bursts. The Android APK has a selective DXT-to-ETC2/ASTC cache pipeline intended to avoid repeated CPU-side RGBA8 decode and large uploads. The iOS log reports that no converted `textures.s2tc` cache is present, so this is a concrete Android/iOS pipeline difference worth addressing.

## What the Android APK does

Pinned Android sources establish:

- `TextureCache.java` scans game DBPF TXTR/LIFO resources and calls `android/texconv/s2texconv.cpp`.
- The converter transcodes DXT1/2/3/4/5 mip levels selectively into ETC2 or ASTC 4x4. Cache entries are keyed by hashes of the original DXT blocks and stored in `port_textures/textures.s2tc`.
- The cache can be extended in place when later scans request additional DXT formats for the same target encoding.
- The renderer uses native BC/DXT when the selected Vulkan device supports the exact sampled format; it uses a matching cache entry where present.
- If neither native BC/DXT nor a cache entry is available, the renderer has an RGBA8 decode fallback. Therefore a missing cache is not, by itself, a correctness failure; it is a potential CPU, memory and bandwidth penalty.
- The Android launcher exposes scan/conversion progress, cancellation, cache status and removal.

Primary source paths:
- `android/app/src/org/sims2/port/TextureCache.java`
- `android/texconv/s2texconv.cpp`
- `android/texconv/s2tc.h`
- `android/host/d3d9_texcache.c`
- `android/app/src/org/sims2/port/GameActivity.java`

## What the iOS runtime log shows

The log reports an Apple A14 GPU, Vulkan on iOS, a 1440x960 game surface, 100% render scale and a 60 FPS cap.

Selected steady-state samples:

| Frame | Reported FPS | Game CPU | Machine wait | Render CPU | GPU |
|---:|---:|---:|---:|---:|---:|
| 919 | 4.3 | 190.4 ms | 33.1 ms | 4.3 ms | 5.92 ms |
| 987 | 3.1 | 245.8 ms | 58.4 ms | 2.8 ms | 4.71 ms |
| 1127 | 7.8 | 95.3 ms | 28.9 ms | 2.4 ms | 3.71 ms |
| 1155 | 5.5 | 101.6 ms | 51.1 ms | 2.3 ms | 3.36 ms |
| 1180 | 5.0 | 165.7 ms | 33.9 ms | 2.4 ms | 3.37 ms |
| 1247 | 13.3 | 61.9 ms | 12.2 ms | 2.8 ms | 3.27 ms |
| 1317 | 13.9 | 59.1 ms | 11.8 ms | 2.3 ms | 3.33 ms |

These samples are far from the 60 FPS cap. In the selected frames, the GPU time is much smaller than the game CPU time. This points first to game/guest CPU execution and machine scheduling/wait, not to a GPU fill-rate bottleneck.

The log also contains severe upload hitches:

| Frame | Per-frame wall time | Game CPU | Machine wait | Uploads |
|---:|---:|---:|---:|---:|
| 541 | 18.17 s | 15.80 s | 1.95 s | 50.7 MiB |
| 870 | 10.74 s | 7.92 s | 2.65 s | 32.7 MiB |
| 860 | 705.5 ms | 491.6 ms | 172.0 ms | 14.2 MiB |

The runtime log explicitly reports:
- GPU capabilities: BC/BCn not supported, ETC2 and ASTC supported.
- `[texcache] no converted textures (.../Game/port_textures/textures.s2tc)`.

This matches the Android source's fallback design: when a converted texture is not available and native BC/DXT is unsupported, the renderer can use RGBA8 decode. It does **not** prove that every hitch is caused by texture conversion, but it makes texture fallback/upload a high-priority suspect for the long stalls.

Memory samples near gameplay report:
- physical footprint approximately 884–906 MB;
- RSS approximately 592–674 MB;
- guest heap footprint approximately 324 MB;
- GL textures approximately 130 MB;
- surfaces approximately 41 MB;
- swap 0 MB.

These values are high enough to warrant a memory-profile pass, but the log does not prove a memory leak or an iOS memory-pressure termination.

## Comparison and conclusions

| Area | Android APK source baseline | iOS evidence | Assessment |
|---|---|---|---|
| Guest/game CPU | Shared project engine/guest design; no Android device trace in the audit | 59–246 ms game CPU in selected steady frames | **Measured iOS problem; numerical delta vs APK unknown** |
| GPU execution | Android supports GLES/Vulkan paths and device-specific format support | ~3–6 ms GPU in selected steady frames | GPU is not the dominant cost in these samples |
| DXT texture path | Selective DXT-to-ETC2/ASTC cache plus RGBA fallback | No converted `textures.s2tc` found at runtime; BC unsupported | Confirmed pipeline gap; likely contributor to upload/CPU/memory cost |
| Texture stalls | Converter has package-level parallel work, progress and cache reuse | Multi-second stalls with tens of MiB uploads | iOS texture load/upload path requires profiling |
| Memory | Android source supports compressed texture storage and cache reuse | iOS physical footprint near 0.9 GB | Measure the effect of compressed cache; no direct Android comparison yet |
| Frame pacing | No Android FPS/frame-time sample in the old audit | 3.1–13.9 FPS in selected samples | iOS is below target; relative APK performance remains unmeasured |

## Work priority

1. **Measure the same Android reference scene and capture its frame telemetry.** Without this, there is no honest numeric APK-vs-iOS comparison.
2. **Port/enable the Android selective texture-cache generation path on iOS**, reusing `s2texconv` / `s2tc.h` where feasible. Store the generated cache under the app's cache/application-support location, not inside imported game packages.
3. **Instrument game/guest CPU hotspots and machine wait** at stable gameplay, separately from neighborhood/lot loading. Do not assume that lowering render scale fixes this.
4. **Re-run an identical iOS scenario** and compare frame CPU, machine wait, render/GPU time, texture-upload bytes, physical footprint and cache hit/miss data.

## Source-level performance work now present on the isolated iOS branch

The following changes are source implementations, not yet a measured performance win:

1. **ETC2 cache preparation:** the iOS launcher calls `s2r_ios_prepare_texture_cache(game_dir, 2)` before `void_game_main`. The bridge reuses upstream `s2texconv`, generates the persistent ETC2 cache, validates the full package-set signature, caps A14-class devices to one conversion worker, and logs warm/cold scan and conversion timings. The earlier user log still explicitly showed no cache; only a new run can prove the IPA contains this code and the cache commits successfully.
2. **Guest-memory hot path:** the Darwin patch previously routed every lifted scalar/vector memory operation through a checked helper that acquired the global `vm_lock` and walked page metadata. That was a substantial source-level overhead risk. The current isolated branch replaces the common single-page path with a thread-local 64-entry page-permission cache and an epoch-based reader gate. VM writers close the gate, drain active readers, mutate mappings/page metadata, increment the epoch, and reopen it. Cross-page accesses retain the exact range validator. This preserves the 4 KiB guest-page checks needed on 16 KiB Apple host pages while removing the mutex and page-table walk from cache-hit accesses.
3. **Engine scheduling:** the guest loop now runs on a dedicated `QOS_CLASS_USER_INTERACTIVE` serial queue, with an explicit engine thread name and QoS setting, instead of a generic global user-initiated worker.

These are isolated on `work/ios-apk-touch-port`; they have not been merged to `main`.

**Compile evidence:** GitHub Actions run [#28](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47451602951) passed the fast-path invariant gate and iOS ARM64 SDK syntax compilation of the patched `memory.c`. This is compile-time evidence only; it is not a full engine link or runtime stress test.

The guest-memory fast path remains unaccepted until the full generated engine links, concurrency/range stress tests pass, and an iPhone benchmark confirms a measurable improvement. No numerical speedup is claimed.

## Evidence boundary

- Android performance numbers: **UNKNOWN** — no Android device frame-time trace was present in the source audit.
- iOS performance numbers: **observed** in the earlier user-supplied runtime log.
- Texture-cache availability in that earlier iOS run: **missing**, explicitly reported by the log.
- The checked guest-memory mutex was a **confirmed source-level hot-path cost**, but its share of the measured frame time is not yet quantified.
- ETC2 cache preparation, cached guest-memory accesses, and interactive engine QoS are now **implemented in source on the isolated branch**; no device speedup is claimed.
- Required acceptance: full-engine build/link, new runtime log proving ETC2 cache hit/commit, checked-memory stress test, and same-scene before/after iPhone frame-time + memory comparison.


## Deep-audit correction and additional iOS evidence — 2026-12-05

### Frame-tail distribution

A fresh parse of the last 78 frame samples (frames 3600 onward) gives:

| Metric | Median | P90 | Maximum |
|---|---:|---:|---:|
| Frame cadence | 175.9 ms | 501.2 ms | 5,682.3 ms |
| Game CPU | 112.2 ms | 329.6 ms | 4,364 ms |
| Machine wait | 39.0 ms | 173.2 ms | 1,282.3 ms |
| Render CPU | 2.3 ms | 2.7 ms | 20.4 ms |

GPU samples remain around 3.9–5.2 ms. This reinforces that lowering render scale or reducing draw calls alone will not address the dominant measured costs.

### Independent machine-lock counters

The last 50 two-second [iostat] intervals show main-guest-thread machine-lock wait with a median of 0.44 seconds per interval, P90 of 0.56 seconds and a maximum of 0.95 seconds. The main thread recorded a median of 359 wait acquisitions per interval (P90 408; maximum 735), corresponding to approximately 1.2 ms average wait per acquisition across those 50 intervals. The all-thread aggregate machine wait has a median of approximately 2.00 seconds per two-second interval; it can exceed wall time because multiple guest threads wait concurrently.

The source of these counters is android/host/iostat.c: void_stat_add() records a separate main-thread subset, and VS_MACHINE counts time inside machine_wait(). This is stronger evidence of real guest-machine lock contention than the frame metric alone, but it does not yet identify which holder/function causes it.

The iOS-only diagnostic patch now snapshots the initial holder thread, current guest function and last indirect call for ordinary waiters, and reports waits of at least 1 ms (maximum 40 records). It leaves FIFO ticket ordering and pthread_cond_wait behavior unchanged. The initial holder snapshot is not necessarily the only holder encountered when multiple tickets are ahead.

### Texture-cache log correction

The earlier runtime log's renderer message still says it found no converted textures. However, the absence of cache-preparation lines from sims2.log was not proof that the launcher skipped preparation or that the IPA was stale: RootViewController invokes the converter before void_game_main() calls void_log_open(), so those void_log() messages went to stderr rather than the session log. The branch now buffers a bounded set of pre-open log messages and flushes them when sims2.log opens, and it passes the build SHA, upstream SHA, optimization level and cache-preparation result into that session log.

Therefore the observed renderer cache miss remains real, but the reason it occurred (scan failure, conversion failure, path mismatch or other state) is still unknown until the newly instrumented app is run.

### Latest static verification

GitHub Actions [iOS Touch Objective-C Syntax #47462248812](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47462248812) passed on branch commit 37e685401f25f4163a5102f981de1a6dbd1617e5. It applied the upstream diagnostic patches, passed their regression checks, and syntax-compiled the patched input pump, touch barrier, startup logger, machine-wait code, guest-memory runtime and iOS Objective-C touch bridge/overlay for the iOS SDK.

This remains static verification, not a full generated-engine link or an iPhone runtime benchmark. No FPS improvement is claimed.


### Machine handoff profile and iOS-only A/B control

The same runtime log contains 57 ten-second machine handoff summaries: median 5,227 handoffs/10 s (~523/s), P90 10,616 and maximum 12,467. The slowest handoff has median 1.3 ms, P90 11.9 ms and maximum 18.1 ms. This makes the 2 ms upstream main-thread slice a reasonable A/B variable, but the correlation is not proof that a longer slice will improve frame pacing.

The branch now exposes S2_IOS_MAIN_SLICE_NS for builds, accepted only from 1,000,000 to 10,000,000 ns. It is applied only to a non-urgent main guest thread. Urgent audio/worker handoffs retain the upstream 2 ms behavior; Android is untouched; the iOS default remains 2,000,000 ns. Build validation rejects nonnumeric, oversized and out-of-range values before embedding the selected value in Info.plist. The engine logs the effective slice value at initialization.

A/B acceptance is explicitly same-device/same-scene:
- A: S2_IOS_MAIN_SLICE_NS=2000000, S2_IOS_OPT_LEVEL=-O2
- B: S2_IOS_MAIN_SLICE_NS=4000000, S2_IOS_OPT_LEVEL=-O2

Compare median/P90/P95 frame cadence, game CPU, main/all-thread machine wait, handoff count and tail, touch latency, audio underruns/response, and physical memory. Do not promote B if it improves median frame cadence but worsens tail latency, input response or audio stability.

### Updated verification

- [iOS Touch Objective-C Syntax #47462925083](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47462925083) — PASS on 5f87dab72f4475c32d3ffc2eb42b24eb1172cb95. This applies the touch-query, early-startup-log, machine-wait and main-slice patches and compiles the changed C translation units for iOS ARM64 plus the Objective-C touch overlay.
- [iOS Touch Gesture Parity #47463025869](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47463025869) — PASS on d53b918d91a0011fb2d6d403248fb5d19899ce8e. This includes touch regression, build identity/cache trace checks and build-script syntax validation after adding the oversized-input guard.

The above do not constitute a full generated-engine link or an installed-device performance comparison.
