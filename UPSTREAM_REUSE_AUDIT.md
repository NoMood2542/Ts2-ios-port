# Upstream reuse audit — 2 December 2026

Repository reviewed: [phys-winner/pc_decomp_ts2](https://github.com/phys-winner/pc_decomp_ts2)
Reviewed ref: `main` = `3bebe11e1067af564a3e43e3b943a6a8ed82413b` (same commit currently pinned by this port).
Latest published upstream release at review: [0.4-dev](https://github.com/phys-winner/pc_decomp_ts2/releases/tag/0.4-dev), 29 November 2026.

## Main finding

The upstream repository is not merely an x86 decompilation. It already contains a substantial, working-in-progress Android ARM64/ARMv7 port: static recompilation, a Win32 compatibility host, custom GLES/Vulkan renderers, touch/gamepad controls, audio, a Java launcher, texture conversion, diagnostics, and packaging. The right iOS strategy is to reuse the **game-code generation, portable host/runtime logic, and tested algorithms**, while implementing new Apple platform adapters. Copying the Android application or changing compiler target flags is not an iOS port.

## Reusable assets and their limits

| Upstream area | Reuse value | iOS treatment |
|---|---|---|
| `tools/lift_sims2.py`, `tools/liftlib.py`, `config/`, `research/ida/` | Authoritative x86-to-C generation and checked catalogs | Reuse pinned generator and catalogs. Keep generated game C and original binaries private; validate hashes before generation. |
| `android/runtime/` | Win32 compatibility types, generated-code ABI and runtime helpers | Audit and compile portable pieces. Replace Android/Darwin-specific primitives and resolve 4 KiB guest-page protection on 16 KiB Apple host pages. |
| `android/host/` | Large body of Win32 HLE, file, registry, PE, COM and game-specific behavior | Build an explicit allowlist. Replace Android lifecycle, JNI, audio, input, threading and OS integration. Never include `android_main.c` in an iOS target. |
| `android/render/` | D3D9 front end, shader translation and renderer algorithms | Reuse renderer-independent code where possible. The Vulkan backend's Android surface/WSI is not iOS WSI; build MoltenVK and implement Metal-surface presentation, or design a separate Metal backend. |
| `android/app/` and `android/launcher/` | Mature UX and behavior reference: game-data import, archive handling, controls, settings, diagnostics | Not directly reusable: Java/Android APIs, Activity, SurfaceView, SAF and Android permissions must be reimplemented in Swift/Objective-C/UIKit. |
| `tools/build_desktop.py` and `tools/desktop/` | A real intermediate host build using the same generated functions and much of the host/runtime | Useful for Linux/WSL regression and game-code validation; it is not an iOS build and still needs generated sources/game data. |
| `tools/build_android.py` | Source-selection, override, object fingerprinting and link rules | Port the source manifest and build discipline, not Android target flags or Android source lists wholesale. |
| `dependencies.json`, `patches/`, `.gitmodules` | Pinned third-party sources and reproducible patch hashes | Reuse only compatible libraries. Select Apple-compatible builds and audit each dependency's license and platform support. |

## Exact original game input requirements

The upstream README specifies compatibility with **The Sims 2 Legacy Collection, Steam build 18015495 (10 April 2025)**. It explicitly says other executable revisions, disc releases and Ultimate Collection have not been established.

The generator expects the user's own installed game files:

| Relative installation path | Local build path | Required SHA-256 |
|---|---|---|
| `EP9/TSBin/Sims2EP9.exe` | `original/Sims2EP9.exe` | `7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88` |
| `EP9/TSBin/ijl15.dll` | `original/ijl15.dll` | `41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1` |

The repository provides `port.example.json`; a local `port.json` is created from it. The README says originals, generated game code, saves, personal settings, signing keys and local build outputs are excluded from source control. **Do not upload these copyrighted game files to this public repository or embed them in public CI artifacts.** A controlled private input workflow is required.

## Build pipeline learned from upstream

The upstream documented Windows build sequence is:

1. Python 3.13+, Git, pinned recursive submodules and `requirements.txt`.
2. `tools/prepare_dependencies.py` verifies submodule revisions and patch hashes.
3. Copy `port.example.json` to local `port.json`; place the two verified original files under `original/`.
4. Run `tools/lift_sims2.py --jobs N` to produce private generated C and reports.
5. Build native code with `tools/build_android.py`, then package with `tools/build_game_apk.py`.

Upstream also has `tools/build_desktop.py` for Linux x86-64/WSL. It reuses the same generated functions and host logic, but targets EGL/GLES on a Linux pbuffer with a diagnostic audio sink. This is a valuable intermediate regression target; it does not replace a Darwin/iOS build.

## What the existing iOS port repository actually contains

At the time of review, `NoMood2542/Ts2-ios-port` contains an iOS portability/audit harness, probes, guarded patching and experiment work. It does **not** contain the upstream engine source tree, Android app/launcher, game originals, `port.json`, or generated game C corpus. The pinned upstream source is fetched during CI. There is no Xcode project, UIKit app entry point, iOS asset importer, Metal/MoltenVK integration, or IPA packager yet.

The checked guest-memory/lifter work is useful but isolated on `experiment/guest-memory-accessors`. It has not been merged into the upstream source or `main`.

## Recommended next engineering sequence

1. Keep the upstream commit pinned. Generate a machine-readable iOS source manifest directly from the upstream builder's actual source-selection functions and label each source `reuse`, `adapt`, or `exclude`; add a CI drift check against the pin.
2. Build a private, hash-verified game-input pipeline. Run the real lifter and retain generated code as a private artifact, never in this public repo.
3. Extend the generated-code audit to the complete corpus and require zero uninstrumented guest-memory accesses before integrating the checked-access experiment.
4. Establish a Darwin runtime target with a minimal explicit host allowlist. Resolve guest-address reservation, fault behavior, pthread/ucontext differences, TLS, Mach-O shim registration and file mapping before engine integration.
5. Bring up a headless/minimal iOS ARM64 link of the host and generated modules first. This separates compiler/linker and runtime issues from graphics.
6. Select the renderer architecture. Prefer assessing upstream Vulkan renderer reuse through MoltenVK (`VK_EXT_metal_surface`) against the cost of a native Metal backend. The Android WSI cannot be reused.
7. Implement UIKit lifecycle, file import/bookmarks, touch/gamepad input, text entry, CoreAudio output, pause/resume, save paths and diagnostics.
8. Produce an unsigned IPA artifact, then validate on a physical iPhone: launch, neighborhood, lot rendering, controls, audio, save and reload.

## Important scope boundary

The upstream Android release is useful as a source of proven behavior and implementation detail. It is not an iOS binary, and its Android-specific launcher/renderer/lifecycle cannot run on iOS. The current iOS work remains a prototype; no IPA or playable iOS build is claimed.
