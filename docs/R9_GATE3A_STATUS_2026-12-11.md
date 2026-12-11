# R9 Gate 3A — Guest-Memory Reconstruction Status

**Status date:** 11 December 2026  
**Project:** The Sims 2 Legacy Collection → Nagori iOS  
**Workstream:** R9 WebAssembly guest-memory reconstruction  
**Gate:** 3A — establish a valid and functionally meaningful guest-memory module

> **Evidence boundary:** This status consolidates the R7.1/R9/R9.1 history and the R10 report supplied in the project conversation. R10's source, binary and test artifacts were not attached to this Git update or independently re-executed here. R10's 46/46 result and hashes are therefore recorded as **reported**, not independently reproduced.

## Executive status

**R10 module-level Gate 3A: REPORTED PASS (46/46). Full lifted-code and Nagori integration: OPEN.**

R10 is a new valid-WAT/WASM backend reconstructed from the documented guest-memory contract, not a repair of the malformed original 40,485-byte WAT. The supplied report states that Wasmtime 51.0.0 produced, validated, instantiated and executed a 1,244-byte module and that the acceptance suite passed 46/46 with exit 0. The underlying WAT/WASM/Python/JSON/log files have not yet been attached to this repository or independently rerun here, so this remains a report-claimed result pending artifact reproduction.

R9 and R9.1 remain historical failed candidates: R9 reportedly failed module validation; R9.1 reportedly failed WAT parsing. R10 supersedes them as the active module candidate. R10's scope is still module-level and 4-byte scalar access. Width-aware/bulk/SIMD/x87 accessors, pcrecomp lifted-code routing, Nagori host integration, engine-manifest generation and gameplay have not been demonstrated.

The objective is to provide a software-checked guest-memory backend for the Sims 2 Legacy-derived WASM engine, then route every lifted guest-memory operation through that backend before integrating the engine with Nagori.

## Milestone ledger

| Milestone | Current status | Evidence / limitation |
|---|---|---|
| R7.1 minimal WASM memory smoke test | **REPORTED PASS** | Reported in the project handoff; original test artifacts were not included in this repository update. |
| R9 WAT parse / binary encoding | **REPORTED PASS** | Earlier R9 handoff says `wasmtime.wat2wasm()` produced bytes. |
| R9 WASM module validation | **FAIL** | Earlier error: `type mismatch: expected i32 but nothing on stack`, attributed to `write_guest_memory` declaring `(result i32)` while ending in `i32.store`. |
| R9 module instantiation | **NOT REACHED** | Validation had not passed. |
| R9 allocator / free / region / protection semantics | **INCOMPLETE** | Original contract not fully represented or tested. |
| R9.1 WAT parsing / translation | **FAIL — REPORTED** | Newer LFM report says `expected an instruction` at line 11, column 28. |
| R9.1 WASM binary generation | **NOT GENERATED** | Worker explicitly reports no valid `guest_memory_r9_1.wasm`. A placeholder, if present, is not a generated or validated module. |
| R9.1 module validation / instantiation | **NOT REACHED** | Historical R9.1 candidate did not get past the reported WAT parsing/translation failure. |
| R10 WAT/WASM generation, validation and instantiation | **REPORTED PASS** | Supplied report states Wasmtime 51.0.0 executed the 1,244-byte R10 module; source and raw logs are not yet in this repository. |
| R10 acceptance suite | **REPORTED PASS — 46/46** | WAT, normalized supplied Python harness, text log and JSON are archived; independent reproduction pending. |
| Width-aware and bulk/SIMD/x87 guest access | **NOT IMPLEMENTED** | R10 report covers only 4-byte scalar checked access. |
| pcrecomp and Nagori integration | **NOT VERIFIED** | R10 is not connected to the lifted game corpus or Nagori host. |
| Gemini Carbon independent review | **PENDING** | The review packet is prepared material, not a completed independent review. |
| Gate 3A closure | **OPEN** | Requires reproducible validation, instantiation and functional memory tests, plus an API completeness assessment. |

