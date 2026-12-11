# The Sims 2 iOS Port — Status

## Target

- Public working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16.



## Nagori 4.9.4 ZIP-0 probe — user-reported PASS

The first runtime probe was rejected because the ZIP used compression. Nagori displayed: “the port package is compressed. Pack it without compression (zip -0).” The same 7-entry probe was rebuilt with ZIP STORE (method 0) for every member. CRC verification passed; size 10,580 bytes; SHA-256 `900b8fb24429ee1d60e6b8f44e914627100393bba2ab146de52006f524af1b8f`.

**User reports the corrected ZIP-0 probe passed inside Nagori 4.9.4.** This is a user-reported device result; no screenshot or per-capability output was supplied. Do not infer that every individual WebAssembly/WebKit/Worker/WebGL/audio/filesystem check passed unless its output is captured. The result advances the package-format/runtime-probe gate, but does not prove the Serious Sam game launches, establish a public third-party SDK, or demonstrate Sims 2 gameplay.

- Detailed gate and next actions: [Nagori 4.9.4 runtime gate](docs/NAGORI_4_9_4_RUNTIME_GATE.md).
- Reference archive analysis: [Serious Sam reference package audit](docs/NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md).

## Latest Nagori update — 11 December 2026

**Target app:** Nagori 4.9.4 (user-confirmed).  
**R10 memory module:** Wasmtime report PASS 46/46; independent Node.js v22.16.0 replay PASS 46/46.  
**Nagori PC ports:** confirmed. Nagori publicly documents Serious Sam and Unreal Tournament 2004 ports that use game-specific Nagori builds supplied as a single file.  
**Sims 2 Legacy engine / Nagori integration:** OPEN.

### R10 artifacts archived and verified

- WAT: [`nagori/wasm/guest_memory_r10.wat`](nagori/wasm/guest_memory_r10.wat); SHA-256 `bdf42550b8a0c776143feeed8384772506c37b5cf0da8c9822e6459a1bcaa4fb`.
- WASM: [`nagori/wasm/guest_memory_r10.wasm`](nagori/wasm/guest_memory_r10.wasm); 1,244 bytes; SHA-256 `a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef`.
- Acceptance harness/log/JSON: `r10_acceptance.py`, `r10_acceptance.log`, `r10_acceptance.json`.
- Node replay harness/log: `r10_node_replay.cjs`, `r10_node_replay.log`.
- The JSON WAT SHA-256 matches the archived WAT bytes including final newline. The WASM hash and size match the JSON/log.
- Node.js v22.16.0 validated and instantiated the uploaded binary (0 imports, 18 exports) and passed all 46 equivalent checks. This is not a test inside Nagori or iOS WebKit.

### R10 limitations

- Only 4-byte scalar checked accesses exist.
- No checked 8/16/64-bit, bulk/string, SIMD or x87 accessors.
- pcrecomp emitter integration and full generated-corpus bypass audit remain open.
- Free clears metadata but does not zero old guest bytes; reallocation can reveal stale data.
- Raw read0/write0 exports bypass protection.
- check_address is constant true for all i32 patterns; it does not establish commitment.
- Access checks enforce page metadata, not exact region-table/requested-size boundaries.
- No concurrency/synchronization model has been implemented.
- The acceptance test called rw.cross_region_access accesses region 1's base; it does not straddle a region boundary.

### Confirmed Nagori PC-port pathway

