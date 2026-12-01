# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16 (subject to source/API compatibility validation).

## Verified on 2026-12-01

- Workflow run [#46626371087](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46626371087) checked out the pinned source and initialized recursive submodules on macOS 15 Apple Silicon.
- Workflow run [#46627329661](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46627329661) completed the static source inventory.
- Workflow run [#46628019495](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46628019495) passed:
  - iOS 16 ARM64 compile-only C probe for Darwin memory and ARM64 fault-context declarations.
  - iOS 16 ARM64 Objective-C++ framework declaration probe for Metal, AudioUnit, and GameController.
  - `-ffixed-x18` compiler flag acceptance.
  - macOS runner host page-size measurement: **16,384 bytes (16 KiB)**.
  - Host mmap read/write smoke test.
- The upstream ARM64 guest-memory path already groups guest 4 KiB pages into host-page-sized `mprotect` calls. However, its own implementation notes that mixed guest-page protections within one host page are coarsened; exact 4 KiB protection semantics are not yet established on 16 KiB hosts.
- Source inspection found additional Darwin gaps in upstream:
  - `memory.c` unconditionally includes Linux-only `sys/prctl.h`.
  - `threads.c` uses Linux signal-context fields, `pthread_getattr_np`, `SYS_tgkill`, `gettid`, and Linux CPU-affinity APIs.
  - These are implementation gaps, not yet verified compile failures except where a subsequent compile gate proves them.

## Latest changes — pending CI execution

- Added `tools/ios_patch_upstream.py`, which applies two exact-match-guarded changes to the ephemeral pinned upstream checkout:
  - Guard the Linux-only `sys/prctl.h` include.
  - Define `MAP_NORESERVE` as a no-op only when the target SDK does not provide it.
- Extended the workflow to compile the actual upstream `android/host/memory.c` source with Apple Clang for `arm64-apple-ios16.0`, after applying those guarded edits.
- The workflow uploads `ios-memory-patch-report.json` as evidence.
- The patch does not alter the upstream repository or claim to solve the 16 KiB mixed-protection issue.

## Not yet verified

- Compilation of upstream engine/host sources beyond the small SDK probes.
- Correct guest-page protection behavior when 4 KiB guest pages share a 16 KiB Darwin host page.
- Darwin thread scheduling, signal sampling, and fault handling.
- MoltenVK build/link and Metal WSI.
- iOS audio/input/lifecycle adapters and app wrapper.
- Engine link, unsigned IPA packaging, installation, and gameplay on a physical iPhone.

## Current phase

**Phase 2 — First real upstream-source compile gate.** The next workflow run tests the actual upstream guest-memory translation unit against the iOS 16 ARM64 SDK. A failure is expected to be treated as diagnostic evidence, not hidden or converted into a false green result.
