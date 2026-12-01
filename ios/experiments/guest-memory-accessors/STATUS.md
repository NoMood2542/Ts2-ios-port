# Guest-memory accessor experiment

Branch: `experiment/guest-memory-accessors`
Base: `d1e1a966b80fa512790e0792da7dd47a1cc12a45` (main at experiment creation)

This branch is isolated from `main`. All upstream changes are applied only to an ephemeral pinned checkout in CI. The upstream repository itself is never modified.

## Latest activity — 2026-12-01

- Added an actual-pinned-Lifter integration test for x87 scalar and 80-bit accesses, FPU control/status words, segment loads, indirect call/jump, stack push/pop/return, XLAT and SCASD. This test is committed but **not yet executed successfully**.
- Corrected indentation in the guarded x87 integer-store source rewrites and added a Python `compile()` gate for every patched emitter module. These changes are committed but **not yet CI-verified**.
- Added a separate Ubuntu lifter-audit workflow so Python patch and emission tests do not depend on the macOS SDK runner.
- The latest Actions attempts on both `ubuntu-latest` and `macos-15` fail before any job step is created. Job records contain an empty step list; the macOS retry also reports runner ID 0 and no runner name. No workflow log is available. This is a pre-runner allocation failure, not evidence that the Python patch or C runtime passed or failed.
- GitHub Status currently reports Actions operational and no incident on 2026-12-01. The repository is private; account-level Actions usage/budget and repository Actions policy still need checking. Do not modify source code merely to work around a job that never receives a runner.
- Latest experiment branch commit at this update: `faf9e0c413f9b779191bcb4bd9a2210673efdd3a`.
- Recent blocked runs: [46654850354](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46654850354) (macOS) and [46654850352](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46654850352) (Ubuntu). Both expose no executed steps. Earlier blocked pairs: [46654605230](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46654605230) (macOS) and [46654605301](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46654605301) (Ubuntu). The macOS run [46653524657](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46653524657) also returned runner ID 0 after retry.

## Verified

- Portable byte-array semantic prototype passes ASan/UBSan tests for unaligned and cross-page scalar-like access, 16-byte SIMD-sized and 10-byte x87-sized access, mixed permissions, denied writes without partial modification, overlapping copy, fill, bounds and overflow.
- Pinned upstream `memory.c` compiles for `arm64-apple-ios16.0` with the experimental checked scalar ABI.
- The real upstream VM runtime executes on a macOS 15 runner with a measured 16 KiB host page. Native tests pass for 4 KiB guest-page cross-boundary access, permission denial, no partial write, 16-byte SIMD-sized reads/writes, 10-byte x87-sized reads/writes, bulk fill, and concurrent protection changes.
- Runtime checked accesses hold `vm_lock` across guest-page metadata validation and the actual copy/fill. VM protection/free operations use the same lock.
- The real pinned pcrecomp `Lifter` adapter emits checked scalar reads/writes, MMX memory reads/writes, XMM blob reads, PMOV byte reads, and checked fill/address-write expressions. The ephemeral upstream `tools/liftlib.py` now installs this adapter before defining `CheckedLifter`, so formatter overrides are active in the actual lift pipeline.
- The patched upstream SSE extension source passes integration tests with the actual pinned Lifter for XMM/PMOV/FNSTENV and the targeted FLDENV, FISTTP, MOVDDUP, PEXTRB, PINSRB and PINSRW memory paths.
- The guarded pcrecomp lifter patch routes REP MOVS through a full-span checked overlap-safe copy, REP STOS through checked repeated fill, and non-REP MOVS/STOS/LODS plus CMPS/SCAS element accesses through checked scalar accessors. The runtime tests verify overlapping copy and repeated fill; the iOS syntax probe compiles copy/fill helper expressions.
- iOS compile probes include scalar and byte-blob/fill helper expressions.

Latest fully successful workflow including guarded string/bulk emitter patch, runtime copy/fill tests, and the real liftlib adapter injection:
- Run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46647449589
- Commit: `5a5624f653024b7c3c53a353f21d9271095f0ead`

## Important limitations

- The native macOS test overrides `VOID_GUEST_BASE` to `0x7000000000`, the address macOS selected for the reservation hint. The production ARM64 default is `0x2000000000`; macOS returned `0x7000000000` when asked for the production address. Exact guest-window reservation on Darwin/iOS remains unresolved and requires its own safe reservation design. The native test does not prove that production address reservation works on iOS.
- The runtime experiment proves semantics only for operations routed through the checked ABI. It does not prove every generated guest-memory operation is instrumented.
- Full lifted Sims 2 C corpus has not been regenerated and scanned. Remaining direct-memory emitter families include computed-return stack reads in `liftlib.py`; x87 FLD/FST/FSTP/FILD/FIST/FISTP and integer arithmetic sources; BT/BTS/BTR/BTC read-modify-write; indirect memory JMP; XLAT; LES/LDS/LFS/LGS/LSS; FNSTCW/FLDCW; and additional scalar/special handlers. These are not yet proven to route through the checked ABI. See `LIFTER_MEMORY_BYPASS_AUDIT.md`.
- No performance benchmark has been run. The global VM mutex on each checked access may be too expensive.
- The helpers are not merged into `main` and are not production-ready.

## Next gates

1. Instrument remaining x87 memory forms, bit-test/modify, indirect memory control flow, segment loads, XLAT and control-word/status-word accesses.
2. Compile emitted C from actual representative instructions for every patched family, not only hand-authored ABI fixtures.
3. Regenerate a representative/full lifted Sims 2 corpus and fail closed on any uninstrumented direct guest-memory access.
4. Test Darwin guest-window reservation safely at the production address (or redesign the address-space mapping model); do not infer iOS behavior from the macOS override.
5. Benchmark checked access overhead and assess lock contention before considering production integration.
6. Only after the above, begin full engine build/link, MoltenVK integration, IPA packaging, installation and gameplay.
