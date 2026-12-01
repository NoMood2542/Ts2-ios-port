# Checked guest-memory code-generation experiment

This remains isolated from `main` and is not wired into the upstream lifter.

## New prototype

`ios_memory_codegen.py` emits checked read expressions, write statements, and
bulk copy/fill statements. It deliberately uses statement-level forms because
the upstream `MEM*()` macros are both rvalues and lvalues; replacing them with
a function-like macro is not sufficient.

The generated forms evaluate address/value/length expressions once and carry
explicit byte widths, including 10-byte x87 and 16-byte SIMD operations.

## Current CI scope

- Portable byte-array accessor semantics under ASan/UBSan.
- Python tests for generated C fragments, exact access widths, and
  single-evaluation constraints.

## Important limitations

- These Python tests inspect generated fragments; they do not compile those
  fragments as C or run them against the real upstream lifter.
- The emitter is not integrated with `CheckedLifter._fmt_read`,
  `CheckedLifter._fmt_write`, `sse_ext.lift_ext`, or the vendor generator.
- REP/string, x87, SSE special cases, and all generated output still require
  complete coverage analysis.
- No production code, upstream source, or `main` branch has been changed.

Next gate: validate the exact pinned vendor formatter contract, then build a
minimal integration adapter with generated fixture functions before attempting
a full corpus regeneration.

CI now includes a separate Python unittest step for these emitter-fragment checks.
