# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16 (subject to source/API compatibility validation).

## Verified — Run #7

- Workflow [#46630177354](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46630177354) completed successfully on commit `225d4802dbd733667e96939745a6e60bc18ff7c1`.
- Pinned upstream checkout and recursive submodules passed.
- Static source inventory passed with `critical_path_missing: []`. This remains an inventory, not an iOS compatibility verdict.
- iOS 16 ARM64 SDK declaration probes passed for Darwin memory APIs, ARM64 fault-context declarations, Metal, AudioUnit, GameController, and `-ffixed-x18`.
- The guarded patch applied to the ephemeral pinned checkout:
  - Guard Linux-only `sys/prctl.h`.
  - Define `MAP_NORESERVE` as 0 only if the platform does not define it.
  - Cast the `mincore` residency vector to Darwin's required `char *`.
- **The real upstream `android/host/memory.c` translation unit passed Apple Clang syntax compilation** for `arm64-apple-ios16.0`.
- The memory compile emitted two tolerated warnings: bundled dlmalloc `nfences` unused, and header-local `fp_recentre_by` unused in this translation unit. They were not platform compile errors.
- Hosted macOS runner measured a 16,384-byte (16 KiB) host page size; the mmap read/write smoke probe passed.
- Toolchain: macOS 15.8.2 ARM64, Xcode 16.4, iPhoneOS SDK 18.5, Apple Clang 17.0.
- Artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46630177354/artifacts/15478317722).

## Newly added Darwin compile probes

Commit `049a8ae35d75032d204f9f807a86ea7993d6b050` adds actual iOS ARM64 syntax-compilation gates for:

- `android/host/core.c`
- `android/host/threads.c`
- `android/host/guest_jmp.c`

These are compiled independently so one failing translation unit does not hide diagnostics from the others. This workflow change is committed but **has not yet been run**.

## Source audit findings that remain important

- `threads.c` contains Linux-specific signal sampling and scheduling paths: `pthread_getattr_np`, `gettid`, `syscall(SYS_tgkill)`, Linux AArch64 `ucontext` field access, and CPU affinity APIs.
- `core.c` installs process fault handlers and uses a crash-marker integration; Darwin signal behavior and the launcher-specific crash-marker dependency need validation.
- `guest_jmp.c` uses host `setjmp/longjmp` to resume lifted guest callers. The source is small, but correctness depends on the thread/register and signal/fault model around it.
- The upstream guest model uses 4 KiB guest pages and 64 KiB allocation granularity. The verified 16 KiB host page size means independent protection of every 4 KiB guest page is not established. A successful compile does not resolve this semantic issue.
- The Android host source glob is not an iOS manifest. Android lifecycle glue, AAudio, Android APIs, and Android Vulkan WSI must be excluded or replaced explicitly.

## Not yet verified

- Correct guest-page protection behavior when 4 KiB guest pages share a 16 KiB Darwin host page.
- Full Darwin fault-handler behavior at runtime.
- Darwin thread creation, TLS, scheduling, and signal sampling.
- Complete explicit iOS source manifest derived from the pinned upstream builder.
- MoltenVK static build/link and Metal-surface WSI.
- iOS audio/input/lifecycle adapters and UIKit app wrapper.
- Engine link, unsigned IPA packaging, installation, and gameplay on a physical iPhone.

## Current phase

**Phase 2 — Darwin host portability gates.** The first real upstream source file, `memory.c`, now passes iOS ARM64 syntax compilation. The next run checks the core, threading, and guest-jump translation units before any broad implementation work. No full engine build, link, IPA, or device launch is claimed.
