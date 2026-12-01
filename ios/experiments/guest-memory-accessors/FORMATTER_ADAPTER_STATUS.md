# Formatter adapter status — 2026-12-01

## Verified in isolated CI

Latest run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46639610820
Formatter baseline run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46638796896
Earlier formatter integration run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46638289098

Pinned vendor source:
- Repository: `sp00nznet/pcrecomp`
- Commit: `904ac3129d0c9d05efbeec19a1dce6abbe7f5d26`

The experiment now has a `CheckedMemoryFormatter` mixin that preserves the
vendor formatter's expression contract:

- `_fmt_mem_read(mem, size)` emits a checked rvalue expression.
- `_fmt_mem_write(mem, size, value)` emits an assignment-compatible checked
  expression that yields the stored value.
- The standard formatter accepts only 1, 2, 4 and 8-byte widths; unknown widths
  fail closed instead of inheriting the vendor's 32-bit fallback.
- Separate vendor `_mm_read` and `_mm_write` methods are overridden so MMX
  memory operands also route through checked 8-byte accesses. MMX register
  operands retain their register behavior.
- Dedicated 10-byte x87 extended load/store emitters stage through local byte
  buffers and call the existing `fp_ld80` / `fp_st80` conversion routines.
- A 16-byte aggregate store emitter now supports SIMD-shaped values without
  invalid C struct casts; the CI fixture compiles this generated form.
- Added checked 16-byte aggregate reads, fixed-width byte-span reads and bulk
  fills to the formatter adapter.
- A guarded patcher now adapts two actual pinned `tools/sse_ext.py` paths:
  memory-source XMM operands use a checked 16-byte read, and PMOV memory
  operands use a checked read of the exact computed byte width.
- CI checks the patched upstream `lift_ext()` output for `paddb xmm, [mem]`
  and `pmovzxbd xmm, [mem]`, with Capstone 5.0.6, against upstream commit
  `3bebe11e1067af564a3e43e3b943a6a8ed82413b`.

CI tests the adapter through the actual pinned vendor method bodies extracted
from `tools/lift/lift32.py`, compiles representative generated C fragments
(including 10-byte x87 and 16-byte SIMD operations) with Clang, executes the
patched upstream SSE lifter on representative operands, and runs the
byte-array semantic tests with ASan/UBSan.

## Remaining direct-memory paths — not covered

This adapter is not a complete lifted-memory solution. The pinned source has
special paths that bypass the two standard formatter methods and the MMX
helpers:

- String instructions in `tools/lift/lift32.py`: REP MOVS uses raw
  `memmove(ADDR(...))`; REP STOS uses `memset` / `MEMSET16` /
  `MEMSET32`; non-REP MOVS/STOS/LODS and CMPS/SCAS have direct memory paths.
- x87 in `tools/lift/lift32.py`: FLD/FST/FSTP and FPU integer forms use
  raw `ADDR` pointers, `fp_ld80`, and `fp_st80` in addition to MEM*.
- Remaining SSE in `tools/sse_ext.py`: FPU environment `memset`, direct
  `MEM16/32/64` special cases, and other paths not yet adapted. The two
  targeted XMM/PMOV memory-source paths are covered by the isolated patcher.
- Project overrides in `tools/liftlib.py`: RET/REP MOVS/PMULUDQ paths use
  MEM* or `xmm_ld` directly.
- Runtime helpers in `android/runtime/recomp_types.h`: `xmm_ld/xmm_st`
  and 80-bit helpers access raw host pointers.

The generic 10-byte and 16-byte prototype emitters are not evidence that these
special instruction paths are intercepted.

## Not verified

- No full Sims 2 generated C corpus has been regenerated or instrumented.
- No proof that every lifted guest-memory access is checked.
- No runtime integration with upstream `memory.c` or the iOS process memory
  model.
- No native 16 KiB-host mixed-protection enforcement proof.
- No performance measurement.
- No change to `main` or production upstream source.

## Next gate

Continue with SSE memory-destination paths and FPU-environment/special scalar
accesses, then adapt checked bulk string-instruction paths. Cover x87
4/8/10-byte operations end-to-end
and run a full-corpus generated-C audit
that fails if any guest-memory path still emits a raw `ADDR`, `MEM*`,
`memcpy`, `memmove`, or `memset` access without an explicitly reviewed
exception.
