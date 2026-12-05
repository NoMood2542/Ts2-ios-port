# Guest memory access audit — pinned 4 KiB guest pages on Darwin hosts

**Upstream pin:** `phys-winner/pc_decomp_ts2@3bebe11e1067af564a3e43e3b943a6a8ed82413b`  
**Lifter dependency:** `sp00nznet/pcrecomp@904ac3129d0c9d05efbeec19a1dce6abbe7f5d26`  
**Scope:** static source/emitter audit only. No generated proprietary game C, Apple SDK build, device run, or checked-access implementation is included.

## 1. Corrected understanding of the existing VM

The upstream VM already tracks each 4 KiB guest page independently in `page_state[]` and `page_protect[]`. It discovers the host page size at runtime with `sysconf(_SC_PAGESIZE)`, supports host pages from 4 KiB through 64 KiB in the flat guest-window configuration, and groups `mprotect` operations at host-page granularity.

For a host page containing several guest pages, `host_page_protection()` ORs the host permissions needed by committed siblings. The source explicitly documents the consequence: guest metadata remains exact, but hardware faults cannot enforce mixed subpage protections. This is not a missing page-size probe or an absent 16 KiB reservation strategy; it is a gap between exact guest metadata and coarse host PTE permissions.

The segmented guest map separately rejects any host page size other than 4 KiB. The ordinary ARM64 flat 4 GiB guest window is the relevant configuration for this iOS port. The runtime logs the actual page size; this audit does **not** claim that an iPhone 12 device run has measured it.

## 2. Actual main Legacy Collection lifting path

`tools/lift_sims2.py` imports `tools/liftlib.py`. The latter prepares the pinned pcrecomp submodule, imports `tools.lift.lift32.Lifter`, and wraps it with `CheckedLifter`. It also imports the project's `tools/sse_ext.py` instruction extensions. The CPU-state translator `lift32_cpu.py` is a separate pcrecomp path and is not imported by the main `lift_sims2.py` pipeline; do not confuse its `rd8/wr8` API with the Legacy generated-code ABI.

## 3. Memory-access emitter inventory

| Emitter family | Current emitted access | Width / shape | Required checked operation |
|---|---|---|---|
| Generic x86 memory operands | `_fmt_mem_read/_fmt_mem_write` in pcrecomp `lift32.py` | 1, 2, 4, 8 bytes; fallback currently emits 4 bytes | checked read/write of exact decoded width; reject unsupported widths instead of silently falling back |
| MMX memory operands | `_mm_read/_mm_write` | 8 bytes | checked 64-bit read/write |
| Stack/control-flow helpers | direct `MEM32(esp)`, `PUSH32/POP32`, return and indirect-call targets | 4 bytes | checked stack and indirect-target loads/stores |
| REP MOVS | `memmove(ADDR(...), ADDR(...), byte_count)` for repeated form; scalar `MEM*` for non-repeated | variable length, overlap-sensitive, DF forward/backward | checked bulk move with source-read and destination-write validation, overlap semantics, bounds/overflow handling |
| REP STOS | `memset`, `MEMSET16`, `MEMSET32`; scalar `MEM*` otherwise | variable length | checked bulk fill with destination-write validation |
| REP LODS | `MEM8/16/32` in loop | 1/2/4 bytes per iteration | checked repeated reads; stop at first guest fault with correct partial progress |
| CMPS / SCAS | `MEM8/16/32` in loop | 1/2/4 bytes per iteration | checked repeated reads; preserve flags, pointer and count semantics on fault |
| SSE/SSE2 generic | `MEM32/64`, `xmm_ld/xmm_st` | 4, 8, 16 bytes | checked scalar and 128-bit reads/writes |
| Project SSE extensions | `tools/sse_ext.py`: `MEM16/32/64`, `xmm_ld`, direct `memcpy(ADDR(...))`, direct `memset(ADDR(...), 28)` | 2/4/8/16/28 bytes | checked scalar, vector and x87-environment accesses |
| x87 loads/stores | pcrecomp `lift32.py`: `MEM*`, direct float/double pointer casts, `fp_ld80/fp_st80` | 2/4/8/10 bytes | checked 16/32/64-bit and 80-bit accesses |
| x87 integer conversion | `MEM16/32/64` | 2/4/8 bytes | checked writes |
| Runtime vector helpers | `recomp_types.h`: `xmm_ld/xmm_st` use raw `memcpy(ADDR(a), ...)` | 16 bytes | replace with checked guest vector helpers |
| Runtime x87 helpers | `fp_ld80/fp_st80` receive guest pointers from generated code | 10 bytes | route through checked guest read/write helpers |
| Special instruction extensions | `tools/liftlib.py` REP MOVS override, `tools/sse_ext.py` custom emitters | mixed | audit each custom emitter independently; generic formatter changes do not cover them |

