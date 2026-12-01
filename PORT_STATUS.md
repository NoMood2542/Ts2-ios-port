# The Sims 2 iOS Port — Status

## Target

- Private working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16.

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
