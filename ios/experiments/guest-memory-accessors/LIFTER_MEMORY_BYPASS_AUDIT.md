# Pinned lifter memory-bypass audit

Audit target:
- Upstream: `phys-winner/pc_decomp_ts2`
- Upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- pcrecomp submodule: `sp00nznet/pcrecomp`
- pcrecomp revision: `904ac3129d0c9d05efbeec19a1dce6abbe7f5d26`
- Files inspected: `tools/liftlib.py`, `tools/sse_ext.py`, `tools/lift/lift32.py`

## Scope of current passing tests

The successful run `46646197541` proves that the experimental adapter emits checked access expressions for:
- Generic scalar formatter paths, widths 1, 2, 4 and 8 bytes.
- MMX memory read/write.
- Selected SSE memory operations patched in `tools/sse_ext.py`: XMM memory-source reads, PMOV exact-width reads, MOVDDUP, FLDENV, FNSTENV, FISTTP, PEXTRB, PINSRB and PINSRW.
- Representative expression compilation against the experimental checked runtime.

The test does not regenerate the full game corpus and does not establish that every instruction handler is covered.

## Direct-memory paths found outside the checked formatter hooks

The following families have since been patched in the ephemeral checkout: POP32 stack destination through the checked formatter; REP MOVS through a full-span checked overlap-safe copy; REP STOS through checked repeated fill; non-REP MOVS/STOS/LODS through scalar checked accessors; CMPS/SCAS through checked element reads; SCASD through checked dword read. The native runtime tests exercise overlapping copy and repeated fill. The iOS compile fixture includes copy/fill helper calls.

The following source families still emit raw guest-memory operations in the pinned `lift32.py` and/or `liftlib.py`:

| Family | Source evidence | Required treatment |
|---|---|---|
| Computed-return stack access | `liftlib.py` lines 96, 105 | Still direct; route stack reads through checked 32-bit read |
| POP32 stack destination | `lift32.py` POP32 emitter | Patched to use checked formatter write for `POP32_VAL(esp)` |
| Bit test/modify | `lift32.py` lines 1262–1285 | Checked 32-bit read-modify-write; preserve flags and atomicity expectations |
| REP MOVS | `lift32.py` lines 1378–1396 | Patched to checked full-span overlap-safe copy; runtime tests cover overlap and copy permission validation |
| Non-REP MOVS | `lift32.py` lines 1397–1402 | Patched to checked scalar read then write |
| REP STOS | `lift32.py` lines 1403–1415 | Patched to checked repeated fill over full byte span |
| Non-REP STOS / LODS | `lift32.py` lines 1416–1428 | Patched to checked scalar writes/reads |
| CMPS / SCAS | `lift32.py` lines 1430–1470 | Patched to checked element reads; actual per-element fault timing still requires instruction-level validation |
| Indirect memory JMP | `lift32.py` lines 1570–1573 | Checked 32-bit pointer read |
| x87 FLD / FILD | `lift32.py` lines 1589–1616 | Checked 4/8/10-byte loads with correct float/int interpretation |
| x87 FST / FSTP | `lift32.py` lines 1618–1642 | Checked 4/8/10-byte stores |
| x87 FIST / FISTP | `lift32.py` lines 1644–1656 | Checked 2/4/8-byte stores |
| x87 integer arithmetic source | `lift32.py` lines 1718–1730 | Checked 2/4-byte reads |
| FNSTSW memory destination | `lift32.py` lines 1824–1830 | Checked 2-byte write |
| XLAT | `lift32.py` lines 1904–1906 | Checked 1-byte read |
| SCASD | `lift32.py` lines 2082–2086 | Patched to checked 4-byte read |
| LES/LDS/LFS/LGS/LSS | `lift32.py` lines 2088–2099 | Checked 4-byte offset and 2-byte selector reads |
| FNSTCW / FLDCW | `lift32.py` lines 2110–2118 | Checked 2-byte write/read |
| Generic FPU source helper | `lift32.py` lines 2208–2220 | Checked 4/8-byte reads and reject unsupported widths |

Other source hits in this file include direct `MEM*` operands in helpers and handlers. This table is a concrete inventory of reviewed paths, not a proof that it is exhaustive.

## Risks and semantic requirements

- A mechanical `MEMxx(a)` textual replacement is unsafe: writes are lvalues and some instructions require read-modify-write behavior.
- REP MOVS/STOS/CMPS/SCAS need x86 direction-flag behavior, overlap semantics, count overflow handling, and precise guest fault behavior.
- x87 80-bit values are exactly 10 bytes. They must not be widened to a 16-byte SIMD read or truncated to 8 bytes.
- A checked read followed by a checked write is not atomic as a read-modify-write operation. Bit-test/modify needs a dedicated runtime helper or explicit lock discipline.
- Bulk operations must validate the complete source and destination spans before modifying memory, so a protection fault cannot leave a partial copy/fill.
- Runtime helpers currently serialize against VM map/protect changes with `vm_lock`. Lock duration and guest-thread interactions require further analysis and benchmarking.

## Current disposition

`KNOWN INCOMPLETE`: the current adapter and SSE patch do not yet cover all direct-memory emitters. Do not merge into `main`, regenerate a production IPA, or describe 4 KiB guest-page semantics as fully solved until the remaining emitters are instrumented and a regenerated lifted-code corpus is scanned and tested.