### Confirmed bypasses that a generic MEM macro change would miss

- Repeated MOVS uses host `memmove` directly. The source and destination are guest virtual addresses translated by `ADDR`, but the host bulk operation bypasses per-guest-page checks.
- Repeated STOS uses host `memset` or custom fill helpers directly.
- x87 64-bit and 80-bit forms use raw pointer casts / `fp_ld80` / `fp_st80`.
- 128-bit SSE paths use `xmm_ld/xmm_st`, implemented with raw `memcpy`.
- `fldenv/fnstenv` extension clears 28 bytes through raw `memset`, then writes fields.
- The project's own REP MOVS override in `tools/liftlib.py` is independent of the vendor's generic operand formatter and must be changed too.

## 4. Required runtime API shape

Do not preserve an unchecked C lvalue interface as the final abstraction. Introduce explicit guest operations with access direction and byte length, conceptually:

- `guest_read(addr, dst, length)`
- `guest_write(addr, src, length)`
- typed read/write helpers for 8/16/32/64-bit values and floating-point bit patterns
- `guest_move(dst, src, length)` with overlap semantics
- `guest_fill(dst, byte_value, length)` and typed repeated stores
- `guest_read80/guest_write80` for x87 extended values
- `guest_read128/guest_write128` for SSE vectors

These operations must validate the complete guest range against per-page state and access rights, including integer overflow, guest address wrap, unaligned accesses and operations crossing one or more 4 KiB boundaries. They must preserve x86 partial-progress semantics for REP instructions and report a guest access violation through the emulator's guest exception path, not a host process crash.

The current `MEM*` macros are lvalues, so changing them to function calls requires updating generated write sites and read-modify-write emitters. Do not attempt a blind textual macro replacement. Any helper that returns a raw pointer after checking is only an interim approach: its validity can race with concurrent `VirtualProtect`/decommit unless the VM access and protection-update synchronization contract is designed explicitly.

## 5. Test matrix before enabling the implementation

1. Each width 1/2/4/8/10/16/28 bytes, aligned and unaligned.
2. Reads and writes fully within one 4 KiB page.
3. Accesses crossing 4 KiB and 16 KiB boundaries.
4. Mixed sibling-page permissions inside one 16 KiB host page: RO + RW, NOACCESS + RW, committed + reserved, guard + ordinary.
5. Address overflow / wrap at the 32-bit guest address boundary.
6. REP MOVS overlap in both directions; REP STOS; REP LODS; CMPS/SCAS stop conditions and partial progress.
7. x87 80-bit and environment images; SSE 128-bit memory operands; MMX 64-bit operands.
8. Concurrent guest access while another thread changes protection or decommits pages.
9. Guard-page first-access semantics and guest exception dispatch.
10. Performance benchmark against the current direct-pointer baseline on representative game startup, neighborhood load, and live simulation workloads.

## 6. Status and decision

- The 16 KiB issue is a **real exact-protection limitation**, not proof that every guest access crashes. The current host PTE policy deliberately grants the union of sibling permissions, while the metadata remains exact.
- Correctness-first direction remains explicit checked access operations generated for every family above.
- No partial patch has been applied. A generic scalar-only rewrite would leave REP, x87, SSE, and vector helpers bypassing checks and would provide false confidence.
- This inventory is source-verified at the pinned upstream and submodule commits. Generated-code coverage and runtime behavior remain unverified until original game files are supplied locally by the user and the CI build can generate the private report; no game files are required in this public repository.


## 7. Existing metadata-check and fault-dispatch primitives

A further source pass found useful existing building blocks:

