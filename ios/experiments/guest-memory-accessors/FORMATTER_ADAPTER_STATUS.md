# Formatter adapter status — 2026-12-01

## Verified in isolated CI

Latest run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46640577951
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
- A guarded patcher now adapts the actual pinned `tools/sse_ext.py` paths:
  XMM memory sources use checked 16-byte reads; PMOV uses checked reads of
  the exact computed width; MOVDDUP, FLDENV, FISTTP, PEXTRB, PINSRB and PINSRW
  use checked scalar accesses; FNSTENV uses a checked 28-byte fill and checked
  offset writes.
- The patcher fails closed if any targeted direct `MEM8/16/32/64`, PMOV
  `memcpy(ADDR(...))`, XMM `xmm_ld(ADDR...)`, or FNSTENV `memset(ADDR...)`
  path remains in the patched SSE extension source.
- CI executes the patched upstream `lift_ext()` against representative
  Capstone operands for these instruction families, with Capstone 5.0.6,
  against upstream commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b`.
- The SSE patch is now invoked by the existing `tools/ios_patch_upstream.py`
  ephemeral Darwin patcher on the pinned checkout. CI runs that full patcher,
  imports the resulting patched `vendor/upstream/tools/sse_ext.py`, executes
  representative lift cases again, and verifies the direct-memory patterns
  are absent after the integrated patch pipeline.

CI tests the adapter through the actual pinned vendor method bodies extracted
from `tools/lift/lift32.py`, compiles representative generated C fragments
(including 10-byte x87 and 16-byte SIMD operations) with Clang, executes the
patched upstream SSE lifter on representative operands, and runs the
byte-array semantic tests with ASan/UBSan. The emitted SSE C is not yet
compiled as a full generated function corpus.

## Remaining direct-memory paths — not covered

This adapter is not a complete lifted-memory solution. The pinned source has
special paths that bypass the two standard formatter methods and the MMX
helpers:

- String instructions in `tools/lift/lift32.py`: REP MOVS uses raw
  `memmove(ADDR(...))`; REP STOS uses `memset` / `MEMSET16` /
  `MEMSET32`; non-REP MOVS/STOS/LODS and CMPS/SCAS have direct memory paths.
- x87 in `tools/lift/lift32.py`: FLD/FST/FSTP and FPU integer forms use
  raw `ADDR` pointers, `fp_ld80`, and `fp_st80` in addition to MEM*.
- The isolated patcher now covers every direct scalar `MEM*` and raw
  guest-memory `memcpy/memset` pattern found in the pinned `tools/sse_ext.py`
  inventory. It has not yet been wired into the production upstream patcher.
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

Next compile representative emitted SSE instruction functions against the
actual runtime headers, then adapt checked bulk string-instruction paths and
cover x87 4/8/10-byte operations end-to-end
and run a full-corpus generated-C audit
that fails if any guest-memory path still emits a raw `ADDR`, `MEM*`,
`memcpy`, `memmove`, or `memset` access without an explicitly reviewed
exception.


## Real pinned Lifter adapter — 2026-12-01

- Added `lifter_adapter.py`, which installs checked scalar read/write
  formatters onto the actual pinned `pcrecomp.tools.lift.lift32.Lifter`
  class, and redirects its MMX memory operand helpers while preserving
  register-only MMX behavior.
- Scalar widths outside 1/2/4/8 bytes fail closed. The adapter does not
  pretend to support 10-byte x87 or 16-byte vector writes.
- CI test imports the real pinned Lifter class from submodule commit
  `904ac3129d0c9d05efbeec19a1dce6abbe7f5d26`, installs the adapter, and
  verifies scalar reads/writes, MMX memory reads/writes, unchanged MMX
  register paths, and unsupported-width rejection.
- Successful CI:
  https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46641851641
- This verifies Python-level adapter installation and emitted expression
  strings only. It does not compile generated C or implement the
  `RECOMP_GUEST_READ/WRITE*` C ABI in the runtime. Do not enable this adapter
  in the production build until that ABI exists and has runtime tests.
