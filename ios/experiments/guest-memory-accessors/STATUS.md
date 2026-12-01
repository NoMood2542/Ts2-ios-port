# Guest-memory accessor experiment

Branch: experiment/guest-memory-accessors
Base: d1e1a966b80fa512790e0792da7dd47a1cc12a45 (main at experiment creation)

This branch is isolated from main. It contains a portable byte-range accessor prototype, semantic tests, and a macOS 15 GitHub Actions workflow.

The prototype checks all 4 KiB guest-page metadata touched by a byte range before copying/filling. Tests cover unaligned and cross-page scalar-like access, 16-byte SIMD-sized and 10-byte x87-sized access, denied writes across mixed permissions, overlapping copy, fill, and bounds/overflow.

This is NOT integrated into upstream or generated Sims 2 code. It does NOT validate iOS hardware page protection, signal/fault recovery, performance, or complete lifter coverage. Passing this test would establish only the semantic behavior of the proposed helper layer.

Next gates after CI:
1. Verify the test compiles and passes with ASan/UBSan on macOS.
2. Add code-generation experiments for scalar, stack, string, SIMD, x87, and bulk paths.
3. Regenerate a representative lifted corpus and scan for uninstrumented memory primitives.
4. Benchmark helper overhead against direct access.
5. Only then design a real 16 KiB-host OS protection test.
