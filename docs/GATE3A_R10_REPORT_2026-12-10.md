# Gate 3A R10 — Guest Memory WASM Backend Report

**Report date:** 10 December 2026  
**Recorded in Git:** 11 December 2026  
**Reported author:** QwenWork (continuing opencode's Gate 3A workstream)  
**Reported workspace:** `C:\\ts2-nagori-wasm-probe\\gate3a`  
**Reported verdict:** `GATE3A_R10_PASS` — 46/46 checks, exit code 0  
**Implementation runtime:** Wasmtime 51.0.0 on Windows x64

> **Evidence status:** This document records the R10 report supplied in the project conversation. The WAT, WASM, Python test, JSON result and raw log were not attached to this Git update and have not been independently re-executed here. The 46/46 verdict and all artifact hashes are therefore **REPORT-CLAIMED**, not independently reproduced. Do not present this documentation commit as a test run.

## 1. Executive result

R10 is a new guest-memory module reconstructed from the documented contract, rather than another syntax repair of the original malformed `guest_memory.wat`.

The report states:

- `guest_memory_r10.wat` implements 18 exports.
- The compiled `guest_memory_r10.wasm` is 1,244 bytes.
- Wasmtime 51.0.0 successfully translated, validated, instantiated and executed the module through the Python API sequence.
- `r10_acceptance.py` completed 46 checks: 46 PASS, 0 FAIL, process exit 0.
- The test report emitted `GATE3A_R10_PASS`.

**Current decision:** accept R10 as the reported module-level Gate 3A candidate and move the engineering focus to width-aware accessors and lifter integration. Do not claim that the complete Legacy engine runs in Nagori, a browser or iOS; those integrations are not part of this test.

## 2. Findings from the preceding work

### 2.1 Original WAT is not a recoverable implementation

The read-only review reports that the 40,485-byte original `guest_memory.wat` is not valid WAT. Reported SHA-256:

`a54fcdaecda057ec5406819c3b72ff8b8fb2443706c480a89495a3119f38bbef`

The review identifies non-WAT or hallucinated constructs including:

- `(memory guest-memory 0 65536)` with an invalid third argument.
- Export strings containing whole function signatures.
- `(do ...)`, `(seti ...)`, and `(while (<= i j) (j = j + 1))`.
- Hundreds of declarations resembling `(local (i32) *pN (mem))`.

The report's conclusion is that the original file contains an intended contract in its header comments/export names, but not a usable implementation to repair. Earlier R7/R7.1/R8/R9/R9.1 attempts did not produce a valid full module. This revises the earlier working assumption that R9 was simply repairing a mostly valid original WAT.

### 2.2 R7.1 smoke test

The small `r7_1_smoke.py` module reportedly passed 6/6 checks. It established that the Wasmtime Python API works in this environment and that the expected sequence is:

```python
wasmtime.wat2wasm(...)
wasmtime.Module(engine, wasm_bytes)
wasmtime.Store(engine)
wasmtime.Instance(store, module, [])
instance.exports(store)
```

This was a runtime/API smoke test, not an implementation of the Legacy guest-memory contract.

### 2.3 Nagori ZIP builder boundary

The report states that `tools/nagori_zip_builder.py` passed 6/6 tests and `--inspect-game` against `D:\\The-Sims-2-apkvision` returned VALID because both pinned hashes matched.

Packaging remains intentionally blocked until a Legacy-PE-derived WASM game engine and a verified Nagori host contract are available through `engine-manifest.json`. The preceding compatibility audit is reported as verdict C: **NEW GAME ENGINE REQUIRED**. A valid guest-memory module alone is not the game engine and must not be used to bypass this packaging guard.

## 3. R10 architecture

R10 is reported as a three-memory design:

| Memory | Reported configuration | Purpose |
|---|---|---|
| `$guest` | Initial 0, maximum 65,536 pages (4 GiB); exported as `memory` | Guest linear-memory window |
| `$meta` | 16 pages (1 MiB) | One protection byte for each 4 KiB guest page |
| `$regions` | 1 page | 4,096 region records × 16 bytes |

Protection byte values:

| Value | Meaning |
|---:|---|
| 0 | NOACCESS |
| 1 | READONLY |
| 2 | READWRITE |

Protection is implemented in software by the checked module API; it does not depend on host `mprotect`. The report's intended benefit is that 4 KiB guest-page permissions can be isolated even where the host page size is 16 KiB. This property applies only to operations that actually pass through the checked accessors.

### Reported exported operations and semantics

- `alloc_guest_memory(size)`: returns a region index or -1; rounds commit size to 4 KiB pages, commits READWRITE metadata and grows the guest window only to the committed end.
- `free_guest_memory(idx)`: returns 0/-1 and logically decommits page metadata. It does not shrink WebAssembly linear memory.
- `read_guest_memory` / `write_guest_memory`: checked 4-byte scalar access; traps on unsigned-address overflow, NOACCESS, or a write to READONLY memory. Reads from READONLY pages are allowed.
- `set_readonly(va)` / `set_writable(va)`: change protection at 4 KiB granularity and refuse uncommitted pages.
- `check_address`, `check_region`, `page_flag`, `region_state`, `region_size`: reported validation/metadata helpers.
- `pages`, `grow_one`, `write0`, `read0`: retained as raw smoke-compatibility helpers.

**Important access-control caveat:** the raw smoke helpers are not checked guest-memory accessors. They must remain limited to smoke/diagnostic use and must not become paths used by lifted game code. All engine memory operations must be routed through the checked width-aware interface before claiming protection enforcement for the game.

### WebAssembly memory semantics

- A 65,536-page memory32 maximum represents a 4 GiB address window; it does not mean all 4 GiB is physically committed at startup.
- `memory.grow` grows the linear-memory window; it is not the same as committing a guest page in the software metadata.
- WebAssembly linear memory does not shrink. `free_guest_memory` therefore uses metadata decommit/reuse and must not attempt negative `memory.grow`.
- Software protection is meaningful only when every relevant read/write path enforces the metadata rules.

## 4. Reported acceptance evidence — 46/46

Raw test summary reported:

```
wasm bytes: 1244
sha256: a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef
wasmtime 51.0.0
TOTAL: 46  PASS: 46  FAIL: 0
GATE3A_R10_PASS (exit 0)
```

Reported coverage:

| Category | Reported checks / behavior |
|---|---|
| Valid read/write | `rw.valid_write_read` |
| Unaligned access | `rw.unaligned_write_read`, address 1 |
| Page crossing | `rw.cross_page_write_read`, address 4094 spans two 4 KiB pages |
| Region crossing | `rw.cross_region_access`, 1 MiB boundary |
| Out-of-range | Read/write at uncommitted high VA `0x7FFFFFF0` trap |
| 32-bit overflow | Read/write at `0xFFFFFFFE` with width 4 trap rather than wrapping |
| Allocation/release | Zero/oversize rejection, double-free, invalid index, region reuse |
| Read-only | READONLY page permits read (reported value `0xBEEFFE`) and traps write |
| Writable | READWRITE transition permits write; uncommitted page refuses protection transition |
| Address validation | `check_address` / `check_region` boundary cases: 0, 4095, 4096 and -1 |
| Repeated lifecycle | 100 allocate → write → read → free cycles; region index reused consistently |
| Neighbor isolation | Page 0 READONLY while page 1 remains writable |
| Reserve versus commit | Growing linear memory alone does not grant guest-page access |

The report says two test-suite defects were corrected before the final 46/46 rerun: an initial tautological assertion containing `or True`, and an incorrectly calculated expected value (the reported correct value after overlapping writes is `0xBEEFFE`, not `0xBEEF`). The report says no module change was required for those corrections.

## 5. Artifact manifest

| Artifact | Reported detail |
|---|---|
| `guest_memory_r10.wat` | WAT source; hash is referenced in `r10_acceptance.json` as `wat_sha256`, but the value was not included in the supplied summary |
| `guest_memory_r10.wasm` | 1,244 bytes; SHA-256 `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef` |
| `r10_acceptance.py` | Acceptance test source |
| `r10_acceptance.log` | Raw execution log |
| `r10_acceptance.json` | Structured result; reportedly includes `wat_sha256` |

The report states that all pre-existing Gate 3A files were left untouched and the original WAT hash remained `a54fcdaecda057ec5406819c3b943a6a8ed82413b` (case-insensitive SHA-256 notation).

**Repository handling:** these source/binary/test files were not supplied as attachments in this update and have not been copied into the public repository by this commit. This report records their claimed state without inventing their contents or hashes.

## 6. Explicit scope limits

R10 is described as a **module-level prototype tested under Wasmtime 51.0.0 on Windows x64**. It is not:

- integrated with the pcrecomp-lifted Sims 2 C corpus;
- connected to a browser or Nagori runtime;
- built or executed on iOS;
- linked into a complete Legacy game engine;
- a gameplay demonstration.

Only 4-byte scalar checked accesses are reported as implemented. The following access families remain for the lifted game:

- 8-, 16-, 32- and 64-bit scalar read/write accessors;
- bulk copy/fill and string operations, including REP MOVS/STOS;
- 16-byte SIMD loads/stores;
- x87 80-bit and other floating-point memory forms;
- any remaining special emitter paths identified by the lifter audit.

Additional limitations:

- Region exhaustion across all 4,096 region entries was not tested because it could grow the guest window to 4 GiB and create multi-gigabyte memory pressure.
- Performance has not been measured; metadata-check overhead must be benchmarked on representative lifted functions.
- Free does not return address space or reduce linear-memory size; it decommits through metadata and depends on the host/allocator contract.
- The raw smoke helpers are not protected by the checked API and must not be exposed to untrusted or lifted code paths.

## 7. Next gates

1. Implement width-aware checked accessors: `read/write_guest_memory8/16/32/64`, bulk copy/fill helpers, and the SIMD/x87 paths.
2. Route the pcrecomp lifter's `_fmt_read/_fmt_write` and all inventoried special paths through those accessors. Re-audit generated code to ensure no direct access path bypasses checks.
3. Benchmark representative lifted functions (checked versus plain) and record overhead before accepting the design for the complete game corpus.
4. Generate the private lifted C corpus from the locally owned `Sims2EP9.exe` and `ijl15.dll` inputs under the pinned source/configuration. Keep game-derived code and original binaries out of the public repository.
5. Produce an `engine-manifest.json` only after a real Legacy-derived WASM engine and the Nagori host contract are implemented and verified. Keep the ZIP builder's packaging refusal in place until then.

## 8. Current gate interpretation

- **R10 module-level Gate 3A acceptance:** PASS as reported by the supplied 46/46 test report; independent reproduction is pending artifact access.
- **Checked-memory coverage for the full lifted instruction set:** NOT YET PASSING / NOT IMPLEMENTED.
- **pcrecomp integration:** NOT YET VERIFIED.
- **Nagori host integration and engine manifest:** NOT YET VERIFIED.
- **End-to-end game boot/gameplay on Nagori or iOS:** NOT DEMONSTRATED.

R10 replaces R9/R9.1 as the active guest-memory module candidate. R9 and R9.1 remain historical failed candidates and should be preserved as evidence, not repaired further unless a new finding requires it.


---

## 9. Source file now archived and static source review

The complete WAT source was subsequently supplied in the project conversation and added to the public repository without logic changes:

- Source: [`nagori/wasm/guest_memory_r10.wat`](../nagori/wasm/guest_memory_r10.wat)
- Git blob SHA-1: `fa9a49d39c96c1e8e28318313b76eae5ee22af6a`
- The source includes the original R10 header comments and module body.
- This Git archival action did not run Wasmtime or regenerate the binary.

### Code-level observations

These observations are from reading the supplied WAT source, not from an execution test:

1. **Checked access width is 4 bytes only.** `read_guest_memory` and `write_guest_memory` call `$check` with length 4, then perform one `i32.load` / `i32.store`. Their range check walks every 4 KiB metadata page touched by the 4-byte access, so unaligned/cross-page scalar 32-bit access is represented in the implementation. There are no 8/16/64-bit, bulk, SIMD or x87 accessors yet.

2. **Raw smoke exports bypass protection.** `read0` and `write0` directly load/store `$guest` without consulting `$meta`. They are explicitly labelled smoke-compatible/raw in the source. They must stay test-only and must never be selected by generated game code or exposed as a guest memory safety API.

3. **Free/reallocate retains old bytes.** `free_guest_memory` clears page flags and region metadata, but does not zero the corresponding bytes in `$guest`. Reallocating the same region sets the metadata back to READWRITE without clearing the old data. Therefore a read after reallocation can observe the previous allocation's bytes. This is a concrete semantic/security gap if the intended contract includes zero-on-commit/decommit behavior (as opposed to protection-only logical decommit). Add a write → free → reallocate → read test and explicitly decide whether reallocation must zero the committed range.

4. **Protection is page-metadata enforcement, not host memory protection.** `$check` rejects NOACCESS pages and rejects writes unless the page flag is exactly 2. Reads accept both READONLY and READWRITE. This enforces 4 KiB permissions only for code paths that call the checked API. It does not prevent direct access through the exported `memory` object, the raw smoke exports, or other modules/host code with direct access to the guest memory.

5. **Region boundaries are not independently enforced by access.** The checked API validates page flags across the access span; it does not consult the region table or compare an access against the exact `size_bytes` of a region. Adjacent allocated regions can therefore be crossed by a scalar access if both involved pages are committed. This may be intended flat-address-space behavior, but it must be an explicit contract decision rather than assumed region isolation.

6. **`check_address` is intentionally trivial.** It always returns 1 because its comment defines every i32 bit pattern as a valid u32 address within a 4 GiB address window. It does not prove that the address is committed, in the current linear-memory size, or part of an allocated region. Callers must not treat it as a committed-memory/protection check.

7. **No synchronization is present.** Allocation/free, metadata updates, protection transitions and checked accesses are ordinary non-atomic operations. The module does not establish safe concurrent access or race-free protection changes. If the Legacy runtime can issue concurrent memory operations, a separate threading/locking design and tests are required. Until then, state the supported execution/concurrency model explicitly.

8. **Allocation layout is fixed-slot.** Each region index maps implicitly to base VA `idx * 1 MiB`; size is limited to 1 MiB and allocation returns the region index, not a byte pointer. The WAT does not export a base-address helper. Host/lifter code must share this mapping rule exactly.

9. **Multi-memory compatibility remains a runtime integration gate.** The report claims multi-memory works in Wasmtime 51.0.0. That does not establish that the JavaScript/WebAssembly engine actually used by Nagori supports this module's three-memory import/export model. Test the exact target runtime before integration.

10. **4 GiB is a configured maximum, not proof of full reservation/commit.** The guest memory is declared with initial 0 and maximum 65,536 64-KiB Wasm pages. Allocation grows it only as required. Region-exhaustion/full-4-GiB growth was explicitly not tested. Metadata makes sub-page permission decisions logically, but the source does not provide a native 4 KiB physical commit/decommit primitive.

### Static-review disposition

- The supplied source matches the documented 3-memory / 4 KiB metadata / fixed 1 MiB region design.
- The intended 4-byte overflow and per-page checks are visible in the WAT.
- The source review does **not** independently establish that the WAT parses, that the binary validates/instantiates, or that the reported 46 acceptance checks executed.
- R10 should remain the active candidate. Before routing lifted code through it, resolve zero-on-reallocation semantics, isolation/boundary expectations, unchecked export exposure, concurrency assumptions, and target-runtime multi-memory support.


---

## 10. R10 acceptance transcript archived

The acceptance transcript was subsequently supplied and archived verbatim at:

[`nagori/wasm/r10_acceptance.log`](../nagori/wasm/r10_acceptance.log)

The transcript identifies:

- WASM byte length: `1244`.
- WASM SHA-256: `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef`.
- Exports: 18 names — `alloc_guest_memory`, `check_address`, `check_region`, `free_guest_memory`, `grow_one`, `memory`, `meta`, `page_flag`, `pages`, `read0`, `read_guest_memory`, `region_size`, `region_state`, `regions`, `set_readonly`, `set_writable`, `write0`, `write_guest_memory`.
- Final result: `TOTAL: 46 PASS: 46 FAIL: 0`; terminal marker `GATE3A_R10_PASS`.

### What the transcript supports

The transcript enumerates 46 passing cases across smoke memory growth, allocator and free/reuse, checked scalar read/write, unaligned and cross-page access, cross-region access, uncommitted-address traps, 32-bit overflow traps, reserve-versus-commit, per-page protection, boundary helpers, 100 repeated allocation/write/read/free cycles, and metadata/region memory sizes.

The log's `prot.neighbor_page_unaffected` and `reserve.grow_does_not_commit` entries support the intended software-metadata model: protection is checked through the module's accessors, and merely growing the linear-memory window does not set a guest page to committed. They do **not** prove that direct access through exported `memory`, raw `read0/write0`, or host-side access is protected.

The log also demonstrates that the suite intentionally permits a checked scalar access crossing a region boundary when the relevant pages are committed (`rw.cross_region_access`). The contract should explicitly state whether region slots are bookkeeping/allocation units only or are expected to provide hard isolation.

### Evidence limitations

- The transcript is a text report supplied in conversation and archived in Git. It is not a new execution by this assistant.
- It does not include the full Python test source, JSON result, full exception/backtrace payloads, or the WASM binary itself. The trap entries show that a trap occurred but abbreviate the details after the backtrace prefix.
- The source-level issues in Section 9 remain. In particular, the transcript does not test that reallocated pages are zeroed; the implementation leaves old bytes intact. The 100-cycle stress case does not, from the transcript alone, prove absence of stale-data exposure.
- Some separator text in the supplied transcript contains the literal sequence `โ€` (an apparent encoding artifact). It was preserved rather than silently normalizing the supplied log.
- The supplied log's export list agrees with the 18 exports found in the archived WAT source. This is a useful consistency check, not proof that the binary was compiled from that exact source revision; the reported `wat_sha256` and matching build inputs are still needed.

**Updated evidence disposition:** R10 now has its WAT source and acceptance transcript archived. The 46/46 result is better documented, but independent reproduction still requires the exact `r10_acceptance.py`, `r10_acceptance.json`, binary and Wasmtime environment/build command. Do not describe the test as independently reproduced from Git yet.


## 11. Structured acceptance JSON archived and source hash reconciled

The supplied structured result has been archived at [`nagori/wasm/r10_acceptance.json`](../nagori/wasm/r10_acceptance.json).

Recorded fields:

- Schema: `gate3a-r10-acceptance-v1`
- WAT SHA-256: `bdf42550b8a0c776143feeed8384772506c37b5cf0da8c9822e6459a1bcaa4fb`
- WASM SHA-256: `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef`
- WASM size: 1,244 bytes
- Runtime: Wasmtime 51.0.0
- Structured outcomes: 46 pass, 0 fail; verdict `GATE3A_R10_PASS`.

### Hash reconciliation

The WAT source archived at `nagori/wasm/guest_memory_r10.wat` was fetched from the Git `main` branch and hashed as UTF-8 bytes with the final newline included. Its SHA-256 matches the JSON's `wat_sha256` exactly:

`bdf42550b8a0c776143feeed8384772506c37b5cf0da8c9822e6459a1bcaa4fb`

The JSON's `wasm_sha256` also matches the 1,244-byte WASM hash recorded in the acceptance transcript. Therefore the archived WAT source identity is now reconciled with the structured result. This confirms source-file identity against the reported test metadata; it does not independently reproduce WAT compilation or WASM execution.

### Evidence status update

Archived in Git:
- WAT source: `nagori/wasm/guest_memory_r10.wat`
- Text transcript: `nagori/wasm/r10_acceptance.log`
- Structured results: `nagori/wasm/r10_acceptance.json`

Still outstanding for independent reproduction:
- Exact `r10_acceptance.py` test harness.
- The actual 1,244-byte `guest_memory_r10.wasm` binary.
- Reproduction environment/build command or captured execution environment details.

The 46/46 verdict remains **report-backed and source-hash-consistent**, but not independently rerun from the repository.


---

## 12. R10 Python acceptance harness archived and reviewed

The supplied test harness has been archived at [`nagori/wasm/r10_acceptance.py`](../nagori/wasm/r10_acceptance.py).

It:
1. Reads `C:\\ts2-nagori-wasm-probe\\gate3a\\guest_memory_r10.wat`.
2. Calls `wasmtime.wat2wasm`.
3. Writes `guest_memory_r10.wasm`.
4. Constructs `Engine → Module → Store → Instance`, with no imports, and obtains the exports.
5. Executes smoke, allocation/release, scalar read/write, out-of-bounds/overflow, protection, helper-boundary, repeated-allocation and metadata-size checks.
6. Writes `r10_acceptance.json` and exits 0 only if all recorded checks pass.

The harness has 46 result-producing checks (39 ordinary assertions and 7 expected-trap assertions), matching the 46 entries in the archived JSON and text transcript. The WAT source path in the harness points to the original Windows workspace. It writes only the R10 WASM and JSON artifacts in that workspace; the text log is captured from stdout by the worker/shell.

### Harness-specific caveats found by source inspection

- The JSON field `"wasmtime": "51.0.0"` is a hard-coded literal. The script does **not** query or assert the installed package version. The runtime version therefore comes from the supplied report/environment claim, not a check enforced by this script.
- The test name `rw.cross_region_access` is misleading: it reads/writes at exactly `1 << 20`, the beginning of region 1. The 4-byte access lies inside region 1; it does not straddle a 1 MiB region boundary. It confirms access to the second region's base, not cross-region access.
- The suite does not test whether a freed/reallocated region is zeroed. It writes new content to a reused region before reading it, so stale-data exposure is not tested.
- `addr.check_address_0` and `addr.check_address_max` only assert the documented behavior that all i32 bit patterns are treated as valid unsigned 32-bit addresses. They do not test commitment or safe dereference; those checks are in `$check` and the memory accessors.
- `expect_trap` catches `wasmtime.Trap` specifically. Unexpected non-trap exceptions abort the script rather than being converted into a named failed result. A reproduction should preserve the full process stderr/traceback as well as stdout.
- The script writes the WASM before module validation/instantiation. If validation or instantiation fails, the binary file may still exist; file existence alone is not a validation result.

These findings do not invalidate the reported 46/46 for the cases actually exercised. They narrow what that result proves and identify cases to add in a subsequent expanded harness. Preserve this archived script as the historical R10 acceptance harness; add a new revision rather than silently editing this record.


---

## 13. Uploaded WASM binary archived and independently executed with Node.js

The uploaded binary is now archived at [`nagori/wasm/guest_memory_r10.wasm`](../nagori/wasm/guest_memory_r10.wasm).

Verified binary metadata:
- Bytes: 1,244.
- SHA-256: `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef`.
- WASM magic/version header: valid.
- Imports: 0.
- Exports: 18, matching the acceptance transcript.

A separate compatibility replay was executed using Node.js v22.16.0:
- `WebAssembly.Module` validation: PASS.
- `WebAssembly.Instance` creation with empty imports: PASS.
- All 46 equivalent R10 operations: PASS.
- 0 failures; verdict `R10_NODE_REPLAY_PASS`.

Replay artifacts:
- `nagori/wasm/r10_node_replay.cjs`
- `nagori/wasm/r10_node_replay.log`

This is independent execution of the uploaded binary in Node.js. It does **not** claim a second Wasmtime run and does **not** prove the target Nagori app can load the module.

## 14. Target application: Nagori 4.9.4

The user confirmed the target app version is **Nagori 4.9.4**. The official App Store version history records 4.9.4 dated 2 December 2026 with a bug-fixes note.

The official Nagori Add Games guide documents PS1, GBA and GameCube import formats, plus ZIP/RAR archives containing those console game files. It describes importing from Files and copying selected games into Nagori's own storage. It does not publicly document a generic WebAssembly/Emscripten PC-port loader, arbitrary HTML/JavaScript package execution or a third-party engine host API. Its public guide specifies iOS 17.6 or later.

Therefore:
- R10 is validated/replayed as a standalone WASM module in Node.js.
- Nagori 4.9.4's ability to execute this WASM or host a custom Legacy PC port is **UNVERIFIED**.
- The experimental builder's `nagori_host.status` must not be marked `verified` until an on-device harmless import/launch probe establishes the actual supported package structure and host APIs.

See [`docs/NAGORI_4_9_4_RUNTIME_GATE.md`](NAGORI_4_9_4_RUNTIME_GATE.md) for the sources and the required Gate N1 test.


## 15. Clarification: Nagori has a documented PC-port pathway

The earlier section 14 correctly noted that Nagori's public Add Games guide does not specify a general WebAssembly/Emscripten host API. However, a separate part of Nagori's own site documents PC game ports. This additional evidence must be considered before choosing the runtime strategy.

Nagori's catalogue lists Serious Sam: The First/Second Encounter and Unreal Tournament 2004 as PC games. Their specific guides state that:
- the app runs a build made specifically for Nagori;
- the PC game is delivered as a single file that should not be unpacked;
- a normal Windows installation does not run in Nagori;
- the Serious Sam version uses Croteam's open-source Serious Engine rebuilt specifically for Nagori;
- no jailbreak, sideloading or JIT is required.

Sources:
- https://nagori.games/games/
- https://nagori.games/games/serious-sam/
- https://nagori.games/games/unreal-tournament-2004/
- https://nagori.games/support/

**Updated conclusion:** Nagori 4.9.4 does have a published PC-port pathway, so it is inaccurate to characterize Nagori as console-only. What remains unknown is the PC-port single-file artifact format, how those builds are produced, the launch ABI and whether third parties can create compatible ports. The public documents do not state whether those single-file builds use native/AOT code, interpreted bytecode, WebAssembly or another execution model.

Accordingly, do not assume the 1,244-byte R10 helper is directly loadable by Nagori, and do not proceed with a generic HTML/JS/WASM ZIP as the next integration experiment. First inspect a known-good Nagori PC-port single-file artifact and establish the supported build workflow. See [NAGORI_4_9_4_RUNTIME_GATE.md](NAGORI_4_9_4_RUNTIME_GATE.md).
