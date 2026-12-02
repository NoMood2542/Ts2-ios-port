# Android APK touch UX/UI audit for the iOS port

## Scope and source of truth

The UX/UI reference is the Android APK source at upstream commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b`, not the PC mouse/keyboard interface.

Primary references:
- `android/app/src/org/sims2/port/TouchLayer.java`
- `android/app/src/org/sims2/port/GameActivity.java`
- The native touch/input APIs declared by `GameActivity` and implemented by the upstream host/settings layer.

The Android implementation is substantial: `TouchLayer.java` is approximately 928 lines and `GameActivity.java` approximately 1,329 lines. It is not equivalent to mapping one tap to a mouse click.

## Existing Android interaction model

- The game renders its own HUD and game UI into the game surface.
- A transparent Android touch layer sits over the surface and interprets touch gestures.
- The touch layer performs game-aware hit testing and distinguishes UI, object, catalog, camera and world interactions.
- Java forwards interpreted input to native touch, mouse, key, camera-contact, catalog, object-control and floor/time-control APIs.
- Android-specific dialogs and text entry are separate from the native game surface.

The iOS port should preserve this division: native game HUD/rendering remains in the engine; UIKit provides the touch adapter and the Android-specific overlay controls are recreated where required.

## iOS implementation architecture

`Metal game surface → transparent S2TouchOverlay → S2TouchController → native input bridge → original engine input/settings APIs`

The overlay must not obscure or replace the original game HUD. It should intercept only the gestures and control areas that the Android touch layer handles.

## Native API reuse

The Android JNI wrappers live in upstream `android/host/android_main.c`; the game-facing C API is already declared in `android/host/sims2_settings.h`. The iOS port should call those C APIs directly and port the JNI wrapper behavior, not reimplement the game-side hit testing.

Key mappings confirmed from the pinned source:

| Android Java native wrapper | Existing upstream C API |
|---|---|
| `nativeTouchContext` | `s2_touch_context` |
| `nativeTouchHitKind` | `s2_touch_pick` after `view_to_game` |
| `nativeTouchUiPick` | `s2_touch_ui_pick` after `view_to_game` |
| `nativeTouchTargets` / `nativeTouchConfirmTarget` | `s2_touch_world_targets` / `s2_touch_world_confirm` |
| `nativeTouchToolToken` / `nativeTouchLayoutEpoch` | `s2_touch_tool_token` / `s2_touch_layout_epoch` |
| `nativeTouchCamera` / `nativeTouchPan` | `s2_touch_camera` / `s2_touch_pan` |
| `nativeTouchCameraContact` | `s2_touch_camera_contact` |
| `nativeTouchScroll` / `nativeTouchFling` | `s2_touch_scroll` / `s2_touch_fling` |
| `nativeTouchCatalogInfo` / `nativeTouchClearCatalog` | `s2_touch_catalog_info` / `s2_touch_ui_command(S2_UI_CLEAR_CATALOG, 0)` |
| `nativeTouchToolMenu` | `s2_touch_tool_menu` |
| `nativeTouchRotateObject` / `nativeTouchHeightObject` | `s2_touch_rotate_object` / `s2_touch_height_object` |
| `nativeTouchFillRoom` | `s2_touch_fill_room` |
| `nativeTouchRotateObjectStatus` / `nativeTouchFillRoomStatus` | `s2_touch_slider_status` |
| `nativeTouchReadText` / `nativeTouchReplaceText` / `nativeTouchCancelText` | `s2_touch_text_read` / `s2_touch_text_replace` / `s2_touch_cancel_text` |
| `nativeTouchSwipeFeedback` / `nativeTouchFloorButtonUsed` | `s2_touch_swipe_feedback` / `s2_touch_floor_button_used` |
| `nativeTouchUiScale` / `nativeTouchSetUiScale` | `s2_ui_scale` / `s2_touch_ui_command(S2_UI_SCALE, value)` |
| `nativeMouseMove` / `nativeMouseButton` / `nativeMouseWheel` / `nativeKey` | `void_input_mouse_move` / `void_input_mouse_button` / `void_input_mouse_wheel` / `void_input_key` |

Additional wrappers cover object cost/preview, height capability, fill kind, scroll ownership, text receipts, frame timing, HUD state, and renderer status. Port the exact wrapper semantics from `android_main.c`, including range checks and receipt polling.

### Coordinate conversion

The JNI bridge uses `view_to_game` to map normalized Android surface coordinates into the engine's logical game coordinates using the presentation fit (uniform scale plus centered letterbox offsets). The iOS bridge must preserve that transform using the actual Metal surface bounds and `void_input_screen_size`; UIKit point coordinates must first be converted to the overlay's local coordinate space. Do not approximate this with independent X/Y scaling.

### Native hit-test contract

The native API already publishes context and hit-result bitfields. The iOS controller must preserve them instead of inventing its own hit categories:

- Context flags: modal, options, CAS, chooser, loading, lot-info, town, live, buy, build and focused-text.
- Hit result low bits: scene, UI or unavailable.
- Additional hit flags identify sliders, scrollable areas, text fields, Grid2 page commands, catalog thumbnails, horizontal time swipes, vertical widget swipes and valid time-speed controls.
- A time-speed hit also encodes pause/1x/2x/3x in its designated bits.
- The controller must snapshot and revalidate context, logical game size, layout epoch and tool token around asynchronous actions. If any changes, cancel the stale gesture/receipt rather than applying it to the new UI state.
- Use the native scroll-owner and slider/command receipt APIs to arbitrate fling and object operations; do not retry an operation while its receipt is in progress.

### Required input behavior

- Tap-to-select and tap-to-activate, using native hit-test results rather than screen-coordinate guesses.
- Long-press/context interaction for world objects and Sims.
- One-finger camera pan and drag interactions, with the same hit-kind/tool-state distinctions as Android.
- Pinch zoom and supported multi-touch camera gestures.
- Object move/rotate interactions and catalog placement.
- Catalog scrolling and swipe/fling feedback.
- Floor controls, time-speed controls and object-control buttons.
- Native text entry and keyboard dismissal.
- External keyboard/controller input where the Android implementation exposes it.

### Required UIKit components

- A transparent, full-surface `S2TouchOverlay` view.
- A stateful `S2TouchController` that mirrors the Android touch-layer state machine.
- Gesture recognizers or a coordinated raw-touch handler for tap, long-press, pan, pinch and rotation. Gesture recognizers must not compete destructively; simultaneous recognition and cancellation rules need explicit tests.
- UIKit controls for Android overlay controls such as floor/time/object controls.
- A `CADisplayLink`-driven fling/scroll continuation where the original touch layer uses velocity-based scrolling.
- A native input bridge exposing the same underlying C touch/input APIs used by the Android Java wrappers.

### Menus, text and settings

- Port the target picker behavior from `WorldTargetMenu.java`; preserve native target keys, anchor positions and confirm/cancel semantics.
- Port the tool menu, object controls, floor controls, time controls and swipe feedback from `GameActivity.java` / `TouchLayer.java`.
- Port the cheat menu and its asynchronous request/status/rows flow; do not block the render/input thread while waiting for native receipts.
- Port settings for UI scale, frame-rate limit, render scale and renderer status using the existing `sims2_settings.h` APIs.
- Use a UIKit text editor for native text fields. Preserve the original read/replace/status/cancel receipt flow and UTF-8 byte limits.
- iOS has no Android Back button. Provide a clear dismiss/back affordance that preserves the Android dismissal order: target menu, tool menu, cheat UI, then game-level touch back.
- Gamepad support from `GamepadLayer.java` can follow the touch-first port; Android stylus-specific behavior is not an iPhone 12 requirement.

## Device layout requirements

Target first: iPhone 12, landscape, 6.1-inch display, 4 GB RAM.

- Respect safe areas and the home indicator without shifting the game's internal coordinate system.
- Use the Android layout/game-size transform as the reference for mapping UIKit points to engine coordinates.
- Keep hit-testing and gesture thresholds stable across display scale and resolution.
- Provide a touch-scale setting if the Android implementation exposes equivalent sizing behavior.
- Keep controls reachable with thumbs in landscape; do not place essential controls under the notch or home indicator.
- Preserve the original game's HUD proportions; do not arbitrarily enlarge or redesign it.

## iOS implementation checkpoint — 2 December 2026

The initial coordinate foundation has now been added:

- `ios/renderer/game_coordinates.h` implements the same uniform-scale and centered-letterbox transform as Android `GameActivity.view_to_game()`.
- `ios/probes/game_coordinates_probe.c` exercises portrait/landscape center mapping, letterbox rejection and invalid input cases.
- `S2MetalView` uses that transform for mouse warp/movement and no longer turns the second finger into a right mouse button.
- The primary mouse button is released on cancellation or touch end even if the finger leaves the rendered viewport.

This does **not** implement the audited touch UX. The current iOS view remains a minimal single-pointer adapter. The next implementation milestone is a transparent UIKit overlay and stateful controller, followed by direct C wrappers for the Android native touch API contract. Do not count tap selection, long-press, pinch/camera, world-target selection, catalog fling, Build/Buy controls, native text editing or floor/time controls as implemented until each is ported and tested.

## Verification gate

The touch/UI port is **not implemented or verified yet**. It is a required gameplay milestone, not optional polish.

Before calling the iOS port playable, test at minimum:
1. Tap selection of Sims and objects.
2. Long-press/context actions.
3. Camera pan, pinch zoom and multi-touch behavior.
4. Object drag, placement and rotation.
5. Catalog scrolling, fling and selection.
6. Floor and time-speed controls.
7. Build/Buy interactions.
8. Text input and keyboard dismissal.
9. Safe-area behavior in both landscape orientations.
10. Sustained touch input while rendering at the target frame rate.

Do not substitute the PC mouse/keyboard UX for this APK-derived touch behavior. Reuse the original game logic and native input APIs wherever possible; adapt only the Android view/gesture layer to UIKit.

## Native UIKit-to-engine bridge checkpoint — 2 December 2026

- Added `ios/renderer/S2NativeTouchBridge.h/.m` as a UIKit-facing C ABI over the pinned upstream `sims2_settings.h` and `input.h` APIs.
- Exposed native context/tool/layout/game-size snapshots, native hit-kind picking, mouse cursor/button/wheel input, camera contact/camera/pan, scroll/fling ownership, and native UI picking.
- The bridge applies the same uniform-scale centered-letterbox transform before passing view-normalized coordinates to native APIs, and rejects stale layout epochs for scroll/fling.
- Added the bridge to the iOS XcodeGen target and the pinned upstream host include path.
- Added a Codemagic audit compile gate against the exact pinned upstream declarations.

**Status:** source committed, but not yet compiled by Codemagic or linked into a full engine app. This is the native bridge foundation only; no UIKit overlay/state machine or APK-equivalent gesture behavior is claimed yet. The existing single-pointer `S2MetalView` adapter remains active pending the overlay/controller migration.

## UIKit gameplay overlay checkpoint — 2 December 2026

- Added `S2TouchOverlay.h/.m`, a transparent UIKit input surface layered over `S2MetalView` only while gameplay is active.
- Wired overlay lifecycle into `RootViewController`: show after runtime resources are ready; cancel active input and hide on game exit or renderer failure.
- Implemented the initial gesture controller: native UI hit-pick on touch-down, origin snapshots (context/tool/game-size/layout epoch), stale-origin cancellation, single-finger native pan for navigation-world drags, native scroll for selected UI scroll regions, two-finger camera orbit/zoom/pitch, remaining-finger promotion after a pinch, and safe release/cancel paths.
- Removed the legacy single-pointer touch handlers from `S2MetalView`. It retains hardware keyboard handling; the overlay is now the single touch-input owner.
- Added the overlay source to the XcodeGen target and extended the Codemagic iOS SDK syntax gate to compile it with warnings treated as errors.

**Explicit parity gaps:** this is an initial controller, not a full port of the 928-line Android `TouchLayer`. Native world-target selection/menu, 450 ms long-press actions, held-button capture, object preview/placement/rotation/height/fill, catalog drag and inertia, chooser/time/floor gestures, three-finger chords, text editing, gamepad/stylus paths, accessibility, haptics and Android overlay controls are not implemented here. World taps currently use the native-picked point and mouse click path; the APK's native multi-target confirmation flow still needs to be ported. No iOS compile or device interaction test has been observed yet.

## Native world-target selection checkpoint — 2 December 2026

- Located and inspected the exact pinned Android implementation in `TouchLayer.java`, `GameActivity.java`, and `WorldTargetMenu.java`, plus the authoritative C declarations and JNI conversion in `android/host/sims2_settings.h` and `android/host/android_main.c`.
- Added `s2i_touch_world_targets()` and `s2i_touch_world_confirm()` to the iOS native bridge. Target discovery uses the shared Android-compatible view-to-game transform, heap-allocates the native `s2_world_targets` result (1089-entry upper bound), copies the original logical coordinates, anchors, keys and UTF-8 names, and rejects stale layout epochs.
- Added `S2WorldTargetMenu`, a UIKit overlay with target labels, anchor connector lines, a scrollable list, cancel-on-background-tap, safe horizontal margins for the iPhone landscape notch/home-indicator regions, and the same ordering rule as Android (ground last, then anchor Y/X).
- Connected Live-mode world taps to native target discovery. Zero results do not fall through to a blind click; one result confirms directly; multiple results open the picker. Selection revalidates the captured context/tool/game-size/layout epoch, calls native confirmation with the selected logical point/key, then warps and clicks at the confirmed target.
- The default search radius is 16, matching `GamePreferences.DEFAULT_TARGET_RADIUS`; the native supported maximum remains 48. User-configurable radius preferences are not yet ported.

**Status:** implementation committed to the experimental branch. No Xcode/Codemagic compile or runtime interaction test has yet verified this code. This is not full Android touch parity; long press, held capture, Build/Buy placement, object controls, catalog fling, floor/time/chooser controls and text editing remain outstanding.

## Long-press and held-input checkpoint — 2 December 2026

- Audited the pinned Android `TouchLayer.java` implementation: 450 ms long-press timer, cancellation on movement beyond the 8 dp slop / second pointer, no long press on PIE_ITEM, MORE_BUTTON handling, right-button action for ordinary UI, and left-button capture for world / HOLD_BUTTON interactions.
- Added a cancellable main-queue 450 ms timer to `S2TouchOverlay`. It snapshots the existing origin context/tool/game-size/layout epoch and revalidates before firing.
- Ordinary UI long-press now emits a short right-button press; world long-press starts a held left-button capture, follows the finger, and releases on touch-up. HOLD_BUTTON is treated as a held left press and restores the original down point on release if the finger did not move.
- Movement beyond 8 UIKit points and a second pointer cancel the timer. Cancellation, stale layout/context, and overlay teardown release held input and cancel pending work.
- PIE_ITEM is excluded from long-press. MORE_BUTTON long-press is suppressed from accidental mouse actions; the Android testing-cheats callback is not yet ported. Catalog-info long-press and Build fill-arm behavior are also not yet ported.

**Status:** source committed; existing Codemagic iOS SDK syntax gate compiles this overlay with `-Wall -Wextra -Werror` when run. No build or device test has yet verified the implementation. Held-capture semantics are a first pass and still need comparison against actual native game behavior.


## Build/Buy native bridge checkpoint — 2 December 2026

The iOS native touch bridge now exposes the existing engine-side object preview, catalog-info, catalog-clear, rotate, height, fill-room, and command-status APIs. Build/Buy catalog-thumbnail long-press is routed to native catalog info using the Android hit-kind contract (UI + catalog flag). This is not yet the complete Android Build/Buy interaction: catalog drag/preview/place/cancel and on-screen rotate/height/fill controls remain outstanding. Source-only; no Apple SDK compile or iPhone runtime test has verified it.


## Build/Buy interaction checkpoint — 2 December 2026 (continued)

- Added a native UIKit control cluster for object cost, Rotate, Place, Cancel, Raise, and Lower. It is positioned within the safe area and uses compact 54×46 pt controls; Raise/Lower are shown only when the native object-height capability query allows them. Held height controls repeat with a 400 ms initial delay and 150 ms cadence, guarded by the preview's context/tool/game-size/layout epoch.
- Ported the Android object preview lifecycle: world touch with object tool token 2 enters native preview; catalog drag sends the initial catalog click and tracks the finger into the world after the native tool transitions to token 2; preview position follows the finger; Place sends a short left click; Cancel sends Escape and native clear-catalog.
- Ported Build fill-arm: 450 ms long-press in Build with tool token 3 arms fill only for native fill kinds 1/2 (FloorPattern/Wallpaper); release submits the fill command; second pointer cancels the armed fill.
- Rotate/height/fill point conversion now uses the actual UIKit viewport dimensions with the shared letterbox transform. Command receipts are polled through the native shared status API; no command is retried while pending.
- **Unverified:** no Apple SDK compile, Codemagic build, or iPhone 12 runtime test has verified this code. Catalog drag's tool-token transition and object placement behavior still require live gameplay validation. MORE_BUTTON testing-cheats callback is still not ported.


## MORE_BUTTON and testing-cheats parity audit — 2 December 2026

The pinned Android behavior is explicit: TouchLayer consumes a stable long press on MORE_BUTTON and calls GameActivity.touchCheatsRequested(). GameActivity.showCheats() snapshots context, game size and layout epoch, blocks gameplay input, requests the native cheat catalog asynchronously, and displays grouped command rows plus a console. The native backend is android/host/sims2_cheats.c, whose Android JNI surface includes request, status, rows, cancel and testing-cheats-state methods.

The current iOS S2TouchOverlay.fireLongPress returns immediately for S2TouchMoreButton; this avoids the incorrect generic mouse action but does not yet reproduce Android behavior. The iOS bridge has no cheat catalog API and there is no UIKit cheat catalog/console. The next work must expose a platform-neutral API from the native cheat module, wrap it with guarded iOS C ABI functions, port the asynchronous catalog/console UI and stale-context cancellation, and only then connect the long-press callback. Do not ship a fake/placeholder menu or send a mouse click for this gesture.

Status: audited against pinned upstream source; implementation and device verification remain outstanding.


## Native testing-cheats bridge foundation — 2 December 2026

The iOS patch now exposes the existing native cheat registry through a platform-neutral C ABI, wrapped by S2NativeTouchBridge. The API supports catalog/command request, serial status polling, queued cancellation, testing-cheats state, row count and safe copied-row retrieval. Row copies occur under the native cheat mutex and are rejected for stale serials or non-completed catalog requests. Android JNI methods are preserved.

The patch also removes the Android-only guard around the existing testingCheats boolProp sampler for iOS gameplay contexts. Without this, the original native state query would not refresh on iOS.

This does not yet implement the UIKit cheat catalog/console or connect the MORE_BUTTON long press. It is a source-level backend/bridge change only; Apple SDK compilation and device behavior remain unverified.


## iOS testing-cheats catalog and console UI — 2 December 2026

Ported the Android touch gesture contract: a stable 450 ms MORE_BUTTON long press opens the native-backed cheat panel; short tap continues through the ordinary click route. The panel is guarded by the captured context, game-size and layout epoch. It asynchronously requests the original native registry, polls the serial receipt, copies the native rows, sorts them, and groups them with the eight category heuristics from the pinned Android CheatCommands.java. The panel provides group navigation, per-command help, a free-form console, Execute, keyboard Return-to-execute, and Close. The testingcheatsenabled fallback shortcut matches the Android boolProp command.

The panel owns the overlay touch surface while open, exposes its controls to accessibility, cancels queued native requests when dismissed, and discards stale UI work if the game context changes. This is a UIKit adaptation rather than pixel-identical Android dialogs. English UI only; Russian localization and gamepad routing are not ported. The native testing-cheats accessor is not yet surfaced as a live checkbox.

Static source checks found balanced braces/parentheses and confirmed the expected long-press, panel, serial polling, copied-row, cancellation and epoch-guard paths. No Xcode/iOS SDK build, generated patch run, native link, real catalog/command execution or device test has been performed. This feature remains unverified on iPhone 12.


### Cheat backend owner-thread dispatch verification

Audited the pinned upstream owner pump: S2_UI_CHEAT dispatches to s2_cheats_owner() with the active window manager under the existing owner-thread/register-save fence. UIKit queues the request through s2_touch_ui_command; it does not invoke guest VM calls directly. The iOS host-object builder selects host sources classified reuse/adapt and does not explicitly exclude sims2_cheats.c; the Darwin patch is applied before object compilation. This is source/build-pipeline verification only, not proof of generated patch execution, compilation, or final engine link.