- `android/host/memory.c` already has `range_access(address, size, write)`, exposed as `void_vm_readable(address, size)` and `void_vm_writable(address, size)`. It rejects 32-bit range overflow, requires every touched 4 KiB page to be committed, and checks the guest page's stored protection. This is the metadata validator the checked-access implementation should reuse rather than reimplementing a second page table.
- These helpers currently perform metadata checks only; they do not copy data, and the current implementation does not hold `vm_lock` across check-plus-access. A new access transaction must define synchronization against concurrent `VirtualProtect`, decommit, release and file-map replacement. Calling `void_vm_readable/writable` and then doing a separate raw `memcpy` is not race-safe by itself.
- `android/host/core.c:on_signal()` logs and dumps the host fault, then restores/re-raises the signal or raises the default signal. It does not decode the ARM64 instruction, synthesize a Win32 access-violation record, or resume guest execution. It is a crash journal, not a guest fault emulator.
- `void_fault_guest()` only maps a host fault address back to a guest VA for diagnostics. It is not an access-rights dispatcher.
- The guest C++ EH machinery in `recomp_types.h` / `runtime/native32/eh32.c` is not evidence of a working Win32 structured-exception dispatch path for invalid guest loads/stores.

### Implementation implication

The checked helpers must perform validate + transfer as one VM-synchronized operation, and on failure route to a deliberately defined guest-fault policy. Until a guest AV dispatch path is implemented and tested, fail-closed termination with a precise guest VA/access/width diagnostic is safer than allowing the coarse host PTE to grant unintended access. This does not yet provide Windows-compatible exception recovery; that limitation must remain explicit.


## 8. First checked-transfer runtime prototype (not yet built)

The Darwin patch generator now adds four host APIs to the ephemeral pinned upstream checkout:

- `void_vm_read_checked(address, out, size)`
- `void_vm_write_checked(address, data, size)`
- `void_vm_move_checked(destination, source, size)`
- `void_vm_fill_checked(destination, value, size)`

Each operation acquires the existing `vm_lock`, validates the complete source/destination ranges using existing `range_access()` and the 4 KiB `page_state/page_protect` metadata, performs the transfer while still holding the lock, then releases it. This closes the check-then-`memcpy` race against VM API operations that use the same lock for protection changes, decommit, release and file mapping. Move uses `memmove` to preserve overlap semantics.

**Scope is deliberately limited:** these are host runtime primitives, not yet wired into the lifter or `recomp_types.h`. They return failure but do not yet synthesize a Windows access-violation exception. The caller-side fail-closed fault policy and exact x86 partial-progress behavior for REP instructions still need design. The source patch has not been run through the iOS toolchain, and no unit or device test has executed. Therefore this is a prototype implementation, not a resolved P0 blocker.

Before integration, tests must cover zero-length and null buffers, 32-bit overflow, reserved/uncommitted pages, mixed permissions within a 16 KiB host page, unaligned/cross-page transfers, overlapping moves, and concurrent protection/decommit attempts. A separate benchmark is required because serializing each transfer on the global VM lock may be expensive; optimize only after correctness is demonstrated.


## 9. Scalar emitter integration prototype (not built or tested)

The ephemeral Darwin patch generator now also patches the pinned upstream `tools/liftlib.py`:

- `CheckedLifter._fmt_mem_read()` emits `void_guest_load(address, width, instruction_pc)` for ordinary scalar memory reads.
- `CheckedLifter._fmt_mem_write()` emits `void_guest_store(address, value, width, instruction_pc)` for 1/2/4/8-byte scalar writes. Unsupported store widths emit a lift trap instead of silently falling back to a 32-bit store.
- The project's custom computed-RET stack read and its sequential REP-MOVS override are separately routed through the checked helpers because they bypass the vendor generic operand formatter.
- The runtime helpers fail closed via `void_fatal` and report access direction, lifted PC, guest VA, and width. They do not emulate Win32 SEH or resume execution.

**Known remaining direct-access bypasses:** vendor PUSH/POP stack macros (`PUSH32`, `POP32_VAL`, `PUSH16`, `POP16_VAL`), indirect call/jump emitters that spell `MEM32` directly, vendor REP MOVS/STOS/LODS/CMPS/SCAS paths, SSE lane and 128-bit helpers, x87 raw float/double and 80-bit accesses, and project SSE-extension raw `memcpy/memset(ADDR(...))`. These are not covered by this prototype. In particular, generic POP-to-memory needs a dedicated lowering because the checked read formatter returns an rvalue and cannot serve as the vendor POP macro's destination lvalue.

