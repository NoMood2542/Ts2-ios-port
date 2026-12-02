# iOS build plan — evidence from pinned upstream

## Upstream reuse findings

A detailed review of the pinned upstream's current Android implementation, exact source reuse boundaries, required game-input hashes, build pipeline, and iOS adaptation sequence is recorded in [UPSTREAM_REUSE_AUDIT.md](UPSTREAM_REUSE_AUDIT.md). The upstream is a substantial Android port, not a ready-made iOS codebase: reuse the lifter, catalogs, portable host/runtime logic and tested algorithms; replace Android lifecycle, launcher, audio, input, file access and WSI.

## Latest verified source manifest and host compile gate

The isolated branch `work/ios-source-manifest` now derives a conservative source manifest from the exact pinned upstream builder rules and validates it on macOS CI. Run [46793797229](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46793797229) passed: 47/47 selected non-GLES host translation units compile for `arm64-apple-ios16.0` after guarded Darwin compatibility edits. This is syntax-only. The GLES 3.2 D3D9 implementation and Android AAudio output remain explicit replacement boundaries; generated game C, full link, MoltenVK/Metal WSI, UIKit/CoreAudio, IPA and device tests are still not complete. Details are recorded in `PORT_STATUS.md` and `UPSTREAM_REUSE_AUDIT.md`.

## Renderer decision — Vulkan through MoltenVK (integration pending)

The current technical direction is a static iOS MoltenVK XCFramework with `VK_EXT_metal_surface` and a UIKit view backed by `CAMetalLayer`. The official MoltenVK documentation lists iOS 15 as its minimum runtime and identifies `VK_EXT_metal_surface` as the current Apple surface extension; the older `VK_MVK_ios_surface` is obsolete. Our iOS 16 minimum is therefore compatible at the platform-version level. See the [MoltenVK runtime guide](https://github.com/KhronosGroup/MoltenVK/blob/main/Docs/MoltenVK_Runtime_UserGuide.md) and [MoltenVK build instructions](https://github.com/KhronosGroup/MoltenVK/blob/main/README.md).

Pinned upstream renderer boundaries confirmed from source:
- `android/render/s2r_vulkan.c` currently hardcodes `VK_KHR_android_surface`, `vkCreateAndroidSurfaceKHR`, `ANativeWindow`, and Android window acquire/release/ack calls. These must become Metal surface creation and an iOS layer-lifecycle adapter.
- `android/render/s2r_vkdriver.c` loads `libvulkan.so` or Android adrenotools/Mesa drivers. iOS needs a direct statically linked MoltenVK `vkGetInstanceProcAddr` provider; Turnip/PanVK loading is not an iOS option.
- `android/render/s2r_gles.c` uses EGL and Android native windows. The host D3D9 implementation includes `GLES3/gl32.h`; this is not a viable iOS graphics path. Keep it out of the iOS target rather than aliasing Android GLES APIs.
- The renderer still needs validation of Vulkan portability-subset features, device-extension selection, swapchain image limits, shader compilation/cache, and performance on a physical iPhone.

A pinned MoltenVK iOS XCFramework build is being tested in a separate hosted macOS workflow. This is a dependency build gate only; it does not yet demonstrate that the upstream renderer has been adapted or linked.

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
