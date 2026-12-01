# Guest-memory accessor experiment

Branch: `experiment/guest-memory-accessors`
Base: `d1e1a966b80fa512790e0792da7dd47a1cc12a45` (main at experiment creation)

This branch is isolated from `main`. All upstream changes are applied only to an ephemeral pinned checkout in CI. The upstream repository itself is never modified.

## Verified

- Portable byte-array semantic prototype passes ASan/UBSan tests for unaligned and cross-page scalar-like access, 16-byte SIMD-sized and 10-byte x87-sized access, mixed permissions, denied writes without partial modification, overlapping copy, fill, bounds and overflow.
- Pinned upstream `memory.c` compiles for `arm64-apple-ios16.0` with the experimental checked scalar ABI.
- The real upstream VM runtime executes on a macOS 15 runner with a measured 16 KiB host page. Native tests pass for 4 KiB guest-page cross-boundary access, permission denial, no partial write, 16-byte SIMD-sized reads/writes, 10-byte x87-sized reads/writes, bulk fill, and concurrent protection changes.
- Runtime checked accesses hold `vm_lock` across guest-page metadata validation and the actual copy/fill. VM protection/free operations use the same lock.
- The real pinned pcrecomp `Lifter` adapter emits checked scalar reads/writes, MMX memory reads/writes, XMM blob reads, PMOV byte reads, and checked fill/address-write expressions.
- The patched upstream SSE extension source passes integration tests with the actual pinned Lifter for XMM/PMOV/FNSTENV and the targeted FLDENV, FISTTP, MOVDDUP, PEXTRB, PINSRB and PINSRW memory paths.
- iOS compile probes include scalar and byte-blob/fill helper expressions.

Latest fully successful workflow including actual-Lifter SSE integration and native runtime SIMD/x87-sized checks:
- Run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46646197541
- Commit: `ee8c8e833caa65eb617e2021589222b9b1cb8a28`

## Important limitations

- The native macOS test overrides `VOID_GUEST_BASE` to `0x7000000000`, the address macOS selected for the reservation hint. The production ARM64 default is `0x2000000000`; macOS returned `0x7000000000` when asked for the production address. Exact guest-window reservation on Darwin/iOS remains unresolved and requires its own safe reservation design. The native test does not prove that production address reservation works on iOS.
- The runtime experiment proves semantics only for operations routed through the checked ABI. It does not prove every generated guest-memory operation is instrumented.
- Full lifted Sims 2 C corpus has not been regenerated and scanned. A source audit of the pinned lifter found numerous remaining direct-memory emitter families: computed-return stack reads; REP and non-REP MOVS/STOS/LODS; CMPS/SCAS; x87 FLD/FST/FSTP/FILD/FIST/FISTP and integer arithmetic sources; BT/BTS/BTR/BTC read-modify-write; indirect memory JMP; XLAT; SCASD; LES/LDS/LFS/LGS/LSS; FNSTCW/FLDCW; and additional scalar/special handlers. These are not yet proven to route through the checked ABI. See `LIFTER_MEMORY_BYPASS_AUDIT.md`.
- No performance benchmark has been run. The global VM mutex on each checked access may be too expensive.
- The helpers are not merged into `main` and are not production-ready.

## Next gates

1. Pass the expanded actual-Lifter special-instruction test and compile its emitted C expressions against the patched runtime.
2. Inventory every memory-emission family in the pinned lifter, SSE extension, stack, string, x87, SIMD, bit-operation and bulk paths.
3. Regenerate a representative/full lifted Sims 2 corpus and fail closed on any uninstrumented direct guest-memory access.
4. Test Darwin guest-window reservation safely at the production address (or redesign the address-space mapping model); do not infer iOS behavior from the macOS override.
5. Benchmark checked access overhead and assess lock contention before considering production integration.
6. Only after the above, begin full engine build/link, MoltenVK integration, IPA packaging, installation and gameplay.