No source-generation run, compiler build, unit test, link test, or iPhone runtime test has been executed. Treat this as a narrow integration prototype only; mixed checked and unchecked access remains unsafe for claiming 16 KiB-page correctness.


## 10. Stack macro integration prototype (not built or tested)

The Darwin patch generator now patches the pinned runtime `android/runtime/recomp_types.h` so `PUSH32`, `POP32_VAL`, `PUSH16`, and `POP16_VAL` use the checked scalar accessors. Derived `PUSHAD` and `POPAD` therefore inherit checked accesses. The stack pointer is adjusted only after the checked transfer succeeds, preserving the existing macro ordering. These legacy macros pass PC=0 because their current expansion interface has no instruction-PC parameter; their failure diagnostics still include the exact guest VA, width and direction.

This does not cover indirect CALL/JMP paths that directly emit `MEM32`, or the remaining string/SSE/x87 paths listed above. No generation/build/test/device validation has run.


## 11. Indirect control-flow memory operands (not built or tested)

The Darwin patch generator now patches the pinned pcrecomp `tools/lift/lift32.py` indirect CALL and computed JMP emitters. Memory-indirect targets are formatted through the project's `CheckedLifter._fmt_mem_read()`, so they use the checked scalar read helper and carry the current lifted instruction PC. The patch is exact-match guarded and will abort if the pinned emitter text drifts.

This does not yet cover every control-flow form or the remaining string/SSE/x87 bypasses. No generator execution or compilation has occurred.


## 12. Remaining emitter-family integration prototype (source-only)

The Darwin patch generator has been extended to cover the remaining known direct guest-memory emitter families:

- **REP/string:** the project `CheckedLifter` intercepts MOVS/STOS/LODS and CMPS/SCAS before the vendor lowering. It emits per-element checked accesses, updates ESI/EDI and ECX only after each completed element, honors DF, preserves overlapping MOVS propagation, and stops REPE/REPNE on the final comparison result. This intentionally avoids bulk `memmove/memset`, which cannot preserve element-level partial progress when a guest access fails. Address-size and FS/GS segment overrides are explicitly trapped rather than silently mis-lowered.
- **SSE/SSE2:** the separate `lift32_sse.py` lane/MXCSR/move emitters use checked scalar reads/writes; the central 128-bit `xmm_ld/xmm_st` helpers use checked 16-byte transfers.
- **Project SSE extensions/MMX:** raw PMOVZX source copies, PEXTRB/PINSRB/PINSRW, MOVDDUP, FPU environment loads/stores, FISTTP, and MMX memory operands are routed through checked accessors.
- **x87:** scalar float/double/integer operands, 80-bit FLD/FSTP, qword FISTP, arithmetic memory sources, status/control-word accesses, and x87 environment operations are routed through checked accessors. 80-bit values are copied into a local 10-byte buffer before conversion.
- **Special scalar bypasses:** bit-test memory operands, patch-site reads, XLAT, far-pointer loads, DOS computed RET, and the project-specific IAT tail-jump stack/slot reads are patched. Generic scalar reads/writes, stack macros, indirect CALL/JMP and computed RET were handled in the preceding sections.

**Critical qualification:** these changes are source transformations in `tools/ios_patch_upstream.py`; they have not been executed against the pinned checkout. No generated-C audit has run, so this list is the intended patch coverage, not proof that every generated guest-memory access is checked. The global VM lock also serializes every element of REP instructions and every scalar/SIMD transfer; performance must be benchmarked. Guest access violations still terminate fail-closed; Win32 SEH recovery is not implemented.


## 13. Generated-C fail-closed gate

The full-engine build now syntax-checks `tools/ios_patch_upstream.py` before execution and syntax-checks the patched pinned Python lifter modules immediately after patch application. The generated-source bundle step scans every lifted C source after stripping C comments and string literals while preserving line numbers. It rejects remaining `MEM8/16/32/64/F/D(...)`, `ADDR(...)`, `GPTR(...)`, and `MEMSET16/32(...)` expressions. The additional `MEMF`/`MEMD` checks are important: the pinned `recomp_types.h` defines these floating-point lvalue macros separately from `MEM8/16/32/64`, so omitting them would leave a scanner blind spot. The only accepted guest-memory path is through the checked helpers.

