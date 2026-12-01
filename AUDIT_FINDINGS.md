# iOS Port — Source Audit Findings

Audit date: 2026-12-01  
Upstream: `phys-winner/pc_decomp_ts2`  
Pinned commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`

## Evidence from the successful macOS audit

Workflow run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46626371087

- macOS 15.8.2, Apple Silicon ARM64 runner.
- Xcode 16.4, iPhoneOS SDK 18.5, Apple clang 17.
- Exact upstream commit fetched and checked out.
- All six declared upstream submodules plus ASTC's GoogleTest submodule initialized.
- All expected source roots and build scripts found.
- Audit artifact uploaded (4.1 KB; GitHub log reports three files included).

## Confirmed source architecture

### Build and generated code

- `tools/build_android.py` is the primary reference for ARM64 generated-code compilation and native host composition.
- It derives lifted source lists from each generated module's `report.json`; source selection must preserve that behavior.
- It includes Android host C sources, renderer sources, MojoShader, glslang and the native launcher ZIP mount.
- Its current toolchain is Windows-hosted Android NDK clang targeting `aarch64-linux-android`; it is not an iOS build script.
- `tools/prepare_dependencies.py` validates exact submodule revisions and patch hashes and refuses unexpected local source edits. The iOS build must preserve this dependency-integrity gate.

### Renderer

- `android/render/s2r_vulkan.c` is explicitly Android WSI-bound: it defines `VK_USE_PLATFORM_ANDROID_KHR`, includes `android/native_window.h`, and uses Android surface/window interfaces.
- The renderer has a large native Vulkan implementation and dynamically resolves Vulkan entry points through its driver layer.
- A correct iOS port needs a Darwin WSI boundary using Metal layer surfaces and MoltenVK, not a global macro substitution of Android types.
- The Android build script currently describes Vulkan 1.1 and uses glslang 11.11 from the pinned Android NDK shaderc tree. The iOS target/version and MoltenVK compatibility must be checked against actual Vulkan feature/extension use before selecting versions.

### Guest memory and control flow

- `android/host/memory.c` implements a 4 GiB Win32-style guest virtual address space with 4 KiB guest pages and 64 KiB allocation granularity.
- The non-segmented ARM64 path reserves a fixed 4 GiB host window and requires the mapping to land at the requested address.
- Host page size is queried at runtime; the implementation contains grouped host-page protection logic when host pages exceed the 4 KiB guest page size.
- This does not yet establish that the chosen fixed guest base is safe on Darwin/iOS. Address-space collision, 16 KiB page alignment, protection transitions, and all fixed mappings require a dedicated iOS probe.
- `guest_jmp.c` uses C TLS and `setjmp/longjmp` to restore lifted guest execution state. Darwin signal/ucontext and compiler register constraints still need review.

### Platform glue

- `android/host/android_main.c` owns Android JNI/GameActivity lifecycle, ANativeWindow lifetime, touch/display state and audio pause coordination.
- `android/unpack/unpack.c` contains Android-only guest-image reservation code in its 32-bit ARM branch; the ARM64 iOS packaging path still needs a deliberate equivalent/decision.
- `android/launcher/native/replacements/aaudio_output.c` is an AAudio backend. It cannot serve as the iOS audio backend; a Core Audio RemoteIO implementation and lifecycle/route handling are required.
- `android/launcher/native/zipmount.c` uses POSIX `pread`, `fstat`, `mmap`, and 64-bit file offsets outside its Windows test branch. It is a promising reusable component, but sandbox paths, bookmarks/security-scoped access, and save durability remain iOS integration work.
- `PortHooks.java` belongs to the Android launcher architecture. It is not a substitute for an iOS UIKit/Swift launcher and native bridge.

## Work still required — not yet implemented or tested

1. Build a complete source inventory from `build_android.py` and the generated reports; define an explicit iOS source manifest.
2. Add a Darwin platform layer for app lifecycle, window/surface, input, audio, storage, crash/signal handling and app logging.
3. Add a real iOS Vulkan WSI path with a pinned, hash-verified MoltenVK XCFramework and required portability extensions.
4. Audit fixed guest address mapping and page protection on iOS devices/simulators; add compile-time and runtime probes.
5. Reconcile glslang version/source provenance with the upstream renderer and Vulkan target.
6. Build the ARM64 engine and an unsigned IPA on macOS CI; then install and test on a physical iPhone.
7. Do not label any of these steps passed until CI logs or device evidence exist.

## Current disposition

**Source baseline: verified. iOS implementation: not started. iOS compilation: unverified. IPA: not built.**
