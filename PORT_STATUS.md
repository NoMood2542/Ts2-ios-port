# The Sims 2 iOS Port — Status

## Current executive status — 3 December 2026

This section supersedes older status snapshots below; dated entries are retained as engineering history.

### Verified in GitHub Actions run #238
- Renderer/Metal WSI object build: PASS.
- Pinned glslang 11.11 iOS ARM64 build: PASS.
- XcodeGen project generation and unsigned UIKit launcher build: PASS.
- Darwin audit: selected host-object compilation, platform probes, combined symbol audit, 4 GiB guest-window reservation probe on a 16 KiB macOS runner: PASS.
- The public artifact is **launcher-only**. The public workflow intentionally supplies an empty runtime ZIP placeholder; it is not a playable game package.
- The optional private generated-source and final engine-link steps were skipped. Therefore no full game engine link or playable IPA has been verified.

### Current implementation on `work/ios-renderer-link-audit`
- Runtime game-data import: folder or ZIP, Legacy root discovery, case-insensitive path validation, staging/rollback, startup recovery and 512 MiB storage reserve.
- APK-owned runtime overlay: separate hash-verified install path; the player does not import the EXE/DLL or upload the full game installation to CI.
- UIKit gameplay input: native bridge, multi-touch overlay, world-target chooser, Build/Buy preview/place/rotate/height/fill controls, cheat catalog/console and GameController adapter are present in source.
- Neighborhood backup baseline: staged inventory verification, previous generation and session-marker authority are present in source.
- These features are source/build-pipeline work until the engine-linked app is compiled and tested on an iPhone.

### Latest build-pipeline hardening
- Commit `ac5426e` updates the private Codemagic build to Python 3.13 and removes loose `Sims2EP9.exe` / `ijl15.dll` copies from both `upstream/original` and `upstream/generated/input` after the verified generated-source bundle is created.
- Commit `768546a` broadens the generated-C memory-access gate to catch `MEMF`, `MEMD`, `GPTR` and `MEMSET16/32` in addition to `MEM8/16/32/64` and `ADDR`.
- The uploaded Codemagic log identified the next blocker precisely: `lift_sims2.py` imports `liftlib.py`, which calls the pinned `prepare("pcrecomp")` guard. Darwin overlays had already modified `reference/pcrecomp/tools/lift/lift32.py` and `lift32_sse.py`, so the guard rejected the dirty submodule before code generation. This was a source-preparation failure, not an engine compiler failure.
- Commits `eedc5b6` and `29e46a0` fix the ordering without disabling the guard: verify/apply the original pinned pcrecomp patch on a clean submodule first; apply the guarded Darwin patcher; extend the ephemeral pcrecomp hash allowlist to exactly the two modified lifter files; then rerun `prepare("pcrecomp")` and syntax-check both lifters. Any other changed pcrecomp file fails the build.
- GitHub Actions push audit run #243 (`47009213637`) is currently in progress. Renderer and MojoShader build stages have passed; glslang and launcher packaging are still pending. This is a public audit workflow, not the private full-engine build.
- The Codemagic full-engine workflow is configured to trigger on pushes to this branch, but its execution status cannot be independently confirmed from the connected account/browser context in this session.

