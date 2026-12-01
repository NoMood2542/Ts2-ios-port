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

## Verified and failed gates — Run #8

- Workflow [#46630611952](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46630611952) ran on branch `main`, commit `b9b66f1d05a9d92a00bebcb25c112fc0e8061c9f`, using the same pinned upstream commit and recursive submodules.
- Checkout, submodules, static inventory, iOS SDK probes, guarded memory edits, and the real `android/host/memory.c` iOS ARM64 syntax compile all passed again.
- `android/host/core.c` passed iOS ARM64 syntax compilation.
- `android/host/threads.c` failed with confirmed Darwin incompatibilities:
  - Apple SDK deprecates/guards legacy `ucontext` routines unless `_XOPEN_SOURCE` is defined; the source currently includes `ucontext.h` solely for Linux-style signal sampling.
  - Apple ARM64 signal context is pointer-based and uses `uc_mcontext->__ss` state fields, not Linux `uc_mcontext.pc/regs[]`.
  - `pthread_getattr_np`, `SIGRTMIN`, `SYS_tgkill`, Linux `syscall` sampling, and `gettid` are not portable to iOS.
  - Mach-O rejects ELF-style `section("void_shims")`; the shim table also currently depends on ELF `__start_void_shims/__stop_void_shims` symbols in `pe.c`. Both placement and boundary lookup need a deliberate Mach-O implementation.
- `android/host/guest_jmp.c` failed only because the header-local `fp_recentre_by` helper is unused in this translation unit under `-Werror`; the probe now demotes that warning specifically rather than hiding other diagnostics.
- The next workflow revision adds `-ferror-limit=0` so the next Darwin compile exposes the complete set of thread/affinity diagnostics instead of Clang stopping after 20 errors. No runtime behavior or source compatibility has been changed by this diagnostic adjustment.
- Run #8 artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46630611952/artifacts/15477578634).

## Verified and failed gates — Run #9

- Workflow [#46631098082](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631098082) completed on branch `main`, commit `878de8436d380a30ed246740421a3909128f100e`, with pinned upstream `3bebe11e1067af564a3e43e3b943a6a8ed82413b`.
- Pinned checkout, recursive submodules, static source inventory, iOS 16 ARM64 SDK probes, and guarded Darwin memory edits passed.
- Real upstream translation units:
  - `android/host/memory.c`: PASS (two tolerated warnings).
  - `android/host/core.c`: PASS.
  - `android/host/guest_jmp.c`: PASS (one tolerated unused static helper warning).
  - `android/host/threads.c`: FAIL (117 compiler errors reported with `-ferror-limit=0`).
- The 117 diagnostics group into these actual porting requirements:
  1. **Signal sampler:** Apple SDK rejects the Linux `ucontext` field layout. `uc_mcontext` is a pointer on Darwin; the Linux `pc/regs[]` member accesses are invalid. The sampler also relies on `SIGRTMIN`, `SYS_tgkill`, and deprecated/unsupported `syscall`.
  2. **Stack bounds:** `pthread_getattr_np` is not declared by the iOS SDK. A Darwin implementation must use a supported pthread stack-query API and calculate low/high bounds correctly for a downward-growing stack.
  3. **Thread IDs:** two lock-holder paths and guest-thread registration call Linux `gettid`. Their consumers must be audited before choosing a Darwin thread identity representation; signal targeting cannot continue to assume a Linux numeric TID.
  4. **CPU affinity:** `cpu_set_t`, `CPU_* `, and `sched_setaffinity` are unavailable. The Android big-core pinning / A-B affinity tuning is optional platform policy and should be disabled on iOS without changing guest scheduling or the machine lock.
  5. **Shim registry:** dozens of declarations use ELF `section("void_shims")`, rejected by Mach-O. Separately, `pe.c` scans ELF `__start_void_shims/__stop_void_shims`. Both the section placement and start/end lookup need a Mach-O implementation; changing only the attribute is insufficient.
- `core.c` and `guest_jmp.c` are now syntax-clean under the probe's intended warning policy. This does not validate their runtime semantics.
- Artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631098082/artifacts/15478973755).

## Verified and failed gates — Run #10

- Workflow [#46631562192](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631562192) completed on branch `main`, commit `b14994b5e3649e675d1f348a3125612b9c10f032`.
- Pinned upstream checkout, recursive submodules, source inventory, and iOS 16 ARM64 SDK probes passed.
- The new Mach-O shim-section link probe **failed before linking**. Apple Clang rejected `probe_end < probe_start` under `-Werror=tautological-compare` because the declarations are array types and that comparison is diagnosed as always constant.
- This is a defect in the test probe, not evidence that ld64's synthesized section-boundary symbols are unsupported. The linker was never reached, so no conclusion about those symbols can be drawn from Run #10.
- Corrected the probe to compare the symbol addresses as `uintptr_t` values and verify the expected byte span. Fix commit: `29c6895249361582f9bb1543ca137676ed17e8de`.
- The failed run correctly skipped memory/thread compile gates after the probe failed. Therefore Run #10 adds no new upstream compilation evidence; Run #9 remains the latest valid source compile evidence.
- Run #10 artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631562192/artifacts/15479815179).

## Verified and failed gates — Run #11

- Workflow [#46631986724](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631986724) ran on branch `main`, commit `0cc4c1ab64952c0da8eb0f1be2780c86a3000eb3`.
- Pinned checkout, recursive submodules, source inventory, and iOS 16 ARM64 SDK API probes passed.
- The corrected probe compiled and linked into an arm64 Mach-O executable. `file` confirmed the output format.
- The workflow then failed because `nm -m` did not print the synthesized section-boundary symbols as ordinary symbol-table entries. This is a test assertion problem: the link itself succeeded, and the probe's live code references both boundary symbols, so ld64 resolved those references. The run did not establish the section's presence independently because the follow-up inspection used the wrong mechanism.
- Updated the workflow to inspect Mach-O load commands with `otool -l` and verify the `__void_shims` section there. The successful link itself remains the check that both boundary references resolve. Workflow fix commit: `41105fb598f1e17f71761c55c7e3b0d2bb271ca1`.
- As the inspection step failed, later memory/thread compile gates were skipped. Run #11 adds no new upstream source compile evidence; Run #9 remains the latest valid compile result.
- Run #11 artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46631986724/artifacts/15479324766).

## Next targeted proof — Mach-O shim registry

- The probe compiles a retained record into `__DATA,__void_shims`, references ld64's `section$start$__DATA$__void_shims` / `section$end$__DATA$__void_shims` symbols, and checks their byte span.
- The next Actions run must pass the link and load-command inspection. If it passes, apply guarded Apple-specific section placement in upstream `host.h` and boundary lookup in `pe.c`, then syntax-check the actual upstream registry implementation.
- Darwin thread port strategy remains: disable optional Android big-core affinity on iOS; replace or compile out the diagnostic signal sampler with no change to machine-lock semantics; use supported Darwin stack bounds only if stack sampling is retained; replace Linux host-thread IDs only where their consumers require them.

## Source audit findings that remain important

- `threads.c` contains Linux-specific signal sampling, stack discovery, host thread IDs, and CPU affinity. Run #9 confirmed all of these fail against the iOS SDK. Its shim declarations also require replacing ELF section placement and ELF boundary symbols.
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

**Phase 2 — Darwin host portability gates.** The real upstream `memory.c`, `core.c`, and `guest_jmp.c` translation units pass iOS ARM64 syntax compilation. `threads.c` fails on Darwin signal sampling, pthread stack discovery, Linux thread IDs, CPU affinity, and ELF shim registry assumptions. No runtime behavior, full engine build, link, IPA, or device launch is claimed.