## R9: first demonstrated defect

The earlier R9 handoff reported:

```
type mismatch: expected i32 but nothing on stack
```

The reported cause was a return-type mismatch in `write_guest_memory`:

- The function declared `(result i32)`.
- Its final `i32.store` consumes the address and value and does not leave an integer result.
- The function therefore did not satisfy its declared result type.

The R9.1 assignment correctly required checking the original API contract before changing the function:

- If the original operation is void, remove the incorrect result declaration.
- If it returns a status, implement a meaningful status based on actual operation success or failure.
- Do not insert an arbitrary constant solely to satisfy the validator.

This explains the **reported R9 validation error**. It does not explain the later R9.1 parser error, which is a separate failure on a later experimental file.

## R9.1: latest local-worker report

The local LFM worker reported the following output location:

`E:\Astra_Qwythos_Handoff_2026-10-02\`

Reported artifacts:

| Artifact | Reported state |
|---|---|
| `guest_memory_r9_1.wat` | Experimental WAT, 487 bytes |
| `guest_memory_r9_1.diff` | Draft diff against original |
| `guest_memory_r9_1.wasm` | **Not generated as a valid binary** |
| `r9_parse.log` | Present locally |
| `r9_execution.log` | Present locally |
| `guest_memory_inventory.json` | Present locally |
| `GATE3A_R9_REPORT.md` | Present locally |
| `GEMINI_R9_REVIEW_PACKET.md` | Present locally |

Reported SHA-256 of `guest_memory_r9_1.wat`:

`7dd0b974809e9f243a80efc165f74b9666bdffff8f5e27e1e3b7d96a5470e6a0`

Reported R9.1 error:

```
expected an instruction at line 11:28
```

The worker says it removed `(result i32)` from `write_guest_memory` and changed the body to use `(i32.store $guest-memory $value)`, but the same parse/translation error persisted. The complete WAT source and corresponding logs must be inspected before identifying the actual offending token or syntax rule.

### Important discrepancy to resolve

The worker attributes the parser error to a supposed comma-separated expression/body-list quirk. This explanation is **UNVERIFIED** and must not be treated as the WAT grammar or accepted as the root cause without a minimal reproducer using the actual Wasmtime parser/version.

There are two distinct reported failure stages:

1. **R9:** WAT encoding reportedly succeeded; module validation failed with a type mismatch.
2. **R9.1:** the revised WAT reportedly fails parsing/translation with `expected an instruction`; a valid WASM binary was not generated.

Do not merge these errors into one diagnosis or claim that the R9.1 return-type edit fixed the module.

The worker also reports an expected hash for `guest_memory_r9.wat` of:

`A54FCDAECDA057EC5406819C3B72FF8B8FB2443706C480A89495A3119F38BBEF`

This value and its exact baseline-file association have not been independently verified. Preserve the original and experimental files separately and calculate hashes from the actual files before using this as a provenance check.

## Intended memory model and unresolved API contract

The worker describes the R9 candidate as aiming for a flat 65,536-page (4 GiB) guest-memory window and reports that the following primitives/functions are represented in the experimental WAT:

- `memory.size`, `memory.grow`
- `i32.load`, `i32.store`, `local.get`
- `pages`, `grow_one`
- `read_guest_memory`, `write_guest_memory`
- `alloc_guest_memory`

This is an inventory of reported code, **not evidence that the 4 GiB model or these operations work**. In particular, a memory32 design with a 65,536-page ceiling does not establish that the runtime can reserve, grow to, or practically use that amount of memory.

The intended Legacy guest-memory operations still need an explicit function-by-function contract and implementation:

| Original operation | Current R9/R9.1 finding | Required proof |
|---|---|---|
| Guest-VA translation | Intended, not demonstrated | Correct mapping from 32-bit guest VA to linear-memory offset, including base/range validation. |
| Region allocation | Incomplete / placeholder reported | Requested byte size, page rounding, overflow-safe arithmetic, actual growth, allocation failure handling and overlap rejection. |
| Region release | Unresolved | Valid metadata-based free/reuse strategy; do not attempt to shrink WebAssembly memory using a negative `memory.grow`. |
| Read | Reported incomplete in prior review | Explicit address parameter, correct load, return type and bounds checks. |
| Write | R9 return mismatch; R9.1 parser failure reported | Correct API return contract, address/value stack operands, bounds checks and a verified write/read round trip. |
| Read-only protection | Unresolved | Define whether this is logical metadata only or actual enforcement. Do not claim native `mprotect` equivalence. |
| Writable protection | Unresolved | Define metadata transitions and test every affected access path. |
| Region tracking | Incomplete / unresolved | Track base, length, allocation state and protection; reject overlaps and invalid ranges. |
| Bounds checking | Incomplete / unresolved | Check full access width and prevent integer overflow, including accesses crossing region boundaries. |
| Repeated allocation / reuse | Not demonstrated | Allocate, free, reallocate and prove allocator metadata remains consistent. |

### WebAssembly semantic constraints

- `memory.grow` grows linear memory; it does not provide a corresponding shrink operation.
- A zero-page growth request does not allocate additional pages.
- Successful growth returns the previous page count; failure is reported as `-1` by the instruction.
- Logical protection metadata is not automatically hardware-enforced read-only/no-access protection for individual guest regions.

The implementation must make these differences explicit rather than pretending WebAssembly linear memory is equivalent to native virtual memory.

## Required R9.1 recovery and validation sequence

The local worker's next task remains R9.1: recover an actual valid module without inventing functionality or overwriting evidence.

1. Preserve and hash the original `guest_memory.wat`, R9 reconstruction and all previous logs.
2. Inspect the complete `guest_memory_r9_1.wat` with line numbers and identify the exact token at line 11, column 28.
3. Reproduce the failure with the installed Wasmtime 51.0.0 environment and capture the exact parser/encoder diagnostic.
4. Correct only demonstrated syntax/type defects in a new experimental copy.
5. Run `wasmtime.wat2wasm()`; write a binary only if conversion succeeds.
6. Verify WASM magic, byte length and SHA-256.
7. Run `wasmtime.Module(engine, wasm_bytes)` separately to test module validation.
8. If validation passes, instantiate with a real Store and Instance; enumerate imports/exports and record traps.
9. Execute the minimal tests and only then assess API completeness.

### Required R9.1 deliverables

- `guest_memory_r9_1.wat`
- `guest_memory_r9_1.wasm` — only if genuinely generated
- `guest_memory_r9_1.diff`
- `r9_1_validation.log`
- `r9_1_execution.log`
- `r9_1_function_mapping.json`
- `GATE3A_R9_1_REPORT.md`
- `GEMINI_R9_1_REVIEW_PACKET.md`

The local reports currently use some earlier names (`r9_parse.log`, `r9_execution.log`, `GATE3A_R9_REPORT.md`, `GEMINI_R9_REVIEW_PACKET.md`). Preserve those files; do not silently rename or overwrite prior evidence.

## Gate 3A acceptance and integration gates

The R10 report claims that the **module-level** acceptance suite passed 46/46. These are the remaining evidence and correctness gates; they are separate from the historical R9.1 parser gate.

- [ ] Preserve the exact R10 WAT source in Git and record its source hash/provenance. **Source now archived** at `nagori/wasm/guest_memory_r10.wat`.
- [ ] Obtain the matching `r10_acceptance.py`, `r10_acceptance.log`, `r10_acceptance.json` and `guest_memory_r10.wasm`; verify the WAT→WASM source/binary identity.
- [ ] Re-run Wasmtime 51.0.0 WAT translation, module validation, instantiation and all 46 checks from the archived source.
- [ ] Verify that the test suite contains no tautological assertions or untested expectation paths.
- [ ] Define and test free/reallocate data semantics. Current source clears metadata but leaves old guest bytes intact.
- [ ] Keep raw `read0/write0` exports out of lifted/game access paths; test that checked APIs trap on every NOACCESS/READONLY case.
- [ ] Decide whether cross-region scalar access is permitted when adjacent pages are both committed; current `$check` enforces page flags, not region-table boundaries or requested byte-size boundaries.
- [ ] Define the concurrency model and add synchronization/race tests if simultaneous host calls or shared-memory execution are supported.
- [ ] Verify multi-memory support and all required memory/export semantics in the actual Nagori runtime, not only Wasmtime on Windows.
- [ ] Implement and test checked 8/16/32/64-bit scalar accessors, plus bulk/string copy/fill operations, SIMD (16-byte) and x87 (including 80-bit) access paths.
- [ ] Route every pcrecomp/liftlib emitter family and special path through checked helpers; scan generated C to prove there are no raw guest-memory bypasses.
- [ ] Benchmark representative lifted functions; document checked-access overhead and peak memory behavior, including region exhaustion.
- [ ] Complete the Legacy-derived WASM engine, verify the Nagori host contract and only then create `engine-manifest.json` and enable ZIP packaging.
- [ ] Independent Gemini Carbon source/binary/test review completed and discrepancies reconciled.

A 46/46 module test does not establish full lifted-instruction coverage, target-runtime compatibility, performance or gameplay.

## Gemini Carbon review boundary

The prior `GEMINI_R9_REVIEW_PACKET.md` is a review packet, not evidence that Gemini reviewed or approved the R10 implementation.

The independent R10 review should receive:

- Original malformed WAT and its verified hash, clearly labelled as historical source rather than an implementation baseline.
- Archived `nagori/wasm/guest_memory_r10.wat`.
- Matching `guest_memory_r10.wasm`, SHA-256 and Wasmtime version.
- `r10_acceptance.py`, raw log and JSON result.
- Function/export mapping and the R10 report.
- The source-level caveats recorded in `GATE3A_R10_REPORT_2026-12-10.md`, especially stale data on reuse, raw unchecked exports, region-boundary semantics, concurrency and Nagori multi-memory compatibility.

Gemini's review must independently distinguish WAT parsing, binary validation, instantiation, acceptance-test behavior, memory-contract correctness, lifter coverage and actual Nagori integration.

## R10 — current active module candidate (report dated 10 December 2026)

**Verdict:** Wasmtime report says 46/46 PASS; an independent Node.js 22.16.0 replay also passed 46/46. Gate 3A's memory prototype has reproducible standalone evidence. Integration with the actual Nagori PC-port path and the full lifted Sims 2 engine remain OPEN.

R10 is a **new module reconstructed from the documented contract**. It is not a continuation of syntax patching against the original `guest_memory.wat`. The source review says the 40,485-byte original is malformed/non-WAT and does not contain a recoverable implementation; preserve it as historical evidence rather than treating it as code to keep repairing.

### R10 artifacts and integrity

Archived in Git:
- [WAT source](../nagori/wasm/guest_memory_r10.wat)
- [WASM binary](../nagori/wasm/guest_memory_r10.wasm)
- [Wasmtime acceptance harness](../nagori/wasm/r10_acceptance.py)
- [Wasmtime acceptance transcript](../nagori/wasm/r10_acceptance.log)
- [Structured Wasmtime result](../nagori/wasm/r10_acceptance.json)
- [Node.js replay harness](../nagori/wasm/r10_node_replay.cjs)
- [Node.js replay log](../nagori/wasm/r10_node_replay.log)

Integrity metadata:
- WAT SHA-256: `bdf42550b8a0c776143feeed8384772506c37b5cf0da8c9822e6459a1bcaa4fb` (verified against the Git WAT bytes including final newline).
- WASM: 1,244 bytes; SHA-256 `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef`.
- Export count: 18; imports: 0.
- Reported Wasmtime 51.0.0: 46 PASS / 0 FAIL.
- Independently executed Node.js v22.16.0 replay: 46 PASS / 0 FAIL; `R10_NODE_REPLAY_PASS`.

The Node replay is an actual binary validation/instantiation and test run, but it is not a test inside Nagori or iOS WebKit. The Wasmtime test's version field is hard-coded by the supplied Python harness; its version is not auto-detected by that script.

### R10 architecture

Three-memory design: 4 GiB maximum guest window, 1 MiB protection metadata (one byte per 4 KiB guest page), and a 64 KiB region table with 4,096 fixed 1 MiB region slots. Software protection is enforced only by calls through the checked exports. The current accessors check 4-byte scalar accesses only.

### Source-level and harness caveats

- `free_guest_memory` clears metadata but does not clear old bytes, so a reused region can expose prior contents.
- Raw smoke helpers `read0/write0` bypass page protection and must not be used by lifted code.
- `check_address` is constant true for every i32 bit pattern and does not test commitment.
- Access checks enforce page metadata, not region-table/requested-size boundaries.
- There is no synchronization.
- The test named `rw.cross_region_access` accesses the start of region 1; it does not straddle the 1 MiB boundary.
- The acceptance suite does not test zero-on-reallocation semantics.

### Nagori 4.9.4 PC-port pathway — corrected finding

The target app version is **Nagori 4.9.4** (user-confirmed); the App Store version history lists 4.9.4 on 2 December 2026.

The official Nagori games catalogue includes PC game entries for **Serious Sam: The First/Second Encounter** and **Unreal Tournament 2004**. Their individual guides state that Nagori runs game-specific builds made for Nagori, delivered as a single file that must not be unpacked; the ordinary Windows installation does not run. The Serious Sam page says the game uses Croteam's open-source Serious Engine rebuilt specifically for Nagori. The pages advertise no jailbreak, sideloading or JIT requirement. Nagori Support also links a dedicated PC-games community.

Sources:
- [Nagori PC game catalogue](https://nagori.games/games/)
- [Serious Sam PC-port guide](https://nagori.games/games/serious-sam/)
- [Unreal Tournament 2004 PC-port guide](https://nagori.games/games/unreal-tournament-2004/)
- [Nagori Support / PC games community](https://nagori.games/support/)
- [App Store listing and version history](https://apps.apple.com/es/app/nagori-emulador-de-ps1-y-gba/id6790321094)

**What is not public:** the single-file format, extension/magic, container layout, launch ABI, engine API, and whether third-party developers can produce compatible builds. The general Add Games guide covers PS1/GBA/GameCube formats and Add Anyway for unknown files, but is not a PC-port SDK specification.

This means the former generic HTML/JS/WASM ZIP probe is no longer the best next test. Do not assume Nagori hosts arbitrary web bundles, and do not mark the experimental `nagori_host.status` verified. First obtain and inspect a known-good Nagori PC-port single file; then determine how to build a minimal compatible port.

Full details: [Nagori 4.9.4 PC-port compatibility gate](NAGORI_4_9_4_RUNTIME_GATE.md).

### Remaining work

- Obtain a known-good, legally distributed Nagori PC-port single-file artifact and inspect filename, extension, size, SHA-256, magic bytes, strings, sections and container structure.
- Establish the actual import, library classification, storage path and launch behavior in Nagori 4.9.4.
- Discover the PC-port build process/SDK/host ABI through artifact analysis and, if necessary, Nagori's PC-games support channel.
- Build a minimal non-game proof using the confirmed port interface before integrating Sims 2.
- Decide whether/how R10's WebAssembly memory module participates only after the real host/runtime format is understood.
- Implement missing checked 8/16/32/64-bit accessors, bulk/string operations, SIMD and x87 paths, then route every pcrecomp/liftlib memory-emission family and special path through the verified helpers.
- Resolve free/reallocate data semantics, define cross-region semantics and concurrency, benchmark representative lifted functions and test region exhaustion.
- Preserve user-supplied game data separation where the discovered port format supports it; do not commit copyrighted Sims 2 game data/executables to the public repository.
- Build the full Legacy-derived engine, produce a Nagori-compatible single-file artifact and verify actual gameplay only after the host interface is proven.

## Historical decision at the R9.1 stage (superseded by R10)

At the time of the R9.1 report, the next task was to recover a parseable R9.1 module. That instruction is now **superseded by R10**. Do not continue R9.1 parser repair as the active path unless later artifact review establishes a reason to return to it.


---

## Consolidated R7.1 → R9 → R9.1 evidence correction (11 December 2026)

This section adds details from the user's consolidated Nagori-only handoff. It does not upgrade any reported result to independently verified evidence.

### R7.1 — exact scope of the PASS

The reported `r7_1_smoke.py` run exited with code 0, printed `R7_1_SMOKE_PASS`, and had empty stderr. Reported checks:

- Out-of-bounds read traps before memory growth.
- Initial memory pages = 0.
- `memory.grow 1` returns previous page count = 0.
- Current pages = 1.
- Write/read round trip returns 12345.
- Linear memory size = 65,536 bytes.

Reported artifacts:
- `r7_1_smoke.py`: 1,350 bytes; SHA-256 `4793F2897996C475408FFCD7D13B0B402E7B27825F0274380BF2D2CAFA9682ED`.
- `guest_memory_r7_1.wat`: 41,731 bytes; SHA-256 `BB11E20DFE735F1D90C772F64927D3799E7D1A51A4DABAD2427DBF6162DF09F4`.
- Reported stdout: 418 bytes; stderr: 0 bytes.

**Interpretation:** R7.1 proves only a minimal WebAssembly memory smoke test. It does not prove that the original Legacy guest-memory API, allocator, region model, address translation or protection semantics have been reconstructed.

The R7.1 handoff says the WAT identifier repair changed `guest-memory` to `$guest-memory`. It also reports that parsing the large WAT initially failed because of an invalid newline inside a string / parenthesized expression near EOF (reported line 39248), with an additional EOF/module-field diagnostic. A preprocessing step to remove embedded newlines/collapse whitespace was reported as necessary. The smoke-test PASS must not be treated as proof that the original large WAT parsed or validated.

### R9 — source reconstruction findings and unresolved provenance

The consolidated handoff reports an original/baseline WAT of 40,485 bytes with SHA-256:

`A54FCDAECDA057EC5406819C3B72FF8B8FB2443706C480A89495A3119F38BBEF`

It also reports a reconstructed WAT of 41,731 bytes, but does not unambiguously map every filename to every hash. One section labels `guest_memory.r9.wat` as the original 40,485-byte file; another describes `guest_memory_r9.wat` as the reconstruction. Treat this filename association as **AMBIGUOUS** until the actual files are inspected and hashed. Do not assign the baseline hash to a reconstructed candidate by assumption.

Reported source defects identified during R9 reconstruction include:

- Invalid/unterminated export string near line 11.
- Newline embedded inside a string or parenthesized expression near EOF (reported line 39248).
- Invalid unquoted/hyphenated memory identifier `guest-memory`, requiring a valid named identifier such as `$guest-memory`.
- Missing closing parenthesis in `write_guest_memory`.
- `free_guest_memory` attempting negative `memory.grow`, which cannot shrink WebAssembly linear memory.
- Referenced but absent/unresolved functions: `set-readonly`, `set-writable`, `memory.address`, and `memory.region`.

The earlier R9 handoff reports that `wasmtime.wat2wasm()` produced bytes after preprocessing, but `wasmtime.Module(engine, wasm_obj)` failed with `type mismatch: expected i32 but nothing on stack` at offset 129 in `write_guest_memory`. Therefore the evidence stages remain distinct: WAT translation reportedly succeeded; module validation failed; instantiation was not reached. No valid R9 WASM artifact is established by that report.

The R9 report also contains broad claims that behavior was preserved (translation, region tracking, allocation/release, protection and access validation) while separately listing missing functions and absent overflow checks. Those broad preservation claims are internally inconsistent with the reported defects and are **not accepted as verified**.

### R9.1 — candidate identity and workspace mismatch

The assigned primary worker destination was:

`C:\\ts2-nagori-wasm-probe\\gate3a`

A later local-worker report instead identifies:

`E:\\Astra_Qwythos_Handoff_2026-10-02\\`

The report does not establish that these are the same workspace or that the 487-byte R9.1 candidate was built from the full 40,485-byte baseline / 41,731-byte reconstruction. Preserve this as a provenance gap. The reported 487-byte candidate and its SHA-256 `7dd0b974809e9f243a80efc165f74b9666bdffff8f5e27e1e3b7d96a5470e6a0` identify only that small experimental file; they do not identify or validate the full reconstructed module.

The worker's attempted change removing `(result i32)` from `write_guest_memory` did not resolve the reported R9.1 parser error at line 11, column 28. The R9 type-validation error and R9.1 parse/translation error are separate failures on different reported candidates. The claim that WAT bodies require comma-separated expressions is unverified and should not be used as a diagnosis.

### Corrected stage ledger

| Stage | R7.1 | R9 | R9.1 |
|---|---|---|---|
| Minimal smoke behavior | **REPORTED PASS** | Not the R9 acceptance test | Not demonstrated |
| WAT parse / translation | Small smoke WAT reportedly worked; large source initially had syntax/format problems | **REPORTED PASS after preprocessing** | **REPORTED FAIL** at line 11:28 |
| WASM module validation | Minimal smoke execution reported; not proof of full reconstructed module | **FAIL** — stack type mismatch | **NOT REACHED** |
| Module instantiation | Minimal smoke test reportedly executed | **NOT REACHED** | **NOT REACHED** |
| Original guest-memory API completeness | Not tested | Incomplete / internally inconsistent claims | Not demonstrated |
| Gate 3A | Not applicable as a standalone smoke test | Open | Open |

### Required audit discipline

- Keep the original WAT, reconstructed R9 WAT, R9.1 experimental WAT, diffs and logs as separate immutable evidence artifacts.
- Record full absolute path, byte length and SHA-256 for each file. Resolve the C: versus E: workspace discrepancy before claiming lineage.
- Do not treat successful `wat2wasm` conversion as module validation.
- Do not treat module validation as instantiation, and do not treat instantiation as API correctness.
- Determine the actual original function signatures and semantics before changing return types or adding behavior.
- Implement allocator page rounding, overflow-safe arithmetic, actual nonzero growth and allocation-failure handling; implement free/reuse through metadata rather than negative growth.
- Treat protection as logical metadata unless all guest access paths demonstrably enforce it.
- No full Legacy engine integration or Nagori gameplay claim is justified until the guest-memory module and its contract pass the staged tests.

## Scope

This document tracks the Sims 2 Legacy → Nagori WebAssembly workstream: R7.1 smoke test, R9/R9.1 historical attempts, R10 guest-memory backend, subsequent lifted-code accessors, and Nagori integration.


### Acceptance-harness audit

The archived [`r10_acceptance.py`](../nagori/wasm/r10_acceptance.py) is a normalized, runnable transcription of the supplied script. It matches the 46 result cases in the JSON/log and reads the exact WAT path `C:\\ts2-nagori-wasm-probe\\gate3a\\guest_memory_r10.wat`.

Source-review qualifications:
- Its JSON field `wasmtime: "51.0.0"` is hard-coded, not detected or asserted from the installed Python package.
- The test called `rw.cross_region_access` performs a 4-byte operation at the start of region 1 (1 MiB); it does not actually straddle a 1 MiB region boundary.
- No test checks whether free/reallocate clears old bytes.
- `check_address` tests the documented constant-true u32-window interpretation, not commitment.
- Unexpected exceptions other than `wasmtime.Trap` abort the script rather than generating a named FAIL record.

The harness writes the WASM before module validation, so its output file can exist even if validation/instantiation later fails. The archived JSON/log records a successful reported run, but future reproduction must preserve full stdout/stderr and exit code.
