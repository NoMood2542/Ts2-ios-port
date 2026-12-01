# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16 (subject to source/API compatibility validation).

## Verified

- Workflow runs #1–#3 verified the pinned upstream checkout, recursive submodules, source inventory, iOS 16 ARM64 SDK declaration probes, `-ffixed-x18`, and macOS host page size of 16 KiB.
- Run [#46628850111](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46628850111) verified that the guarded Darwin patch executes and that Apple Clang reaches the real upstream `android/host/memory.c` translation unit.
- The compile then failed on two diagnostics:
  - Bundled dlmalloc `nfences` is set but unused; this warning was promoted to an error by the probe's global `-Werror`.
  - `memory.c:951` passes `unsigned char *` to Darwin's `mincore(..., char *)`.
- These are observed compiler diagnostics, not inferred compatibility problems.

## Latest changes — pending CI execution

- `tools/ios_patch_upstream.py` now adds an exact-match-guarded `(char *)vec` cast at the Darwin `mincore` call.
- The memory compile gate now leaves only the known third-party `unused-but-set-variable` warning non-fatal while retaining `-Werror` for other diagnostics.
- Linux-only `sys/prctl.h` remains guarded and `MAP_NORESERVE` is defined as a no-op only when absent.
- These edits are applied only to the ephemeral pinned upstream checkout during CI; upstream source is not modified.
- This patch does not solve the 16 KiB guest-page protection granularity issue.

## Not yet verified

- Recompilation of `memory.c` after the latest targeted fixes.
- Correct guest-page protection behavior when 4 KiB guest pages share a 16 KiB Darwin host page.
- Darwin thread scheduling, signal sampling, and fault handling.
- MoltenVK build/link and Metal WSI.
- iOS audio/input/lifecycle adapters and app wrapper.
- Engine link, unsigned IPA packaging, installation, and gameplay on a physical iPhone.

## Current phase

**Phase 2 — First real upstream-source compile gate.** The latest CI failure has been analyzed and two narrowly-scoped fixes committed. The next run must prove whether the memory translation unit compiles; further errors will be treated as new evidence rather than masked.
