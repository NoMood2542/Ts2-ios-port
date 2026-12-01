# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16 (subject to source/API compatibility validation).

## Verified on 2026-12-01

- The working GitHub repository exists, is private, is not archived, and the connected GitHub account has admin/push permission.
- The working repository was empty at inspection time (GitHub Contents API returned "This repository is empty").
- The upstream `0.4-dev` tag resolves to the pinned commit above.
- GitHub reports the upstream commit signature as verified.
- GitHub-hosted macOS ARM64 runners are available for private repositories; private-repository usage is subject to included minutes and per-minute charges.

## Not yet verified

- iOS-specific source changes or a working iOS build system.
- MoltenVK XCFramework provenance/hash and compatibility with the pinned renderer.
- Darwin memory mapping, signal/ucontext, audio, input, lifecycle, and filesystem behavior.
- Successful compilation, IPA packaging, installation, or gameplay on a physical iPhone.

## Current phase

**Phase 0 — source baseline and CI audit.** The first workflow only checks out the pinned upstream source and records repository structure/submodule state. It does not modify upstream source or claim an iOS build.
