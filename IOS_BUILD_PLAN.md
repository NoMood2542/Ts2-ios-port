# iOS build plan — evidence from pinned upstream

## Upstream reuse findings

A detailed review of the pinned upstream's current Android implementation, exact source reuse boundaries, required game-input hashes, build pipeline, and iOS adaptation sequence is recorded in [UPSTREAM_REUSE_AUDIT.md](UPSTREAM_REUSE_AUDIT.md). The upstream is a substantial Android port, not a ready-made iOS codebase: reuse the lifter, catalogs, portable host/runtime logic and tested algorithms; replace Android lifecycle, launcher, audio, input, file access and WSI.

## Latest verified source manifest and host compile gate

The isolated branch `work/ios-source-manifest` now derives a conservative source manifest from the exact pinned upstream builder rules and validates it on macOS CI. Run [46793797229](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46793797229) passed: 47/47 selected non-GLES host translation units compile for `arm64-apple-ios16.0` after guarded Darwin compatibility edits. This is syntax-only. The GLES 3.2 D3D9 implementation and Android AAudio output remain explicit replacement boundaries; generated game C, full engine link, iOS audio and device gameplay remain incomplete. Details are recorded in `PORT_STATUS.md` and `UPSTREAM_REUSE_AUDIT.md`.

## Latest verified iOS shell, MoltenVK and source compile gate

CI run [46808393603](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46808393603) passed on macOS 15 / Xcode 16.4. The native UIKit app now builds as an unsigned iOS ARM64 IPA and statically links the pinned MoltenVK library; CI verifies `vkGetInstanceProcAddr` in the executable. The IPA is a launcher/import shell only—no generated Sims 2 engine is linked.

The Metal WSI adapters compile and link against MoltenVK. The pinned Android Vulkan renderer, Vulkan driver and shared renderer core pass iOS ARM64 syntax checks after guarded Metal/Darwin adaptations. Further syntax probes pass for the shared D3D9 device/data/thread helpers and renderer shader/draw/present support sources. The 47/47 non-GLES host object audit remains green.

**Not yet done:** private game-code generation from the exact supported Legacy Collection executable/DLL, full host + renderer + shader compiler + game-corpus object build, final engine link, iOS audio/input completion, renderer initialization from UIKit, physical-device installation and gameplay. The IPA is unsigned and not directly installable without signing. See `PORT_STATUS.md` for exact evidence and the next gate.
 
## Baseline

- Upstream: `phys-winner/pc_decomp_ts2`
- Commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Source audit workflow run #2: [46627329661](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46627329661)
- Result: all eight workflow steps completed successfully on the macOS 15 Apple Silicon runner.
- Artifact: `sims2-ios-upstream-audit`; contains `ios-source-inventory.json`.
- Scope: static inventory only. No iOS object compilation, link, app launch, or IPA has been demonstrated.

## Build composition established from upstream `tools/build_android.py`

The Android builder is the source of truth for source composition. An iOS builder must adapt its rules, not glob every file and not copy Android platform glue.

| Layer | Upstream composition | iOS treatment |
|---|---|---|
| Lifted game | `generated/<module>-x86/report.json` source lists plus generated dispatch | Reuse generation and override transformations; compile for arm64-apple-ios |
| Host | `android/host/*.c` with release/Castaway exclusions, plus `android/launcher/native/zipmount.c` | Explicit manifest; exclude/replace Android lifecycle and platform backends |
| Renderer | All `android/render/*.c` | Vulkan renderer core may be reusable; `s2r_vulkan.c` has Android WSI and needs a Darwin WSI implementation |
| Shader translation | Nine explicit MojoShader C translation units | Reuse pinned dependency and upstream feature flags; validate profiles against renderer |
| GLSL compiler | `s2r_glslang.cpp` plus explicit glslang 11.11 source list from NDK shaderc | Pin equivalent source revision independently of NDK; compile with Apple target and Darwin OS abstraction |
| Platform | Android JNI/GameActivity, ANativeWindow, AAudio | Replace with UIKit/Metal layer, CoreAudio RemoteIO, iOS input/lifecycle and security-scoped game folder |

### Critical source-selection warning

The inventory correctly exposes the upstream host glob, but that glob includes `android/host/android_main.c`. It is Android lifecycle glue and must not be carried into an iOS target. Similarly, renderer source candidates include `android/render/s2r_vulkan.c`, which selects Android Vulkan WSI. A source manifest must distinguish reusable engine code from platform adapters.

The upstream builder compiles render `*.c` files, and separately compiles `s2r_glslang.cpp` plus the explicit glslang list. It does not compile every renderer `.cpp` by a generic glob. It also applies `override_source()` transformations to lifted sources; bypassing that stage would not reproduce the known Android build.

## Android APK UX/UI and touch-control gate

The pinned Android APK already has a context-sensitive touch state machine, a world-target chooser, Buy/Build object controls, camera gestures and an in-game utility overlay. The iOS port must preserve that behavior. See [IOS_ANDROID_REFERENCE_AUDIT.md](IOS_ANDROID_REFERENCE_AUDIT.md) for the source-by-source audit and acceptance tests. Do not treat a basic UIKit tap handler as completion of the touch port.

## First implementation gates

1. Generate a machine-readable source manifest from the upstream builder rules and pinned module reports. Each source must be tagged `portable`, `replace`, or `exclude`, with a reason.
2. Implement a Darwin platform layer. Required replacement surfaces: engine entry/lifecycle, window/surface presentation, input/text, audio output, file picker/bookmark, background/foreground handling.
3. Prove guest memory and fault handling on the iOS target. The existing guest model has 4 KiB guest pages and a 64 KiB guest allocation granularity; the iOS host page size and fixed-address reservation strategy must be validated, not assumed.
4. Build pinned MoltenVK as an iOS static library/XCFramework and implement `VK_EXT_metal_surface` WSI. The Vulkan renderer's Android surface creation cannot be enabled by macro aliasing.
5. Run a real `arm64-apple-ios` compile and link on `macos-15`; only after that start the UIKit app wrapper and IPA packaging.

## Acceptance criteria

- [ ] Source manifest generated and checked against upstream builder rules.
- [ ] Darwin memory/fault-handler probe passes on the hosted iOS SDK.
- [ ] Host engine and generated code compile for `arm64-apple-ios`.
- [ ] Renderer and MoltenVK link without Android symbols.
- [ ] UIKit app launches and loads the pinned game data.
- [ ] Unsigned `Sims2Legacy-Unsigned.ipa` uploaded as a workflow artifact.
- [ ] On-device smoke test: boot, enter neighborhood, render, input, audio, save/reload.

A successful static audit is not evidence for any unchecked acceptance item.
