# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16 (subject to source/API compatibility validation).

## Verified on 2026-12-01

- Working repository is private, not archived, and connected GitHub account has admin/push permission.
- Upstream ref resolves to the pinned commit.
- Workflow run [#46626371087](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46626371087) checked out the pinned source and initialized recursive submodules on macOS 15 Apple Silicon.
- Workflow run [#46627329661](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46627329661) completed its static source inventory and uploaded `ios-source-inventory.json`.
- Source inventory confirms that Android host and renderer source candidates cannot be compiled unchanged: Android lifecycle/audio/filesystem/render WSI boundaries need replacement or exclusion.
- `IOS_BUILD_PLAN.md` records the source composition and acceptance gates.

## Added, pending CI execution

- `ios/probes/darwin_memory_probe.c`: compile-only probe for arm64 iOS `ucontext` PC access, `mmap`, and `mprotect`.
- `ios/probes/ios_framework_probe.mm`: compile-only probe for CAMetalLayer, AudioUnit, and GameController SDK declarations.
- `tools/ios_sdk_probe.py`: invokes Apple clang against the iOS 16 ARM64 SDK with `-ffixed-x18`.
- Workflow now runs these probes and records the macOS runner's host page size plus an mmap smoke test.

## Not yet verified

- The new iOS SDK probes have not run yet.
- The macOS runner's page size is not proof of the target iPhone's page size or VM behavior.
- No Darwin guest-memory implementation, signal handler, MoltenVK WSI, iOS audio/input/lifecycle adapter, or iOS app wrapper has been implemented.
- No engine object compilation, link, IPA packaging, installation, or gameplay on a physical iPhone has been demonstrated.

## Current phase

**Phase 1 — Apple SDK and Darwin API feasibility probes.** The next workflow run tests whether the required iOS SDK interfaces compile for arm64 iOS 16. These probes do not compile the game engine and do not establish runtime compatibility.