This is a build gate, not a completed test result: it has not run yet. If it reports remaining accesses, the build must remain blocked until each is classified and converted or explicitly proven not to reference guest memory. The scanner strips C comments and string literals while preserving line numbers, reducing false positives without weakening the raw-access gate.


## 14. iOS-specific guest window address and Mach VM API

- The upstream default ARM64 guest base is `0x2000000000` (128 GiB). XNU's iOS ARM64 user VM ceiling is lower, so that default cannot be used for iOS.
- The Darwin patch generator now selects `0x0000000800000000` (32 GiB) only when `VOID_IOS_APP` is defined. The 4 GiB guest window therefore ends at 36 GiB, below the iOS ARM64 user VM ceiling. Android/macOS retain the upstream 128 GiB base.
- The iOS SDK intentionally rejects `<mach/mach_vm.h>`. The iOS branch includes `<mach/vm_map.h>` and calls `vm_allocate`, `vm_protect`, and `vm_deallocate` with `vm_address_t`/`vm_size_t`; the macOS branch continues to use `mach_vm_*`.
- Added `ios_vm_map_compat_probe.c` to compile-check the iOS API signatures and 64-bit address/size types. Added a Darwin runtime probe at the 32 GiB base; it verifies exact fixed reservation of the 4 GiB window on a 16 KiB macOS host page configuration.
- **Verified in GitHub Actions run #213:** iOS SDK probes PASS; selected iOS ARM64 host objects PASS including patched `memory.c`; exact 4 GiB fixed-window probe PASS on the 16 KiB Darwin runner; renderer, glslang and unsigned launcher build PASS.
- **Not verified:** the macOS probe is not an iPhone device test. Actual fixed reservation and subrange mapping on iPhone 12 remain pending. The full generated Sims 2 engine compile/link was skipped in this audit workflow and must be verified by the Codemagic full-engine build.


## 15. Compile-time iOS guest-window ceiling guard

The Darwin patch generator now emits a compile-time guard in `recomp_types.h`: when `VOID_IOS_APP` is defined, `VOID_GUEST_BASE + VOID_GUEST_SPAN` must not exceed the XNU iOS ARM64 user VM ceiling (`0x0000000FC0000000`). The iOS SDK probe independently asserts the 32 GiB base plus 4 GiB span fits that range.

**Verified in GitHub Actions run #218:** patched upstream/lifter, iOS vm_map API probe, host ARM64 object compile (including `memory.c` and the range guard), combined symbol audit, 16 KiB Darwin exact-window runtime probe, and unsigned launcher build all PASS. The 4 GiB runtime probe runs on the macOS 16 KiB host, not on an iPhone.


## 16. Cached checked-access fast path (isolated iOS branch; validation pending)

The original checked-access prototype acquired the single global `vm_lock` and called `range_access()` for every scalar/vector load and store. That meant the lifted guest's hottest memory operations paid a mutex acquisition plus a page-state/protection walk each time. The iOS runtime log showed high guest CPU time; the exact percentage attributable to this path was not yet measured, but the implementation was an obvious performance risk.

The isolated `work/ios-apk-touch-port` branch now changes that path:

- Common single-4-KiB-page accesses use a 64-entry thread-local direct-mapped cache of `page_state` and `page_protect`, keyed by a global VM epoch.
- A fast-reader gate protects both the cached metadata check and the actual memory copy.
- Every VM writer acquires the existing writer mutex, closes the fast-reader gate, drains active readers, updates VM mappings/page metadata, increments the epoch, then reopens the gate. This prevents a concurrent decommit/protect/release from invalidating a pointer while a checked transfer is in flight.
- Cross-page accesses, cache misses and accesses arriving while the gate is closed retain the exact `range_access()` validator and serialized fallback.
- Read, write, move and fill helpers all use the same fast/slow contract.

This is a performance implementation, not permission to bypass guest-page validation. It remains **unaccepted** until the patched `memory.c` compiles for iOS ARM64, the concurrency/range stress suite passes, the full generated engine links, and an iPhone benchmark confirms a measurable improvement. No numerical speedup is claimed.
