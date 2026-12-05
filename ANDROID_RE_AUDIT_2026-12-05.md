# Android-to-iOS Reverse-Engineering Audit — 2026-12-05

## Scope and evidence boundary

This is a source-level audit only. No iOS source files, build scripts, or runtime behavior were changed by this audit. No full engine build or new device test was run.

Repositories:
- Android reference: `phys-winner/pc_decomp_ts2`
- iOS port: `NoMood2542/Ts2-ios-port`
- iOS audit branch: `work/ios-nonblocking-touch`, starting from commit `1e11e6185fc41a4e0695b6837c4e5b7b957a82b4`
- iOS full-engine build script currently pins Android source `3bebe11e1067af564a3e43e3b943a6a8ed82413b` (Android 0.4-dev).

## 1. Source pin is behind upstream main

Verified with GitHub compare:
- Pinned: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`
- Current upstream main: `674d45200f63a36e1095e8f4972ebe80c08f1807`
- Upstream main is **2 commits ahead**, with no divergence from the pinned base.
- Commit `7721ffd150492ee2b8126e9c7ff0e85763afaf42` prepares Android 0.4.1-dev; `674d452` updates APK signing-manifest handling.

The iOS build script intentionally fetches the exact 0.4-dev APK and checks out the pinned SHA. Do not simply change the pin: the iOS patch scripts use exact source anchors and must be revalidated against any new upstream revision.

## 2. Renderer differences that directly deserve investigation

The 0.4.1-dev source contains a missing-texture/fixed-function-stage correction absent from the pinned 0.4-dev source:

- New shared helper in `android/host/d3d9_internal.h`: `d3d_ff_stage_enabled(const uint32_t *t, int texture_bound)`.
- It stops the texture-stage cascade only when the active COLOROP arguments actually read a texture that is not bound.
- The helper is used by `android/host/d3d9_ff.c` and `android/render/s2r_ff.c`; `android/render/s2r_draw.c` uses the same rule when reporting the fixed-function stage cascade.
- In the pinned 0.4-dev `s2r_ff.c` and `d3d9_ff.c`, the cascade stops only when `t[1] == 1` (COLOROP DISABLE). It does not account for an unbound texture referenced by an active COLOROP. The iOS renderer builder compiles both `s2r_ff.c` and `s2r_draw.c`, so this upstream delta is in the actual iOS renderer source path, not merely an Android-only Java feature.
- Upstream adds `tools/check_ff_missing_texture.py` to regression-test the behavior.
- The 0.4.1-dev `d3d9_ff.c` changes fixed-function color-op 19 (`MODULATECOLOR_ADDALPHA`) and 21 (`MODULATEINVALPHA_ADDCOLOR`): the RGB expression now includes the relevant alpha term, while stage alpha remains governed by ALPHAOP. The pinned 0.4-dev code instead combines alpha operands into the color-op result. This is a concrete shader-semantic divergence that must be covered by the renderer differential tests.
- The same 0.4.1-dev correction is present in `android/render/shaders/ff.frag`, which is the actual fixed-function shader source compiled into the native Vulkan SPIR-V used by iOS. This is the critical iOS path; updating only legacy `d3d9_ff.c` would not correct the active Vulkan renderer.
- Upstream's `tools/check_ff_missing_texture.py` extracts and compiles the production native and legacy pixel-key builders, then tests active COLOROP arguments, alpha-only use, modifiers, third argument, cascade behavior, and rebinding. This is a strong regression fixture to adapt/run against the exact iOS-pinned checkout before accepting the port.

Why this matters: the observed iOS symptom includes incomplete scene materials/geometry appearance (blue ground and roof-only houses). These upstream changes are plausible renderer-parity candidates, especially missing-texture stage handling. **They are not yet proven to be the cause of the iOS visual defect.** The next step is to compare the exact 0.4-dev and 0.4.1-dev stage state, shader key, generated shader, texture binding, and draw submission for a failing material before porting the fix.

Other 0.4.1-dev changes:
- `d3d9_resource.c` adds cleanup for temporary guest allocations held by locked surfaces, including release-before-UnlockRect.
- `s2r_gles.c` adds/extends GLES FBO and shader/sampler cache diagnostics/cleanup.
- `d3d9_device.c` changes in this diff include Castaway-specific backbuffer sizing; this is not a first-priority Legacy iPhone fix.
- The 0.4.1-dev release also adds memory/heap diagnostics and selected guest-memory cleanup.

Do not blindly port the GLES FBO work into the current iOS Vulkan/MoltenVK path. First establish which renderer path the failing iPhone build actually uses for the affected draw calls.

## 3. Touch/input parity findings

### Android reference behavior

In Android `android/host/android_main.c`, `nativeTouchUiPick` calls `s2_touch_ui_pick`. In `android/host/sims2_touch.c`, that reaches `touch_query`, which:
1. publishes a query request,
2. queues a native owner-thread barrier,
3. waits on a condition variable for the game pump to complete the hit test,
4. has a 500 ms timeout.

Android `TouchLayer.java` invokes this JNI picker from the UI event path, including initial touch classification and relevant drag handling.

### iOS behavior

The iOS branch has an explicit CI-time patch, `tools/ios_patch_async_touch_pick.py`, which adds `s2_touch_ui_pick_begin/poll/cancel` to the pinned native touch source. The UIKit overlay uses the asynchronous path for primary and secondary gesture classification, avoiding a synchronous wait for those initial picks.

However, two synchronous paths remain in the current iOS overlay:
- Build/Buy catalog drag calls `s2i_touch_ui_pick` from `touchesMoved`.
- Live world-target selection calls `s2i_touch_world_targets`, which reaches the same native synchronous `touch_query` barrier.

These calls can block the UIKit main thread for up to the native query timeout. This is a **verified source-level latency risk**, not yet a measured cause of the navigation problem. Android also has synchronous query paths, so the distinction is that iOS has already made its primary pick asynchronous but has not completed that conversion for every high-frequency/scene-query path.

### Required touch RE tests

- Trace all Android JNI call sites and all iOS bridge call sites for UI pick, world-target scan, confirm, catalog drag, and camera/scroll commands.
- Verify queue ownership and cancellation when a gesture ends, the context changes, or the view disappears.
- Measure UIKit callback duration during Buy/Build drag and Live world-target tap on device.
- Preserve Android gesture semantics; do not replace the owner-thread hit test with direct guest-memory reads from UIKit.

## 4. Evidence matrix — current status

| Subsystem | Android reference | iOS implementation | Current status |
|---|---|---|---|
| UI hit testing | Native owner-thread barrier; synchronous JNI caller | Async primary/secondary pick patch; sync catalog-drag pick remains | Partial parity; main-thread stall risk |
| Live world target selection | Native world-target query and confirmation | Synchronous world-target query + UIKit chooser | Behavior exists; latency/gesture parity unverified |
| D3D9 fixed-function shader | Shared host shader generation and stage rules | Pinned 0.4-dev host source with iOS Vulkan adaptations | 0.4.1-dev renderer fixes not yet evaluated/ported |
| Missing texture handling | 0.4.1-dev explicit bound-texture-aware stage cascade | iOS pinned source predates helper | High-priority candidate; root cause unproven |
| GLES cache/FBO | Upstream GLES implementation | iOS build has Vulkan/MoltenVK path plus compatibility code | Renderer-path relevance unverified |
| Audio | Android AAudio service | iOS RemoteIO adapter | Previously observed audio output; parity and underrun rate still require testing |
| Runtime/game-data import | Android separates user TSData from APK runtime overlay | iOS separate importer/runtime asset installer | Broad flow exists; archive parity and crash recovery remain separate audit items |

## 5. Next actions — in order

1. **Renderer differential RE:** compare pinned 0.4-dev vs 0.4.1-dev fixed-function stage enablement, shader generation, texture binding and missing-texture behavior. Build a minimal regression fixture using upstream `check_ff_missing_texture.py` and adapt it to the iOS-selected renderer path.
2. **Trace the iOS visual failure:** instrument one affected material/draw to record D3D stage ops/args, texture-bound state, generated shader key, actual bound image/format, and draw result. Do not infer from the blue color alone.
3. **Touch call-site inventory:** enumerate every synchronous UIKit-to-native query and convert only the high-frequency paths after proving the async slot/cancellation semantics are safe.
4. **Upstream pin decision:** only after the renderer patch compatibility check, decide whether to cherry-pick the narrow 0.4.1-dev fixes or update the pin and revalidate every iOS patch script.
5. **Device validation:** rebuild and test the exact commit on iPhone 12; compare the same scene before/after and retain the logs.

## 6. Explicit non-claims

- No direct edits were made to the pinned upstream source tree in the repository. A deterministic build-time overlay is now committed and will patch the ephemeral upstream checkout during Codemagic.
- The overlay and host regression gate have not yet been executed by Codemagic; no new IPA was built.
- No new iPhone runtime test was performed.
- The 0.4.1-dev renderer fixes are candidates, not a confirmed explanation of the blue ground/roof-only symptom.
- No Android-vs-iOS FPS parity claim is made.


## 7. iOS build integration status after this audit

A dedicated CI overlay has been added on `work/ios-nonblocking-touch`:
- `tools/ios_patch_ff_renderer_parity.py`: applies the reviewed shared missing-texture stage predicate to both native Vulkan and legacy fixed-function key builders, and ports COLOROP 19/21 semantics into the native `ff.frag` shader plus legacy GLSL generator. It is idempotent and fails closed on source-anchor drift.
- `tools/check_ios_ff_renderer_parity.py`: extracts the actual production native/legacy key builders and host-compiles a regression fixture covering active COLOROP arguments, alpha-only use, argument modifiers, third argument, cascade stopping and texture rebinding. It also checks the native shader's COLOROP 19/21 expressions.
- `tools/codemagic_full_engine_build.sh` now syntax-checks and runs these two gates before native renderer object compilation.
- `codemagic.yaml` now includes `work/ios-nonblocking-touch` in the full-engine push trigger.

These changes make the branch eligible for the configured Codemagic full-engine build on push. They do not establish that Codemagic has started or that the build has passed. No IPA/device validation is claimed until the Codemagic run and its artifacts are inspected.