### Prior Codemagic artifact observation — 4 December 2026
- The authenticated Codemagic Builds overview lists an older full-engine workflow build **#38** on `work/ios-audit-closure`, commit `e6ce5c1d4c07c696325954ce93c2d033765b391c`, with artifact entries for `Sims2iOS-unsigned.ipa`, `Sims2iOS.app.zip`, and `ios-guest-function-diagnostic.zip`; the overview reports a 19m 10s duration.
- Build detail logs and an explicit final PASS/FAIL status were not exposed in the accessible overview text. This is evidence of a prior IPA artifact entry, not proof that the artifact is a full-engine playable package, nor proof that the latest touch changes were included. Build detail link: [Codemagic build #38](https://codemagic.io/app/6b0ecbc7b22100a34838b08b/build/6b1291ee2a25a1c71c7da1cd).
- After the current commits were pushed, the Builds overview still showed **#38** as the newest visible run and no #39 for commit `165e5bd5906ac5042e175ce4b6cb258c18aeade2` (observed at 16:18 UTC). The YAML push trigger includes this branch, but an actual webhook-triggered build has not been observed; manual Codemagic build start or webhook diagnosis is now a separate blocker.

### Touch parity and full-build preflight update — 4 December 2026
- On `work/ios-audit-closure`, the iOS touch overlay now implements Android-derived scroll/fling ownership, context-aware widget swipes, time-speed indicator and native receipt feedback, three-finger floor switching, and a persisted launcher toggle for UI swipe controls (default ON).
- GitHub Actions [run 47372419253](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372419253) passed the expanded touch parity regression; [run 47372412245](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47372412245) passed the iOS SDK syntax compile for the overlay, launcher-only bridge stub, and launcher settings UI.
- The Codemagic full-engine build script now runs the same touch parity regression before expensive code generation, then syntax-compiles `S2NativeTouchBridge.m` without `S2_IOS_LAUNCHER_ONLY` against the exact pinned upstream host headers. This specifically checks the newly added call to upstream `s2_touch_swipe_feedback()` in the full-engine branch. It also syntax-checks the launcher controller before generation.
- GitHub Actions [run 47373201736](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/47373201736) passed the expanded parity regression and `bash -n tools/codemagic_full_engine_build.sh`.
- A separate macOS job is now checking the full-engine native bridge against pinned upstream headers. Its result is still pending at the time of this update. The Codemagic push trigger is configured for `work/ios-audit-closure`, but no completed Codemagic full-engine run or IPA artifact has been verified here.
- These are source/CI and build-preflight improvements only. No full generated engine link, IPA packaging, or new iPhone gameplay verification is claimed.

### Remaining blockers — do not claim playable
1. **Full engine build:** run the private lifter, generated-C audit, ARM64 guest engine compile, static link and final app link. The newly corrected pcrecomp preparation path still needs a Codemagic run proving it passes.
2. **Guest-memory correctness:** checked accessors fail closed; Win32 SEH recovery and 4 KiB subpage behavior on a real 16 KiB iPhone remain unverified. The macOS reservation probe is not an iPhone test.
3. **Lifecycle safety:** the app still lacks a verified guest-owner-thread pause/save/resume handshake for backgrounding and interruptions.
4. **Input parity:** Android-derived scroll/fling, widget/time swipes, three-finger floor switching, swipe feedback and the launcher preference now have source-level regression coverage and iOS SDK syntax checks. Text-entry integration, some Android settings/tool overlays, and all new gesture behavior in live gameplay remain incomplete/unverified.
5. **Device validation:** install the private unsigned IPA on iPhone 12, test first boot/import, renderer/audio, save/load, touch gestures, Build/Buy, cheats, app interruption, memory, frame pacing and thermal behavior.

### Next action
Inspect GitHub audit run #243 for regressions, then inspect the Codemagic **Sims 2 iOS — Full Engine and Unsigned IPA** run. Fix the first real failure; do not merge this branch to `main` or call the port complete until the engine-linked IPA and device launch are verified.

## Target

- Public working repository: `NoMood2542/Ts2-ios-port`
- Upstream: `phys-winner/pc_decomp_ts2`
- Pinned upstream ref: `0.4-dev`
- Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Intended deliverable: unsigned iOS ARM64 IPA, minimum iOS 16; first device target iPhone 12.

## Latest verified update — 2 December 2026 (CI run #46874322168 / #181)

- **CI run #181: success** on macOS 15 / Xcode 16.4: [workflow run](https://github.com/NoMood2542/Ts2-ios-port/actions/runs/46874322168).
- The generated XcodeGen UIKit app builds for iOS ARM64 and packages an unsigned **launcher-only IPA**. The app links the pinned static MoltenVK library and glslang compiler; CI confirms `vkGetInstanceProcAddr` and `s2r_glslang_compile` are retained in the executable.
- The Swift ZIP importer and Objective-C runtime resource installer compile. The installer verifies the APK `runtime.version` SHA-256, extracts the APK-owned `runtime.zip` into `Application Support/TheSims2/Runtime` and passes that path to `void_game_main` in the engine-linked build path. The engine-linked branch and actual runtime extraction are **not yet executed**.
- The player import remains separate: the user selects a Legacy game-data folder or ZIP containing `Base`, `EP9` and TSData. The app does not ask the player to supply the EXE/DLL.
- The audit compiles **47/47 selected host translation units** for iOS ARM64, including `memory.c`, `sims2_settings.c` and `sims2_touch.c`. Darwin platform probes, the Mach-O shim boundary check, renderer/glslang symbol audit and private source-bundle tool syntax check pass.
- The macOS 15 audit runner reports a **16,384-byte host page size**, matching the 16 KiB page-size requirement relevant to iPhone 12. This confirms the runner environment and compile compatibility, not yet the exact production guest-window reservation on a device.
- CI run #183 **failed on the expected Darwin mmap-hint incompatibility**: a hint for guest base `0x2000000000` returned `0x7000000000`. The upstream code requires the exact base, so the old `mmap(hint)` reserve would fail on this runner.
- The iOS patch now uses `mach_vm_allocate(..., VM_FLAGS_FIXED)` plus `mach_vm_protect(VM_PROT_NONE)` to reserve the exact 4 GiB range without replacing an existing mapping. The updated probe also tests `MAP_FIXED` subrange mapping and 16 KiB protection/advice operations. This Mach VM path is **not yet runtime-verified**; the Codemagic audit/full-build workflows now run the new probe.

**Still not complete:** generated Sims2EP9 C corpus, full host + renderer + shader + game-corpus link, iOS audio backend, APK-derived touch/UI port, runtime extraction in an engine-linked app, installation on an iPhone, and actual gameplay. The current IPA is **not playable**; it is a launcher build with renderer dependencies linked, not the full game engine.

## Latest iOS touch-input work — 2 December 2026

- The iOS Metal view previously mapped UIKit coordinates by independent X/Y scaling. That diverged from the Android APK's `view_to_game()` transform whenever the view and game aspect ratios differed.
- Added shared `ios/renderer/game_coordinates.h` implementing the APK's uniform-scale, centered-letterbox transform. Points in letterbox bars are rejected, with clamped logical coordinates retained for safe edge continuation.
- Added `ios/probes/game_coordinates_probe.c` covering portrait and landscape letterboxing, center mapping, bar rejection, invalid coordinates and invalid dimensions; Codemagic audit now compiles and runs this probe.
- Updated `S2MetalView` to use the shared transform for pointer warp and movement. A second finger is no longer incorrectly sent to the game as a PC right-click. Primary mouse-down is released even if the finger ends outside the viewport.
- These are input-foundation corrections only. The full Android `TouchLayer` state machine, native hit-test routing, pinch/camera gestures, target picker, catalog fling, Build/Buy controls, text receipts and UIKit overlay remain **not implemented and not device-verified**. The current interaction path is still a basic single-pointer mouse adapter, not an APK-equivalent touch port.
- CI has not yet reported a successful run of the new coordinate regression probe. No iPhone gameplay or performance claim is made.

## Runtime data vs developer build inputs

- The pinned Android APK stores its exact `Sims2EP9.exe`, `ijl15.dll` and generated port resources in `assets/runtime.zip`. The iOS app is being wired to install these APK-owned runtime resources automatically.
- The player's TSData/game-data import remains a separate in-app operation. No full 12 GB game folder needs to be uploaded for the developer-side lift.
- The current Codemagic path downloads the pinned APK, verifies its hash, extracts only the two pinned PE build inputs for source lifting, generates the C corpus in the ephemeral build workspace, and removes the PE inputs before the native app build.
- The standalone private-source generation helper remains available but is no longer required by the primary Codemagic path. GitHub Actions run #183 failed on the old Darwin mmap-hint behavior; the new Mach VM implementation still needs a successful runtime probe.
- A Codemagic full-build workflow is configured in `codemagic.yaml` (`ios-full-engine-build`, macOS M2, up to 120 minutes). It generates the game-derived C bundle ephemerally inside the Codemagic workspace, builds MoltenVK, glslang, host/renderer objects, the full engine and an unsigned IPA. It requires no private source repository, GitHub token or Codemagic secret group. The build has **not yet been verified as started or completed**.
- GitHub Actions push triggers are disabled on this branch; the GitHub workflow remains available manually as a fallback. Codemagic is the primary CI path.
- Codemagic is configured to trigger on pushes to `work/ios-renderer-link-audit`; this depends on the existing Codemagic app connection and GitHub webhook being active. See [PRIVATE_BUILD_SETUP.md](PRIVATE_BUILD_SETUP.md) for manual fallback. The generated C bundle stays inside the ephemeral Codemagic workspace and is not published to GitHub.
- The Android APK touch/UI behavior is audited in [IOS_TOUCH_UX_AUDIT.md](IOS_TOUCH_UX_AUDIT.md). The original `TouchLayer.java` and `GameActivity.java` forward into existing native `s2_touch_*` APIs; iOS should port the Android gesture/state machine and overlay to UIKit while reusing those C APIs. This UI/control port is **not implemented yet**.
- Additional APK runtime/import details: [IOS_ANDROID_REFERENCE_AUDIT.md](IOS_ANDROID_REFERENCE_AUDIT.md).

## Current truthful status

- Verified: iOS ARM64 launcher build, static MoltenVK/glslang linkage, 47 selected host object builds, Darwin compile probes, 16 KiB macOS host page size, and source-bundle generator syntax.
- Unverified: exact 4 GiB guest-window runtime probe (run #183 pending), actual APK runtime ZIP installation, full engine link, touch/UI behavior, device installation, frame rate, thermal behavior and gameplay.
- Main branch remains unchanged; experimental work is isolated on `work/ios-renderer-link-audit`.
- The public repository contains no lifted C corpus or game-bearing binaries. The private-source workflow is the controlled route to the full engine build.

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

## iOS touch bridge progress — 2 December 2026

- **Verified in source:** exact APK touch files were located in the pinned upstream tree: `TouchLayer.java`, `GameActivity.java`, and `WorldTargetMenu.java`. The native C contract is declared in `android/host/sims2_settings.h`; host mouse/key input declarations are in `android/host/input.h`.
- **Implemented in repository:** `S2NativeTouchBridge.h/.m` now adapts native context/tool/layout/game-size queries, hit testing, mouse input, camera/pan, scroll/fling ownership and UI picking for UIKit callers. It uses the shared Android-compatible viewport transform.
- **Build integration:** added the Objective-C bridge to `ios/App/project.yml`, added the upstream host include directory, and added a Codemagic syntax-compile step against the pinned native headers.
- **Not verified:** no Codemagic run has confirmed this bridge compiles; it has not been linked into the full app. The current `S2MetalView` single-pointer adapter has not yet been replaced by a transparent UIKit overlay/controller. APK gesture parity remains incomplete.
- **Current critical runtime blocker remains:** 4 KiB guest-page protection semantics on the 16 KiB Darwin host are not proven. Do not treat this touch milestone as evidence that the game is playable.

## UIKit touch overlay progress — 2 December 2026

- **Committed:** transparent UIKit `S2TouchOverlay` is attached above the Metal surface while gameplay is active. Legacy MetalView finger handling is removed, preventing duplicate touch delivery.
- **Implemented in source:** native hit-pick, stable-origin snapshots, navigation pan, selected UI scrolling, two-finger camera gestures, pinch-to-single-finger continuation, and cancellation/release safety.
- **Build gate:** Codemagic syntax-check now includes both `S2NativeTouchBridge.m` and `S2TouchOverlay.m` with `-Wall -Wextra -Werror`. This is configured but not yet verified by a run.
- **Not yet APK-equivalent:** target picker, long press, held capture, Build/Buy object placement/rotation/height/fill, catalog drag/fling, floor/time/chooser gestures, text input, three-finger chords, gamepad/stylus and full HUD overlay.
- **Not verified:** no Codemagic compile result, full engine link, iPhone install, or gameplay test has been recorded. The 16 KiB host / 4 KiB guest memory-protection blocker remains open.

## Native world-target picker progress — 2 December 2026

- **Source audited:** exact Android `TouchLayer` → `GameActivity.nativeTouchTargets` / `nativeTouchConfirmTarget` → `WorldTargetMenu` flow and C ABI in the pinned upstream source.
- **Committed in iOS branch:** native bridge wrappers for world target discovery/confirmation; UIKit multi-target menu with scrollable choices and connector lines; direct-confirm fast path for one target; stale-origin validation; original default radius (16); no blind click when native target discovery returns no candidates.
- **Build gate configured:** `codemagic.yaml` now syntax-compiles `S2NativeTouchBridge.m`, `S2TouchOverlay.m`, and `S2WorldTargetMenu.m` against the iOS 16 SDK with `-Wall -Wextra -Werror`.
- **Not yet verified:** no Apple SDK compile, Codemagic run, or on-device target-selection test. The menu and bridge are source-implemented only.
- **Still missing:** configurable target radius, long press, held-button capture, Build/Buy preview/placement/rotation/height/fill, catalog drag/fling, floor/time/chooser gestures, native text editing and remaining APK overlay controls.

## Long-press and held-input progress — 2 December 2026

- **Implemented in source:** 450 ms cancellable long-press timer; movement / second-finger cancellation; UI right-button action; world held-left capture and drag; HOLD_BUTTON held press with release anchoring; release/cancel safety.
- **Source parity exclusions:** PIE_ITEM does not long-press. MORE_BUTTON is prevented from accidental click behavior, but testing-cheats action is not yet connected. Catalog-info and Build fill-arm callbacks remain missing.
- **Verification:** not yet compiled by Apple SDK/Codemagic and not tested on device. The Codemagic syntax gate already includes `S2TouchOverlay.m`, but no successful run exists for this commit.
- **Next:** port native catalog-info / cheats callbacks only after confirming their exact iOS bridge API; then Build/Buy preview, placement and object manipulation.


## Build/Buy native bridge checkpoint — 2 December 2026

- Added iOS bridge declarations/implementations for native object preview, catalog item info, catalog clear request, height-capability query, rotate, height, and room-fill commands/status. These call the existing native APIs from `sims2_settings.h`; command status uses the shared `s2_touch_slider_status` receipt.
- Routed Android-equivalent 450 ms long-press on a Build/Buy catalog thumbnail (native pick kind includes UI + catalog bit) to `s2_touch_catalog_info` instead of the generic right-click path.
- Source-level change only. No Apple SDK compile, Codemagic build, or device verification has been completed for this checkpoint.
- Still not implemented in iOS overlay: full catalog drag-to-world preview lifecycle, explicit place/cancel/rotate/height controls, fill-arm gesture, and testing-cheats action. Do not mark Build/Buy parity complete.

- Follow-up correction: rotate/height/fill coordinates now use the logical input dimensions for the shared letterbox transform, and pending command receipts preserve Android's serial-in-high-word fallback while the native operation is still pending.


## Build/Buy interaction checkpoint — 2 December 2026 (continued)

- Added a native UIKit Build/Buy control cluster: object cost, rotate, place, cancel, and raise/lower controls. Controls are visible only for the original Build/Buy object tool (token 2); Place/Rotate/Height require a current, validated preview. Height controls follow the native height-capability query and repeat while held, with context/tool/game-size/layout-epoch guards.
- Ported the Android object-preview lifecycle: selecting a world point with object tool 2 enters native preview; dragging a catalog item starts a catalog click and tracks the selected object into the world when the native tool transitions to token 2; preview position follows the finger; Place emits a short left-button click, Cancel sends Escape plus the native clear-catalog command.
- Ported Build fill-arm long-press for build tool token 3 when native fill kind is FloorPattern or Wallpaper. Release submits the existing fill-room command; a second pointer disarms it. VoiceOver announcements report arm/cancel.
- Rotate, height, and fill commands use the shared native receipt/status path. Their point conversion now receives the actual UIKit viewport dimensions, preserving the original Android letterbox mapping on non-matching aspect ratios.
- **Source status:** implemented and committed. **Verification:** no Apple SDK compile, Codemagic run, or iPhone 12 test has yet been observed. Catalog drag depends on the game switching to native tool token 2 after the catalog click; this must be validated in a live build. Testing-cheats long-press callback remains outstanding.


## MORE_BUTTON / testing-cheats parity audit — 2 December 2026

- Rechecked the pinned Android TouchLayer.java: a stable 450 ms long press on MORE_BUTTON consumes the gesture and calls GameActivity.touchCheatsRequested(). It does not send a mouse button event. The ordinary short tap remains the normal click path.
- Rechecked GameActivity.java: showCheats() blocks gameplay input, snapshots context/game-size/layout epoch, requests the native cheat catalog asynchronously, and renders grouped native command rows plus a console. Dismissal cancels any queued native request and restores input only if the snapshot is still current.
- The upstream android/host/sims2_cheats.c already implements the cheat registry, command execution, receipt/status, row retrieval and cancellation. Android accesses it through JNI methods nativeCheatsRequest, nativeCheatsStatus, nativeCheatsRows, nativeCheatsCancel, and nativeTestingCheats.
- iOS currently suppresses MORE_BUTTON long press in S2TouchOverlay.fireLongPress; this is intentionally not treated as implemented. The iOS bridge does not yet expose the cheat request/status/rows/cancel C interface, and the UIKit overlay has no grouped cheat catalog/console.
- Required next implementation: expose a platform-neutral C interface from the pinned cheat module (without depending on JNI), add guarded iOS bridge wrappers and receipt/row copying, then add a UIKit catalog/console with context/game-size/layout-epoch validation and cancellation. Only then wire MORE_BUTTON long press to open it. Do not replace this with a generic click or a placeholder menu.
- Verification: source audit only. No iOS SDK compile, engine link, or device test has been run for this feature.


## Native testing-cheats bridge foundation — 2 December 2026

- Added an idempotent step to tools/ios_patch_upstream.py that exposes a platform-neutral C ABI from the pinned upstream android/host/sims2_cheats.c: request UTF-8 command/catalog, poll serial status, cancel queued request, query testing-cheats state, enumerate rows, and copy an individual row into caller-owned storage. All row access is serial/state checked and copied while holding the native cheat mutex; UIKit never receives pointers owned by the native registry.
- Added matching declarations to the generated upstream sims2_cheats.h and iOS-facing wrappers/declarations in ios/renderer/S2NativeTouchBridge.h/.m. Android JNI exports remain intact.
- The same patch now enables the existing original testingCheats boolProp sampler in iOS gameplay contexts; the pinned source had wrapped that call in __ANDROID__, which otherwise left the native testing-cheats state stale on iOS.
- This is a backend/bridge foundation only. There is still no UIKit cheat catalog/console, no long-press callback wiring, and no verified Apple SDK compile or runtime test. The next step is to port the Android catalog/group/console lifecycle, input blocking, and stale-context cancellation before enabling MORE_BUTTON long press.
- Source changes are committed; the Codemagic workflow and device verification have not run.


## iOS testing-cheats catalog / console UI — 2 December 2026

- Implemented the UIKit cheat surface in S2TouchOverlay. A 450 ms MORE_BUTTON long press now opens a modal in-overlay panel; ordinary short tap remains the existing mouse click path. Opening requires the original touch context, game-size and layout-epoch snapshot to remain current.
- The panel requests the original native cheat registry asynchronously, polls the serial receipt, reads rows through the copied-row bridge, sorts commands and groups them using the eight category rules from pinned Android CheatCommands.java. It includes the original testingcheatsenabled fallback shortcut, group navigation, command help, free-form console, Execute, Return-to-execute, and Close.
- While visible, the panel owns the overlay hit surface and restores the previous accessibility-hidden state on close. It cancels a queued native cheat request on dismissal/cancellation and drops stale UI work when context, game size or layout epoch changes.
- This is an iOS UIKit adaptation of the Android catalog/group/console lifecycle, not pixel-identical Android AlertDialogs. Russian localization and gamepad input routing are not ported; UI copy currently uses English. The native testing-cheats state accessor is exposed but not yet shown as a live checkbox in this panel.
- Source-level checks: Objective-C braces and parentheses balanced; required UI, long-press, async status, copied-row, cancellation and epoch-guard symbols present. These are static checks only.
- NOT VERIFIED: Xcode/iOS SDK compile, generated upstream patch execution, native link, live catalog retrieval, cheat execution, VoiceOver on device, and iPhone 12 layout/performance. Do not mark game playable or this feature fully validated.


### Cheat command owner-fence audit — 2 December 2026

- Rechecked pinned upstream `sims2_touch.c`: `S2_UI_CHEAT` is an accepted UI command and is dispatched from the existing input-owner pump to `s2_cheats_owner(command_value, win_manager)` under the saved guest register context. The iOS bridge therefore queues work through the original owner-thread fence rather than calling guest VM functions from UIKit.
- Rechecked `ios_build_host_objects.py` and `ios_source_manifest.py`: the host-object builder compiles host sources classified `reuse` or `adapt`; `sims2_cheats.c` is not in the explicit exclusions, and the iOS patch runs before this compilation. The Android JNI block is excluded by the absence of `__ANDROID__`; the platform-neutral C API remains available.
- This confirms source/build-pipeline wiring only. It does not prove that the generated patch runs cleanly, that the C object compiles, or that the final engine links.


## Android source deep-audit gate — 2 December 2026

- Added `ANDROID_SOURCE_DEEP_AUDIT.md`, a pinned-source inventory comparing Android launcher/import, runtime overlay, native startup, touch/input, gamepad, save/recovery, audio, renderer/texture and settings systems against the current iOS branch.
- **Build hold remains in effect.** Confirmed P0 issue: the shared `main.c` weak `void_android_screen_size()` fallback returns zero; Android's implementation lives in `android_main.c`, which is excluded from iOS. No iOS screen-size provider is wired into `s2_settings_init()`, whose current defaults are 2780×1264. Add a live CAMetalLayer drawable-size bridge before build.
- Corrected the game-data contract: user-imported Legacy data requires `Base/TSData/`, `EP9/TSData/` and the `globalProps.xml` marker. The executable and `ijl15.dll` are supplied by the APK-owned runtime overlay, not listed as imported-folder requirements. The Codemagic script currently extracts the APK runtime archive and bundles it in the iOS app; the README statement that the app does not bundle EA game files needs correction / an explicit distribution decision.
- Additional high-priority gaps: import crash recovery and free-space preflight; DXT/BC texture compatibility; text-field editor; neighborhood backup/recovery; app lifecycle pause/resume; GameController adapter; target-radius/touch settings and game-tools menu; session logging.
- No source implementation changed during this audit except this documentation. No Xcode compile, native link or iPhone runtime test was run.

- Follow-up source check of `android/render/s2r_vulkan.c` confirmed the BC1/2/3 path is enabled only when the device advertises and samples each BC format; missing DXT formats are explicitly expected to use the launcher-generated selective ETC2/ASTC cache. The iOS tree includes cache readers but no matching scan/conversion workflow. Treat DXT fallback as a confirmed P0 integration dependency, not just an optional optimization.


### Native startup/lifecycle audit correction — 2 December 2026

- Corrected the initial deep-audit note: `AppDelegate.m` already defines a strong `void_android_screen_size()`; it was wrong to state that iOS had no provider. The callback currently reads `UIScreen.mainScreen.bounds * scale` and forces landscape. It is not connected to the active `CAMetalLayer.drawableSize`, and no live resize propagation is established. This remains a P0 integration issue, but it is a dimension-source/timing mismatch rather than a missing callback.
- `audio_unit.m` does observe app resign/active and audio interruptions/routes, but those observers only pause/reopen RemoteIO. No iOS game-session safe-point pause/save/resume protocol is present in `RootViewController.m` / `AppDelegate.m`. Audio pausing must not be mistaken for simulation or save safety.
- Startup call order and the game/runtime/data directory contract are now documented in `ANDROID_SOURCE_DEEP_AUDIT.md`. The engine runs on a utility thread; normal return and guest ExitProcess containment are source-wired but runtime behavior and renderer-failure teardown remain unverified.
- No implementation code changed. Full engine build remains held pending the P0 gates, including the separate 16 KiB host / 4 KiB guest memory-protection blocker and DXT cache compatibility.


### Phase 3 audit — save safety, import recovery, texture fallback (2 December 2026)

- Android `NeighborhoodBackup.java` is a generation-based, manifest/lock/session-marker backup with interrupted-copy handling and reverse-delta rotation. `NeighborhoodRecovery.java` records the failed profile/neighborhood and offers targeted package or neighborhood recovery. No equivalent backup/recovery implementation is present in the inspected iOS app target. Classify as P1 before sustained/public play; P0 before asking users to trust valuable saves.
- iOS `performImportFromURL` uses staging and a previous folder, but startup does not reconcile interrupted `Game.importing` / `Game.previous` swaps. No free-space preflight or visible progress/cancel is present in the inspected import flow. Upgrade this to P0 import reliability before first integrated build.
- **Correction to the Phase 1 DXT note:** Android's converted ETC2/ASTC cache is an acceleration/memory optimization, not the only rendering path. `s2r_core.c` / `s2r_texcache.c` provide RGBA8 decode fallback when a cache entry/storage is unavailable. P0 is proving a working native-BC, cache, or decode path for DXT1/3/5 on iPhone 12; the selective converter/cache is P1 performance/memory work and should reuse upstream `s2texconv` / `s2tc.h` rather than be rewritten.
- Android `SessionLog.java` rotates logs and records prior native crashes, low-memory exits and ANR traces. iOS has no matching session manager/UI in the inspected target; classify as P1 QA support.
- No implementation code changed. Full engine build remains held, especially by the separate 16 KiB host / 4 KiB guest memory-protection blocker.


## iOS import recovery and storage preflight — 2 December 2026

- **Implemented in source:** launcher startup now reconciles interrupted import swaps before enabling Start. A marker-verified installed `Game` wins; otherwise a verified `Game.previous` is restored; if neither exists, a fully verified `Game.importing` or `Game.normalized` tree may be recovered. Incomplete/unverified staging is discarded. The previous import is retained until the newly installed destination passes final verification.
- **Implemented in source:** folder imports estimate recursive file size; ZIP imports use ZIPFoundation's uncompressed entry sizes (subject to the same entry/expanded-size safety ceilings as extraction). When the destination volume reports available capacity, import requires the estimated bytes plus a 512 MiB reserve. Unknown capacity is not treated as zero; failed folder-size enumeration is treated as an unknown/maximum estimate rather than undercounted.
- **Scope:** this is a local user-data import path. It does not ask the user to upload game files to CI and does not change the original Android game-data contract.
- **Not verified:** no Apple SDK compile, unit test, interrupted-import fault-injection, provider-backed folder/ZIP test, or iPhone 12 run has been executed. Free-space reporting varies by document provider/filesystem; where capacity is unavailable the app proceeds without a capacity rejection. Progress/cancel and Android-equivalent archive mounting remain outstanding.


## DXT1/3/5 renderer fallback audit — 2 December 2026

- **Upstream behavior verified at pinned commit:** Vulkan queries per-format sampling support for BC1/BC2/BC3 and reports the supported mask through `s2r_set_native_support`. `s2r_image_describe` uses BC storage only for formats the backend reports as natively sampleable. Otherwise the D3D9 format table selects RGBA8 and `d3d_format_convert` decodes DXT1, DXT3 and DXT5 blocks on CPU before upload. This is the compatibility path required when MoltenVK/iPhone GPU does not expose BC sampling.
- **Important iOS-specific hazard found:** the shared S2TC cache is optional and Android's `d3d9_texcache.c` dynamically loads `libs2texconv.so` for cache-miss level encoding. That Android shared library is not part of the iOS app. If an imported game folder contains an Android-generated `port_textures/textures.s2tc`, using it on iOS could select converted storage for a texture and then fail to encode a missing mip/rect, leaving incomplete texture contents. A simple “RGBA fallback exists” statement was therefore insufficient when a cache file is present.
- **Implemented in iOS patch:** `tools/ios_patch_renderer.py` now compiles `d3d_texcache_open()` to return no cache under `VOID_IOS_APP`. This deliberately ignores any Android S2TC cache and forces the normal DXT1/3/5-to-RGBA8 decode/upload route on iOS. No proprietary game files or converted cache are required, and the imported game tree remains unchanged. This is a correctness-first baseline; it uses more GPU memory/bandwidth than ETC2/ASTC cache blocks.
- **Not verified:** the patch has not yet run in Codemagic, no iOS SDK compile of the patched cache path has been reported, and no visual sample test or iPhone 12 GPU capability/runtime test has run. The Android converter is not being ported in this step; an Apple-native converter/cache is an optional later optimization, not a launch prerequisite if RGBA fallback works.


## Import recovery data-preservation hardening — 2 December 2026

- **Additional source fix:** startup recovery no longer deletes an existing `Game` directory merely because its Legacy marker check fails. If a verified previous/staging import must be restored, the unverified existing tree is first moved to a collision-safe `Game.unverified[.N]` quarantine path. If the replacement move fails, the code attempts to put the quarantined tree back. If no verified replacement exists, the unverified tree is left in place and is not offered as launch-ready.
- This prevents the recovery routine itself from destroying a possibly recoverable user import. The quarantine behavior is source-reviewed only; filesystem fault-injection and device testing remain outstanding.


## Latest renderer texture finding — 2 December 2026

- **DXT fallback source path: VERIFIED.** Pinned upstream `d3d9_format.c` maps DXT1/3/5 to CPU block decode into RGBA8; DXT2/4 alias DXT3/5 decode. `s2r_texcache_upload` falls back to the normal RGBA path when ETC2/ASTC cache/storage is unavailable. No Apple BC/S3TC support is required for correctness.
- **iOS build inclusion: SOURCE-VERIFIED, LINK UNVERIFIED.** `ios_build_renderer_objects.py` compiles `d3d9_format.c`, `d3d9_texcache.c`, and `s2r_texcache.c`; the full-engine script consumes the renderer report and force-loads `libS2Engine.a`. The current full-engine link has not been proven successful.
- **Device rendering: UNVERIFIED.** No iPhone 12 texture render/readback, visual parity, performance, memory, or thermal test has been completed.
- Decision: do not make texture-cache generation a P0 gate. Preserve RGBA8 decode as the compatibility baseline; treat ETC2/ASTC cache as an optional optimization.

Next: validate DXT1/3/5 on the actual iOS GPU with deterministic edge/alpha test textures, then measure cache-on/cache-off performance on device.



## Phase 5 update — iOS neighborhood backup baseline (2 December 2026)

- **Committed:** `S2NeighborhoodBackup.h/.m`; added to XcodeGen target; wired before/after `void_game_main` in `RootViewController.m`.
- **Implemented:** save-root inventory and staging snapshot; rejects symlinks/non-regular files; verifies path/type/size/mtime inventory; retains current + previous generation; recovers interrupted rotation when current is absent; atomically publishes `running` / `clean` marker with fsync and rename; holds last backup after unclean or invalid marker.
- **Safety behavior:** if marker cannot be made durable, game launch is blocked. If backup copying fails, the existing generation is retained and play may proceed. Nonzero game exit leaves session marked running.
- **Not parity:** no resumable/incremental delta algorithm, content-hash manifest, restore UI, targeted neighborhood recovery, progress/cancel, low-space estimate, or background save quiescence yet.
- **Verification: UNVERIFIED.** No Apple SDK compile, Codemagic execution, interruption tests, or device save test. Native `files.c` marker inclusion and path agreement with iOS data root still require full-engine runtime verification.

Next: compile the target, test crash/rotation cases, then implement manifest-backed restore/recovery. The 4 KiB guest-page / 16 KiB host-page memory-protection issue remains a separate critical runtime blocker.


## Save marker authority correction — 2 December 2026

- **Critical correction committed:** iOS no longer writes `state=clean` just because the game process returns exit code 0. Upstream `android/host/files.c` owns this state and only publishes clean after a successful whole-save transaction with no pending writes or writable mappings.
- The iOS wrapper now preserves the native marker; if it is not already clean at exit, the session remains unclean. This avoids falsely certifying an incomplete save.
- Source audit confirms the marker path and exact `state=running|clean` format match. The host manifest generator selects upstream host C files via the pinned `host_sources()` glob; `files.c` is not explicitly excluded. Final compile/link and runtime proof remain outstanding.
- Commit: `bc63f9a` — preserve native save tracker clean-state authority.
- **Still unverified:** native `files.c` inclusion in the final engine, path agreement at runtime, successful save-state transitions, and recovery after actual process termination.



## Phase 6 — guest memory protection architecture gate

- **P0 blocker remains open:** guest pages are 4 KiB; Darwin hosts may use 16 KiB host pages (actual iPhone 12 page size has not been measured); direct lifted `MEM*` pointer accesses bypass per-guest-page metadata checks; the current fault handler is crash-only.
- Decision: pursue complete lifter instrumentation into checked guest load/store helpers as the correctness-first path. A partial `MEM*` macro or generic scalar-emitter-only rewrite is explicitly insufficient because stack, REP/string, SIMD, x87, bit operations and bulk helper paths also access guest memory.
- Mach exception emulation is not selected without a separate ARM64 instruction decode/restart/concurrency design. Assuming 4 KiB host pages is not acceptable for iPhone support.
- Next: build a machine-checkable emitter-family inventory and a narrow checked-access prototype. Required tests: cross-page and unaligned widths, mixed read/write/no-access/guard permissions, SIMD/x87 widths, REP/bulk operations, concurrent threads, and performance comparison on a 16 KiB host.
- No fix or gameplay claim is made yet. Audit decision documented in `ANDROID_SOURCE_DEEP_AUDIT.md`.



## Phase 7 — complete lifted guest-memory emitter inventory

- Added `GUEST_MEMORY_ACCESS_AUDIT.md` against upstream `3bebe11e` and pcrecomp submodule `904ac312`.
- Confirmed main Legacy lift path: `lift_sims2.py → liftlib.CheckedLifter → pcrecomp lift32.Lifter + project sse_ext`. The separate pcrecomp `lift32_cpu.py` translator is not the main Sims 2 Legacy generated-code path.
- Inventory includes generic widths, MMX, stack/control flow, REP MOVS/STOS/LODS, CMPS/SCAS, SSE/SSE2, custom SSE extensions, x87 80-bit/environment, and raw runtime vector/x87 helpers.
- Critical bypasses: host `memmove`, `memset`, direct x87 pointer casts, `fp_ld80/fp_st80`, `xmm_ld/xmm_st` raw memcpy, and custom 28-byte x87 environment clearing. Generic `MEM*` changes alone are insufficient.
- Corrected severity wording: this is an exact guest-protection limitation. The 16 KiB host PTE intentionally unions sibling permissions while page metadata remains exact; this is not proof every guest access crashes. The runtime detects the actual host page size; iPhone 12 device measurement remains unverified.
- No implementation patch applied. Next implementation gate is a checked-access runtime API + lifter integration covering all inventoried families, followed by cross-page/mixed-permission/REP/x87/SSE/concurrency tests.
- Inventory commit: `475c2e8`.



### Phase 7 follow-up — reuse VM metadata checker, define fault policy

- Found existing `void_vm_readable/writable` wrappers over `range_access` in upstream `memory.c`. They validate the complete 4 KiB guest-page range and stored protection, including 32-bit overflow, but currently do not make check + transfer atomic against concurrent VM mutations.
- `core.c:on_signal()` is crash logging + signal re-raise; `void_fault_guest()` only maps host addresses to guest VAs for diagnostics. No proven guest Win32 access-violation dispatch/restart path was found.
- Checked access must reuse the existing page metadata, synchronize validation + copy against protect/decommit/map operations, and define fail-closed guest-fault behavior. Until Win32 AV dispatch is implemented, fail-closed termination with precise diagnostics is safer than silent access through a coarsely permissive host PTE.
- Details appended to `GUEST_MEMORY_ACCESS_AUDIT.md`. No source runtime patch or build claim.



## Phase 8 — checked guest transfer prototype

- Updated `tools/ios_patch_upstream.py` to add four VM-locked host APIs to the ephemeral pinned upstream checkout: checked read, write, overlap-safe move, and fill.
- Each API holds the existing `vm_lock` across 4 KiB page-metadata validation and the actual transfer, synchronizing against VM protection/decommit/release/file-map operations that use the same lock.
- The functions are not yet connected to generated code, do not yet dispatch guest access violations, and have not been compiled or runtime-tested. They are a prototype, not a completed memory-protection fix.
- Corrected earlier wording: no iPhone 12 host-page measurement has been performed. Darwin may expose 16 KiB pages; the runtime discovers `_SC_PAGESIZE` and source behavior must be validated on target hardware.
- Commit: `17edddf` — add checked guest-memory transfer primitives to the Darwin patch generator.
- Next: test and integrate the primitives into every emitter family, then design guest-fault semantics and benchmark global VM-lock contention.



## Phase 9 — scalar checked-access emitter integration

- Darwin patch generator now patches the pinned upstream `tools/liftlib.py` `CheckedLifter` generic scalar operand formatter to emit checked read/write calls carrying the lifted instruction PC.
- Unsupported scalar store widths now emit a lift trap rather than the vendor formatter's silent 32-bit fallback.
- The custom computed-RET stack read and project sequential REP-MOVS override are also routed through checked helpers.
- Runtime failure is fail-closed with PC, guest VA, width and read/write direction diagnostics; this is not Win32 SEH emulation.
- Still bypassed: PUSH/POP macros, indirect control-flow direct MEM32 paths, vendor REP MOVS/STOS/LODS/CMPS/SCAS, SSE, x87, and project SSE raw memory copies. POP-to-memory requires its own lowering because the new read expression is not an lvalue.
- No generator run, compile, unit test, link or device validation has been performed. Do not treat mixed checked/unchecked access as a completed 16 KiB fix.
- Commits: `b40c782` scalar runtime accessors; `81bbe33` generic scalar lifter integration; `c147e70` custom computed-RET and REP-MOVS integration.
- Next: handle stack PUSH/POP and indirect control-flow accesses with instruction-PC-aware lowering, then string and vector/x87 emitters. Add automated generated-C audit that rejects raw guest-address dereferences in iOS output before claiming coverage.



## Phase 10 — checked stack macro integration

- The Darwin patch generator now patches upstream `android/runtime/recomp_types.h`: `PUSH32`, `POP32_VAL`, `PUSH16`, and `POP16_VAL` route through checked scalar accessors. `PUSHAD`/`POPAD` inherit the checked operations.
- Stack pointer updates occur after the transfer succeeds. These legacy macro diagnostics currently use PC=0 because the macro interface does not carry the instruction address.
- Still not covered: indirect CALL/JMP direct MEM32 paths, vendor REP STOS/LODS/CMPS/SCAS, SSE, x87 and raw SSE extension memory copies. No generator execution, compile, tests, link or device run has been performed.
- Commit: `a7bc09b` — route guest stack macros through checked transfers.
- Next: indirect control-flow reads and remaining string emitters, then vector/x87 accessors and a generated-C raw-access audit.



## Phase 11 — indirect control-flow checked reads

- Darwin patch generator now patches the pinned pcrecomp `tools/lift/lift32.py` indirect memory CALL and computed JMP emitters to use `CheckedLifter._fmt_mem_read()`.
- These control-flow target reads now carry the active instruction PC and use checked page-metadata validation.
- Exact-match guards fail the source preparation step if the pinned emitter source has drifted.
- No source generation, compile, test, link or device validation has run. REP STOS/LODS/CMPS/SCAS, SSE, x87 and SSE-extension raw accesses remain outstanding.
- Commit: `6fc8240` — route indirect CALL and computed JMP memory targets through checked reads.
- Next: string emitters (including bulk REP paths) with x86 direction/partial-progress semantics; then SSE/x87 helpers and automated generated-source audit.



## Phase 12–14 — remaining guest-memory emitter coverage (source-only)

- Added per-element checked MOVS/STOS/LODS and CMPS/SCAS lowering. REP updates ECX and ESI/EDI after each successful element, honors DF, preserves sequential overlap behavior, and avoids bulk copies that cannot represent partial progress. Unsupported address-size and FS/GS segment overrides trap explicitly.
- Patched the separate SSE/SSE2 lifter for scalar lanes and MXCSR; central 128-bit XMM load/store helpers now use checked byte transfers.
- Patched project SSE extensions and MMX memory operands, including PMOVZX raw copies, PEXTRB/PINSRB/PINSRW, MOVDDUP, x87 environment, and FISTTP paths.
- Patched x87 scalar float/double/integer and 80-bit paths, FISTP qword, arithmetic sources, status/control words, plus bit-test, XLAT, patch-site, far-pointer, DOS RET and project IAT tail-jump bypasses.
- Added arbitrary-width checked byte read/write/fill helpers and generated-runtime declarations. Report manifest now includes all patched lifter/runtime files.
- **Not verified:** the patch generator has not been executed against the pinned upstream checkout; no generated-C scan, compiler build, test suite, link, or device run has been performed. This is not proof of complete coverage. Guest faults remain fail-closed termination rather than Win32 SEH; global VM-lock contention/performance remains unmeasured.
- Commits: `faa2c84` REP/string lowering; `6ceb934` byte/SIMD/x87 helpers; `7949c04` x87 lowering; `7cec4b9` SSE and x87 tail lowering; `cfcaf9d` SSE extension/MMX; `4fd6639` scalar special cases; `dd97215` RET block correction; `47dbdd9` far-pointer anchor correction; `f2c04e2` newline handling; `39a06fe` SSE patch ordering; `974d390` x87 duplicate patch removal; `d18f52b` patch report manifest; `39afcc0` x87 qword anchor correction; `ccd616f` custom IAT tail-jump patch; `397becb` x87 arithmetic source reads; `593373d` FISTTP stores.
- Next mandatory gate: run `tools/ios_patch_upstream.py` on the exact pinned source, fix any anchor/runtime-generation failures, inspect the resulting diff, then run a generated-C audit that rejects unchecked guest pointers before compiling. Only after that can memory coverage be marked verified.



## Phase 15 — fail-closed generated-source validation

- The Codemagic full-engine build now runs `py_compile` on the Darwin patch generator before applying it, then syntax-checks the patched pinned lifter modules immediately afterward.
- `ios_prepare_generated_bundle.py` now scans all generated guest C sources and rejects any remaining raw `MEM8/16/32/64(...)` or `ADDR(...)` access. It prints file/line diagnostics and blocks bundling when any unchecked path remains.
- This is an intentional fail-closed gate; it has not run yet. It may expose additional direct emitters that need conversion. The scanner removes C comments and string literals while preserving line numbers.
- Commits: `b592da4` build syntax checks; `fcfb810` initial scanner; `abf1b44` scanner regex correction.
- Current state remains UNVERIFIED until Codemagic executes the patch generator, Python syntax checks, generated-C audit, native compile and full link. No IPA/playability claim.



## Phase 16 — scanner hardening and current build gate

- Hardened the generated-C audit lexer to ignore C comments and string literals while preserving line numbers; it still rejects raw guest `MEM*` and `ADDR` operations in lifted C.
- The full-engine Codemagic workflow is configured to trigger on pushes to `work/ios-renderer-link-audit`. This branch has received the updated build script and audit gate, but I cannot read or trigger the Codemagic account's build state from the available connected services in this session.
- Commits: `65282c5` initial string/comment stripping; `a3585c0` corrected C lexical scanner; `3d92569` audit documentation; `fe6959f` status update.
- **Current milestone: source integration drafted; execution gate pending.** The port is not finished until Codemagic reports the patch generator and syntax checks pass, generated-C audit returns zero raw accesses, the native engine links, the IPA is produced, and an iPhone 12 runtime test succeeds.



## Phase 17 — patch-generator preflight corrections and CI reactivation

- A fresh static review found four invalid escaped `Path.write_text(newline=...)` arguments and one unexpected top-level indentation in `tools/ios_patch_upstream.py`. Corrected all five before attempting a build.
- The previous run #183 failure is now correctly attributed to the old mmap-hint probe at commit `20271c98`; the current probe at this branch head uses `mach_vm_allocate(VM_FLAGS_FIXED)` and separately records the expected mmap-hint behavior. The failed run did **not** test the corrected Mach reservation probe.
- Added push triggering to the branch's upstream audit workflow and allowed this branch in the default-branch workflow's branch filter. The Codemagic full-engine workflow already has a push trigger for this branch.
- Commits: `9752fe3` generator syntax/runtime corrections; `4fc2411` branch audit push trigger; main workflow allowlist commit `f0c5cbc`.
- Next gate: inspect the newly triggered audit/full-engine run. Required pass evidence is patch generator completion, Python syntax checks, generated-C raw-access audit, iOS ARM64 engine compile/link and an unsigned IPA. No such new run result is asserted yet.



## Phase 18 — iOS VM compatibility and audit pass

- Fixed the iOS SDK incompatibility: `mach/mach_vm.h` is unavailable on iOS. The iOS host now uses `mach/vm_map.h` with `vm_allocate`, `vm_protect`, and `vm_deallocate`; macOS retains `mach_vm_*`.
- Corrected the iOS ARM64 guest window base from the upstream 128 GiB default to 32 GiB, because the old base exceeded the iOS ARM64 user VM ceiling. Android and macOS retain the original default. The 4 GiB span now occupies 32–36 GiB.
- Added an iOS SDK compile probe for the vm_map APIs and updated the Darwin fixed-window probe to test the 32 GiB base.
- **GitHub Actions run #213 PASS** (`a26a7eec`): renderer and glslang builds PASS; unsigned UIKit launcher IPA build/upload PASS; iOS SDK probes PASS; selected host source compile PASS including `android/host/memory.c`; combined symbol audit PASS; 16 KiB Darwin exact 4 GiB fixed-window probe PASS.
- The launcher smoke build uses `S2_IOS_LAUNCHER_ONLY=1` and no-op touch-bridge stubs solely for the launcher-only link. Codemagic full-engine build leaves this macro undefined and compiles the real native touch bridge.
- **Still not done:** GitHub audit steps for private game-source generation and final native engine link were skipped. No full Sims 2 engine link, final game-enabled IPA, or iPhone runtime test is verified yet. Codemagic full-engine pipeline must complete those gates.
- Key commits: `a01d893` iOS vm_map API path; `c554c52` scope mmap result to non-Apple; `5050bbf` iOS 32 GiB guest base; `a26a7ee` fixed-window probe base; `11f3e55` report policy clarification.
- Draft integration PR: #4, “WIP: Sims 2 iOS renderer, checked guest memory and engine integration”.



## Phase 19 — guest-window range guard verified

- Added a compile-time guard in patched `recomp_types.h`: for `VOID_IOS_APP`, guest base + 4 GiB span must remain at or below the iOS ARM64 user VM ceiling. The standalone iOS SDK probe also asserts the 32 GiB base + 4 GiB span is within that limit.
- **GitHub Actions run #218 PASS** (head `c4f9c852`): launcher-only unsigned IPA build PASS; renderer/glslang build PASS; iOS vm_map API probe PASS; selected host source compile PASS including patched `memory.c` and guest-base range guard; combined symbol audit PASS; exact 4 GiB fixed reservation probe at 32 GiB on a 16 KiB Darwin host PASS.
- Full generated Sims 2 guest source generation, engine archive link, app link with real engine bridge, final game-enabled IPA and iPhone runtime are still not verified. The audit workflow deliberately skips private game-source generation and final link. The Codemagic full-engine push workflow is configured for this branch; its completed build result remains the next required evidence.



## Phase 20 — restore Android Legacy runtime import contract in iOS documentation

- Re-audited the pinned `android/port.json`: the Legacy player-import contract is `Base/TSData/`, `EP9/TSData/`, and non-empty marker `EP9/TSData/Res/Config/globalProps.xml`. It does **not** require the player to import `Sims2EP9.exe` or `ijl15.dll`.
- Verified iOS `RootViewController.verifyGameAtRoot:` uses the same three checks and does not request EXE/DLL from the player. The app's separately installed pinned runtime overlay supplies those runtime files, matching the Android APK-owned overlay architecture.
- Corrected `ios/App/README.md`, which previously contradicted the implementation and told users to import EXE/DLL. Documentation now clearly separates player-owned game data from app-owned port runtime resources and states that launcher-only IPA is not a playable game build.
- **Source verified:** importer contract and documentation aligned. No new native build or device test is implied by this documentation change.



## Phase 21 — native iOS GameController adapter (source added; compile pending)

- Added `S2GamepadController.{h,m}` using `GameController.framework`, and linked the framework/source in the XcodeGen project.
- Wired adapter start after runtime install and neighborhood-session preparation; stop on game exit or renderer failure. The virtual pointer is drawn inside the existing touch overlay and does not intercept finger input.
- Implemented Android-reference mappings for left-stick pointer, right-stick camera, shoulders, triggers, stick-click modifiers, A/X clicks, B/Menu Escape, Y key, D-pad scrolling, and controller hot-plug/app-active state.
- Added a strict iOS SDK syntax check for the new controller source to the Codemagic upstream audit workflow.
- Known initial differences: one active controller only; shoulders currently turn camera rather than rotate Build/Buy preview; Start/Select settings/help UI is not yet mapped. See `IOS_GAMECONTROLLER_AUDIT.md`.
- **Status: source implemented, not yet compile-verified or device-tested.** GitHub Actions/Codemagic builds triggered by the latest branch pushes are the next gates.


## Phase 22 — launcher build verified; controller compile fixes and import hardening

- GitHub Actions run **#235 PASS** (`a1c6b90f`): renderer/MoltenVK/glslang build PASS; unsigned UIKit launcher Xcode build PASS; audit job PASS for iOS API probes, Darwin host objects, symbol audit, guest-memory source compile and exact 4 GiB / 16 KiB-host-page reservation probe.
- The Xcode launcher build compiled `S2GamepadController.m` after fixing real SDK errors found in run #234: removed nonexistent `GCMicroGamepad.buttonB`, removed deprecated `controllerPausedHandler`, and explicitly narrowed the native layout epoch to its declared 32-bit parameter.
- Controller events are now serialized onto the main queue and ignored while the app is inactive. Extended-gamepad shoulders rotate a Build/Buy preview when the active context/tool supports it; otherwise they rotate the camera.
- Hardened folder import: reject a symbolic-link root, nested symbolic links, special files, and unreadable entries before copying. ZIP importer already rejects symlinks, traversal paths, duplicate case-insensitive paths and verifies CRC during extraction. The updated folder-import source compiled in the #235 launcher build; no import-on-device test has been run.
- **Still not verified:** full generated Sims 2 C compilation, static engine archive, final game-enabled UIKit link/IPA, import test on device, controller hardware test, save/load test, renderer gameplay, or iPhone 12 runtime. GitHub audit run #235 deliberately skipped private game-source generation and final engine link. Codemagic full-engine result is not available in this audit evidence.
