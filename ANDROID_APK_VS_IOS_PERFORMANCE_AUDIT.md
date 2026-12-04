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

## Evidence boundary

- Android performance numbers: **UNKNOWN** — not present in the previously audited Android source reports.
- iOS performance numbers: **observed** in the user-supplied runtime log.
- Texture-cache availability on this iOS run: **missing**, explicitly reported by the log.
- Texture cache as the sole cause of all frame drops: **not established**.
- A performance optimization has not yet been implemented or accepted from this audit.