Official pages list PC ports for Serious Sam: The First/Second Encounter and Unreal Tournament 2004:
- [Nagori PC games catalogue](https://nagori.games/games/)
- [Serious Sam port requirements](https://nagori.games/games/serious-sam/)
- [UT2004 port requirements](https://nagori.games/games/unreal-tournament-2004/)
- [Nagori support / PC games community](https://nagori.games/support/)

The official guides say these games use builds made specifically for Nagori, supplied as one file with nothing to unpack; their normal Windows installations do not run. The Serious Sam port uses Croteam's open-source Serious Engine rebuilt for Nagori. The guides state no jailbreak, sideloading or JIT is needed.

The public guides do **not** disclose a third-party SDK or stable public host ABI. However, the uploaded Serious Sam reference package has now been partially inspected: its manifest declares a PC-folder root and web module; it contains an HTML launcher, Emscripten JS/WASM, a custom WasmFS file bridge, AudioWorklet code, and source-level hooks for gamepad/gyro/swipe, pause and range-based file reads. These are observations from one reference package, not proof that arbitrary third-party packages can use the same hooks.

**Integrity caveat:** this upload is truncated inside `SeriousSamTFE/1_00c.gro` by 35,798,824 bytes. Its full outer archive, total entry count and all game assets cannot be verified. The runtime files and four complete nested .gro ZIPs checked so far pass their individual integrity checks.

### Next engineering gate

The known-good reference package has been attached and partially inspected. Do not build a Sims 2 shell against unverified assumptions yet.

**Next Gate N1:**
1. Obtain a complete, untruncated copy of the reference package and verify its full outer ZIP structure and every entry.
2. Launch that exact reference file on Nagori 4.9.4. Record import classification, launch result, stored location and runtime behavior.
3. Confirm whether its Web/Emscripten/WasmFS hooks are supported for third-party builds; obtain the official SDK/build process if needed.
4. Build a minimal non-game test port against the confirmed interfaces.
5. Only then integrate the Sims 2 Legacy-derived engine and decide how the user's game folder is supplied. Separate post-install game-folder import is not demonstrated by this reference.

Detailed byte-level findings and integrity caveats: [Serious Sam reference package audit](docs/NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md).

Detailed reports:
- [R10 status and Gate 3A history](docs/R9_GATE3A_STATUS_2026-12-11.md)
- [R10 report / source audit](docs/GATE3A_R10_REPORT_2026-12-10.md)
- [Nagori 4.9.4 PC-port compatibility gate](docs/NAGORI_4_9_4_RUNTIME_GATE.md)
- [Serious Sam reference package audit](docs/NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md)

**Evidence note:** no Sims 2 game data or copyrighted executable/DLL has been committed. No full engine, gameplay or Nagori 4.9.4 Sims 2 execution claim is made.

## Latest verified update — 2 December 2026 (CI run #46808393603)

- **CI run #46808393603: success** on macOS 15 / Apple Silicon / Xcode 16.4: [workflow run](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46808393603).
- The native XcodeGen UIKit app builds for iOS ARM64 and packages an unsigned IPA. The recovered IPA is 1,457,856 bytes; SHA-256: `494d06e02b0827f4bdb6515cbf05d23e89a648ba8f4ac3918264c2e874994001`. The app executable is 4,931,824 bytes.
- The app target now statically links the pinned MoltenVK iOS ARM64 library. CI checks that `vkGetInstanceProcAddr` is present in the final executable using `nm`. This proves loader linkage, **not** renderer initialization or gameplay.
- The app shell contains UIKit lifecycle/UI, a `CAMetalLayer` view, a document-folder importer and SHA-256 verification for the pinned Legacy Collection executable and `ijl15.dll`. It does not bundle EA game files.
- The separate Metal WSI job compiles the iOS `CAMetalLayer` window adapter and `VkMetalSurfaceCreateInfoEXT` adapter, then links a probe against the pinned static MoltenVK archive. The patched upstream Vulkan renderer, Vulkan driver and shared renderer core pass iOS ARM64 syntax compilation.
- Additional iOS ARM64 syntax probes pass for these pinned upstream D3D9/renderer support sources: `d3d9_device.c`, `d3d9_format.c`, `d3d9_atc.c`, `d3d9_texel.c`, `d3d9_thread.c`, `d3d9_texcache.c`, `d3d9_ff.c`, `d3d9_filter.c`, `d3d9_shader.c`, `s2r_translate.c`, `s2r_shaderlib.c`, `s2r_draw.c`, `s2r_present.c`, `s2r_filter.c`, `s2r_format.c`, `s2r_texcache.c` and `s2r_uifilter.c`. The upstream builtin shader include is generated from the pinned builder before these probes.
- The 47/47 selected non-GLES host translation-unit object build and Darwin compatibility probes also pass in the same run. The 47/47 result remains compile-only.
- Darwin and Metal patches are applied to an ephemeral pinned upstream checkout in CI; upstream source is not modified.

**Still not complete:** the generated Sims2EP9 C corpus, complete host/renderer object graph, full engine link into the app, iOS audio backend, final input integration, Vulkan renderer initialization from the app, device installation and actual gameplay. The current IPA is an **unsigned launcher with MoltenVK linked**, not a playable Sims 2 port. The app deliberately reports that the native runtime is not linked.

**Next engineering gate:** obtain the exact locally owned game inputs, generate and validate the private lifted C corpus, then compile/link the full host + Vulkan renderer + shader compiler + game corpus into the iOS app. Keep generated game-derived code and original binaries out of this public repository.

- Repository visibility: **public** (verified via GitHub API). Main branch remains at `e8c6e7572b10f992973c571e2f5ded892165c667`; no experimental code has been merged.
- Isolated branch `experiment/guest-memory-accessors` reached commit `b5255cf69fcdc26f1ad86226cd1d470ce0f8e1b2` and passed:
  - [Guest memory accessor experiment](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46790923832)
  - [Guest memory lifter audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46790923799)
- The experiment's native macOS 15 runtime test measured 16,384-byte host pages and passed checked 4 KiB guest-page cross-boundary permission tests, denied-write atomicity, SIMD-sized and x87-sized accesses, bulk copy/fill, bit operations, and concurrent protect/access serialization.
- The same experiment passed the actual pinned pcrecomp Lifter, SSE extension and production liftlib adapter integration tests, plus iOS ARM64 syntax compilation of the checked runtime and representative emitted access expressions.
- Scope: this is still isolated experimental code, not merged into main. The native test uses a macOS-accepted guest-base override; production guest-window reservation at the intended address remains unresolved. Full game-corpus regeneration/scanning, performance benchmarking, full engine build/link, Metal/MoltenVK WSI, UIKit/audio/input integration, IPA packaging, device installation and gameplay remain unverified.
- At the initial baseline inspection there was no `.xcodeproj`, `.xcworkspace`, iOS app `Info.plist`, UIKit app entry point or Metal/MoltenVK integration; the current branch now has a generated XcodeGen project and launcher shell.
- Reviewed the complete pinned upstream repository and latest `0.4-dev` release. It already contains a substantial Android implementation (static lifter, Win32 host, custom GLES/Vulkan renderers, Java launcher, touch/gamepad, audio, asset/archive handling and packaging). This is useful source material, but Android Activity/SurfaceView/JNI/AAudio/Android WSI cannot be reused as iOS app glue. A detailed source-by-source reuse and adaptation plan is in [UPSTREAM_REUSE_AUDIT.md](UPSTREAM_REUSE_AUDIT.md). Existing `codemagic.yaml` runs a source audit only; it does not produce an IPA.
- The repository also contains no `port.json`, `original/` game binaries or `generated/` C corpus. The pinned upstream lifter requires the user's legally owned Sims 2 executable/DLL inputs and a matching port configuration to generate the game code. Those copyrighted binaries must not be committed to this public repository; a private, controlled input channel is required before a full game build can be attempted.
- Detailed experimental evidence and next gates: [RUN_2026-12-02.md](https://github.com/NoMood2542/Ts2-ios-port/blob/experiment/guest-memory-accessors/ios/experiments/guest-memory-accessors/RUN_2026-12-02.md).

**Current truthful status:** checked-memory/lifter prototype gates are passing on the experiment branch. The complete Sims 2 iOS port is not yet built or playable.

## Run #12 — 1 December 2026

- Workflow [#46632548383](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46632548383) completed with failure on branch `main`, commit `31fd996bcda5c2a8ab0cc9eeb266cf552db0a337`.
- Pinned upstream checkout, recursive submodules, source inventory, iOS 16 ARM64 platform probes, and the Mach-O section-boundary probe all passed.
- The Mach-O probe compiled and linked; `otool -l` inspection found `__void_shims`. This validates the synthetic probe only, not yet the real upstream shim registry.
- Guarded Darwin memory edits passed; real upstream `android/host/memory.c` compiled for iOS ARM64.
- `android/host/core.c` compiled successfully.
- `android/host/guest_jmp.c` compiled successfully (one tolerated unused helper warning).
- `android/host/threads.c` failed with 117 diagnostics. Distinct root causes:
  1. Darwin `ucontext` representation differs: `uc_mcontext` is a pointer and the Linux `pc/regs[]` fields do not exist.
  2. `pthread_getattr_np` is unavailable on iOS.
  3. Linux signal-sampling assumptions fail: `SIGRTMIN`, `SYS_tgkill`, and `gettid` are unavailable; `syscall` is deprecated/unsupported on iOS.
  4. ELF `section("void_shims")` declarations are still compiled from upstream `host.h` and rejected by Mach-O (65 diagnostics).
  5. Linux CPU-affinity interfaces (`cpu_set_t`, `CPU_*`, `sched_setaffinity`) are unavailable. Follow-on undeclared identifiers are cascading errors from those missing types/macros.
- Important distinction: the synthetic Mach-O probe now passes, but actual upstream `host.h` and `pe.c` have not yet been patched or compiled as a Darwin shim registry. The real registry integration remains an outstanding gate.
- Artifact: [sims2-ios-upstream-audit](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46632548383/artifacts/15479871092).

## Verified

- Pinned upstream checkout and recursive submodules.
- Static source inventory and iOS 16 ARM64 platform API probes.
- Synthetic Mach-O custom section and boundary-symbol link/inspection probe.
- Real upstream `memory.c`, `core.c`, and `guest_jmp.c` syntax compilation for iOS ARM64.
- macOS host page size measured at 16 KiB.

## Next engineering work

1. Extend the guarded ephemeral patcher to update `host.h` with a Mach-O `__DATA,__void_shims` section attribute and update `pe.c` to use ld64's `section$start$...` / `section$end$...` boundary symbols. Then compile and link a fixture using the real upstream registry definitions and iteration code.
2. In `threads.c`, compile out the diagnostic Linux signal sampler on iOS (including its Linux-only signal, TID, ucontext, and stack-query dependencies) while preserving the machine lock and guest-thread scheduling behavior.
3. Disable only the optional Android big-core affinity/A-B tuning on iOS; preserve `void_is_main_guest_thread` and provide explicit no-op implementations for affinity helper APIs where required by callers.
4. Re-run the real upstream translation-unit gates. Do not treat a passing syntax compile as runtime validation.

## Still unverified / blocking

- Correct guest-memory protection semantics when 4 KiB guest pages share a 16 KiB Darwin host page.
- Runtime fault-handler behavior, thread/TLS behavior, and guest lock semantics on iOS.
- Full explicit iOS source manifest and engine link.
- MoltenVK static build/link and Metal-surface WSI.
- UIKit launcher, iOS audio/input/lifecycle integration.
- Unsigned IPA packaging, installation, and gameplay on a physical iPhone.

## Current phase

**Phase 2 — Darwin host portability gates.** The real `memory.c`, `core.c`, and `guest_jmp.c` units pass syntax compilation. `threads.c` remains broken for the specific platform reasons above. No full engine build, IPA, or device launch is claimed.

## Lifted memory-access generator audit — 1 December 2026

- Reviewed the pinned `tools/liftlib.py`, pinned `tools/sse_ext.py`, pinned `android/runtime/recomp_types.h`, and the exact `pcrecomp` submodule revision `904ac3129d0c9d05efbeec19a1dce6abbe7f5d26` (`tools/lift/lift32.py`).
- Generic scalar x86 memory operands funnel through the vendor lifter's `_fmt_read()` / `_fmt_write()`, which emit direct `MEM8/16/32/64` lvalues/rvalues. This is a useful central instrumentation point for ordinary scalar instruction operands, but it is not the only access path.
- Special paths identified in the pinned sources:
  1. Stack helpers `PUSH32/POP32_VAL/PUSH16/POP16_VAL` use `MEM*` directly.
  2. SIMD helpers `xmm_ld/xmm_st` use 16-byte `memcpy`; SSE extension lowering also emits direct `memcpy(ADDR(...))` for PMOV loads.
  3. `REP MOVS` may emit sequential per-element `MEM*` operations in the port override or bulk `memmove` in vendor lowering, depending on opcode/prefix.
  4. `REP STOS` emits `memset` or `MEMSET16/32` bulk loops; non-REP forms emit direct `MEM*` stores.
  5. `LODS` emits direct `MEM*` loads.
  6. `CMPS/SCAS` use direct `MEM*` accesses in generated loops and update flags/ECX.
  7. x87 memory forms include direct typed pointer dereferences for float/double/80-bit values, plus `MEM16/32/64` for integer forms.
  8. Bit-test/modify instructions can use direct `MEM32` read/modify/write expressions.
  9. The SSE extension layer uses direct `MEM8/16/64`, `L._fmt_read/_fmt_write`, `xmm_ld`, and raw `memcpy`; the PMULUDQ special case in `liftlib.py` uses `xmm_ld`.
- This establishes that a rewrite of only `_fmt_read/_fmt_write` is incomplete. A safe transformation needs an exhaustive inventory of every generated memory primitive, including host helper bulk operations and special inline paths.
- Likely design direction for an experiment: introduce explicit read/write accessors by width and operation class; make the lifter emit value temporaries plus checked write calls instead of relying on assignable `MEM*` lvalues; provide explicit checked bulk-copy/fill/string helpers; route SIMD and x87 loads/stores through width-aware accessors. Preserve x86 unaligned and cross-guest-page semantics. This is a design proposal only, not implemented.
- Important semantic risk: an access may cross a 4 KiB guest-page boundary, and 16-byte SIMD / 80-bit x87 accesses may span multiple pages. The checker must validate the entire byte range and access direction, not just the starting address.
- Performance is not quantified. The default upstream generated build uses `-O2` and ordinary `MEM*` accesses; helper calls or inlined metadata checks may be expensive. A benchmark on representative generated functions is required before accepting this route.
- **Coverage gap:** the full generated Sims2 C corpus was not regenerated or scanned in this source audit. The audit identifies emitter families, not a measured count of emitted access sites or proof that no additional generated patterns exist.
- No source implementation changes made.

## Lifted guest-access / fault-path audit — 1 December 2026

- Inspected pinned `android/runtime/recomp_types.h`: `MEM8/16/32/64/F/D` expand to direct typed dereferences of `ADDR(guest_va)`. Generated code defaults to volatile accesses; upstream production build modes also define `RECOMP_PLAIN_MEMORY`, which removes volatile but still performs direct pointer accesses. Neither mode inserts a per-access call to `void_vm_readable/writable`.
- The guest memory helpers `void_vm_readable/writable` are explicit metadata queries, used by selected host-side defensive checks; they are not the access path for the full lifted instruction stream.
- Inspected `android/host/core.c`: the SIGSEGV/SIGBUS handler calls `void_fault_guest` only to label the guest address in a crash log, then restores/defaults the prior handler and re-raises. It does not emulate a denied 4 KiB access, resolve a guest protection fault, or resume the lifted instruction.
- `void_fault_guest` in `memory.c` only translates a host fault address into a guest VA; it is not a page-fault resolver.
- Inspected upstream `tools/check_vm_host_pages.py`: its 16 KiB simulation replaces `mprotect` with a bookkeeping stub and uses a byte-array fixture for guest memory. It asserts that a write to a guest page marked read-only/no-access succeeds at the C-fixture level, while separately asserting metadata and coalesced physical permissions. The native Android probe is built but explicitly not executed by the script. This validates metadata/OS-call alignment logic, **not** hardware enforcement of 4 KiB subpage permissions.
- Therefore the blocker is confirmed: direct lifted loads/stores bypass the metadata helpers, and the existing fault handler is crash-only. On a 16 KiB host page, a neighboring readable/writable 4 KiB subpage can make the entire 16 KiB host page accessible. Per-4 KiB Win32 protection semantics are not preserved.
- No source changes made. Do not add an ad hoc signal-handler emulation or pretend the existing fixture proves safety.
- Next engineering decision must compare viable architectural options: (1) instrument/rewrite all lifted memory accesses into checked helpers (likely high overhead and extensive codegen impact); (2) implement a rigorously designed software protection/fault mechanism with safe restart semantics (requires ARM64 fault context, access type/width decoding and concurrency design); or (3) determine whether the supported iOS target can be constrained to a 4 KiB host-page environment (not assumed; measure actual devices). A 16 KiB page size cannot be fixed by merely rounding `mprotect` ranges.
- Acceptance gate: a native 16 KiB-host test must attempt actual reads/writes across mixed 4 KiB protection states and prove expected faults/denials, recommit/decommit behavior, and no sibling-page corruption. The existing synthetic fixture is insufficient.

## Memory semantics audit — after Run #14

- Reviewed pinned upstream `android/host/memory.c` at `3bebe11e1067af564a3e43e3b943a6a8ed82413b`; no source changes made.
- `GUEST_PAGE` is 4 KiB; reservation/allocation granularity is 64 KiB. The Darwin host probe reports 16 KiB.
- `host_page_protection()` combines four 4 KiB guest-page protections into one 16 KiB host protection. Its source comment explicitly calls this a shortcut: metadata remains exact, but enforcing subpage faults requires checked guest memory accesses.
- `range_access()`, `void_vm_readable()`, and `void_vm_writable()` check per-guest-page metadata, but this audit has not established that every lifted guest load/store is routed through those checks. Direct host-pointer access would bypass them.
- `void_vm_protect()` updates per-page metadata after changing the coalesced host protection; mixed 4 KiB protection states inside one 16 KiB host page are therefore not enforced by hardware alone.
- This is a **runtime correctness blocker**, not a syntax/build failure. Do not claim the port is memory-safe or playable until lifted access paths and fault handling are audited and a deterministic subpage-protection test passes on a 16 KiB host.
- Apple documents 16 KiB virtual-memory pages on modern devices; see Apple's [memory guidance](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/ManagingMemory/Articles/AboutMemory.html) and [WWDC22 game-memory session](https://developer.apple.com/videos/play/wwdc2022/10106/). The exact page size must still be measured on target devices.

## Run #14 result — 1 December 2026

- Workflow [#46634679811](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46634679811) completed **successfully** on commit `a6c636efb470308e6648538c4fdd924eaaa0c1aa`.
- The corrected patcher applied successfully.
- iOS 16 ARM64 SDK API probes: PASS.
- Synthetic Mach-O custom-section and boundary-symbol link probe: PASS.
- Real upstream Darwin syntax probes: `memory.c` PASS, `core.c` PASS, `threads.c` PASS, `guest_jmp.c` PASS, `pe.c` PASS.
- The five ticket-lock/handoff helper declaration failures from Run #13 are resolved by preserving the helper definitions outside the diagnostic sampler replacement range.
- Host mmap read/write smoke probe: PASS. Toolchain and host-page-size evidence recorded; host page size remains 16 KiB in the macOS runner environment.
- Artifact: `sims2-ios-upstream-audit` (ID `15480538035`, SHA-256 `a8abac61bdfadd458c3610b339fc20302f5dfb54f89a194471c74ac73480f0eb`).
- **Scope limit:** this is a source syntax/API audit, not a full engine build, static link, MoltenVK build, IPA package, install, or gameplay test.
- **Open critical issue:** upstream guest memory uses 4 KiB guest-page semantics while the measured host page size is 16 KiB. Correct per-guest-page protection/fault semantics remain unproven and must be solved before runtime claims.

## Run #13 result — 1 December 2026

- Workflow [#46634363972](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46634363972) completed with failure on commit `588937d35c37a051e986d7f2a782f22103db2130`.
- Checkout, submodules, inventory, SDK probes, Mach-O section-boundary link probe, guarded patch application, `memory.c`, `core.c`, `guest_jmp.c`, and `pe.c` all passed.
- `threads.c` failed with five undeclared helper calls: `park_ticket`, `unpark_ticket`, `handoff_note`, `skip_parked`, and `machine_boost`.
- Root cause: the patcher's diagnostic-sampler replacement range unintentionally included the five ticket-lock / handoff helper definitions. This was a port-patcher regression; those helpers are part of guest machine scheduling and must remain compiled on iOS.
- Corrected patcher commits: `8aa7a08607c585e9ec8453a7f6eea1a5c8407217` narrows the replacement boundary to immediately before `park_ticket`; `36b4e0c517c76a0903f2503ddfb2baa49180cfe8` guards Linux-only sampler state.
- **Not yet verified:** the corrected patcher has not been executed by Actions. The next run must prove all five helpers are present and `threads.c` compiles, in addition to the existing `pe.c` and other gates.

## Run #13 candidate changes — committed, not yet executed

The following guarded transformations are now committed to the port workspace. They apply only to the ephemeral checkout of the pinned upstream source during Actions; upstream itself is not modified.

- Patcher commits: `256204fcdc17ce60c53b9c6eb753efa822adcf72` (initial guarded port), `d7cd955be9832728cc8204165d59819f547d4cd1` (newline handling), `a255c3ea72703dd0c01fc9d97001677942a1562d` (guard diagnostic TID state), and `78ebb38bc0637a8b73b114f7248af14aae662473` (report scope correction).
- Workflow commit adding `pe.c` to the Darwin syntax gate: `19820867e3a808972d8395b0e486928709e7a6cc`.
- On Apple, `host.h`'s shim records are placed in retained Mach-O section `__DATA,__void_shims`; non-Apple builds retain the original ELF `void_shims` section.
- On Apple, `pe.c` declares ld64's synthesized `section$start$__DATA$__void_shims` and `section$end$__DATA$__void_shims` bounds; non-Apple builds retain `__start_void_shims/__stop_void_shims`.
- On Apple, the urgent-holder PC/stack signal sampler is compiled out and its diagnostic entry points become no-ops. The FIFO machine lock, ticket handoff, urgent waits, borrowing/loan logic, and guest-thread execution code are left outside that conditional.
- On Apple, optional CPU-affinity tuning is disabled. `void_is_main_guest_thread` remains functional; `void_guest_affinity` and `void_helper_cores` return 0 to signal no affinity policy. Linux affinity behavior remains unchanged.
- The Darwin compile matrix now also syntax-compiles `android/host/pe.c`.

**Not yet verified:** these are source-level patch proposals until a hosted Actions run confirms the patcher applies cleanly and Apple Clang compiles the patched `threads.c` and `pe.c`. The synthetic Mach-O probe is not a substitute for the real registry integration. No runtime thread behavior is claimed.
