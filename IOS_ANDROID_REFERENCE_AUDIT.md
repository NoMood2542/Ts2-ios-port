# Android APK UX, UI and touch-control port audit

## Scope and pinned reference

This audit uses the Android implementation at upstream commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b` from [`phys-winner/pc_decomp_ts2`](https://github.com/phys-winner/pc_decomp_ts2/tree/3bebe11e1067af564a3e43e3b943a6a8ed82413b). Here, "Original" means the Android APK built by that repository, not the original PC game's mouse UX.

The APK already contains a substantial touch implementation. The iOS port must reproduce its interaction model and preserve the game's own rendered HUD. It must not replace the game interface with a newly invented generic mobile control scheme.

## What the APK actually implements

| Android source | Responsibility | iOS treatment |
|---|---|---|
| `android/app/src/org/sims2/port/TouchLayer.java` | Main multi-touch state machine: tap timing, hit classification, world/object gestures, UI drag, pinch, orbit, zoom, pitch, scrolling/fling, long-press and cancellation | Port behavior to a UIKit touch surface; do not copy Android View/Handler/OverScroller classes |
| `android/app/src/org/sims2/port/WorldTargetMenu.java` | Contextual world-target chooser positioned beside the selected targets while keeping the scene visible | Native UIKit overlay/popover with safe-area-aware placement and the same target ordering/selection semantics |
| `android/app/src/org/sims2/port/StylusInput.java` | S Pen hover/contact and side-button mouse semantics | Not required for iPhone; keep the engine mouse path available for external pointer devices where iPadOS supports them |
| `android/app/src/org/sims2/port/GameActivity.java` | In-game utility UI: object cost and placement controls, raise/lower controls, photo controls, tool menu, touch scale, target radius, text input, cheats, gamepad and settings | Recreate only the platform-owned overlays in UIKit; the game-rendered HUD remains the original game UI |
| `android/host/android_main.c` | JNI bridge; maps view coordinates to game pixels with aspect-preserving fit, then calls native touch and mouse functions | Replace JNI and Android window queries with a small C/Objective-C bridge using the actual iOS drawable/game dimensions |
| `android/host/sims2_touch.c` and `android/host/input.c` | Native game-thread command queue, context/layout/tool snapshots, camera, scroll, target and mouse operations | Reuse these native engine APIs where portable; never read lifted guest memory directly from UIKit's main thread |

### Interaction behavior that must be preserved

- A tap is not sent blindly as a raw mouse click. The APK classifies the hit as game UI or world content, waits for the current game layout/context to remain valid, then dispatches the click.
- A Live-mode world tap can query multiple nearby targets and show `WorldTargetMenu`; the player chooses the intended Sim/object/ground target.
- A one-finger drag can pan the world, drag an original UI control, or manipulate a Buy/Build placement preview depending on the active game context and tool.
- Two-finger gestures support camera zoom/orbit/pitch, CAS panel movement and object twisting where applicable. Gesture meaning depends on the current screen and tool.
- Scrolling and fling are associated with a specific UI owner/context. A screen or tool transition invalidates stale gestures.
- Long-press has context-sensitive behavior, including the ellipsis/cheat affordance and catalog information. It is not universally a right-click.
- Held mouse buttons, pending clicks, camera contact and queued commands are explicitly released/cancelled when the gesture is interrupted or the game context changes.

The Android source is substantially more sophisticated than a generic tap-to-click wrapper. Porting only pinch and tap would not be feature parity.

## Game-data import behavior in the APK

The Android launcher supports selecting an installed game folder or a ZIP. It can play directly from a compatible stored ZIP without unpacking; compressed archives require extraction or sidecar handling according to the archive method. The native ZIP layer is implemented in `android/launcher/native/zipmount.c` and `android/host/zip_files.c`, with archive discovery/indexing in `android/launcher/android/src/port/launcher/Install.java`, `Zip.java` and `StoredArchive.java`.

The APK's own `assets/runtime.zip` contains the pinned PE executable/DLL and port resources used to build/run the Android engine. The player's separate game-data packages (including `Base` and `EP9` TSData) are imported at runtime. The iOS engine's generated C corpus is a developer-side build input; it is not the same thing as the TSData the player imports into the app. The iOS app must not ask the player to upload the whole game installation during development.

Current iOS status: folder and ZIP selection, extraction, nested game-root discovery, basic Legacy data verification and background import are implemented in the launcher. The launcher also has a version/hash-verified installer for the APK-owned `runtime.zip`: it extracts the overlay/PE images into `Application Support/TheSims2/Runtime` and passes that directory to `void_game_main`. These changes still require CI compile verification and a device launch test. The player TSData import remains separate from the APK runtime resources. Direct play from a stored ZIP, original archive-method compatibility (including Deflate64), byte-level import progress/cancellation, and the native ZIP mount integration are not yet verified or implemented.

## iOS implementation sequence

1. **Input bridge:** replace the Android JNI coordinate adapter with a testable iOS bridge that maps UIKit coordinates to game pixels using the same aspect-fit rules and calls the upstream native input/touch APIs.
2. **Gesture state machine:** port the APK's context-sensitive tap, drag, long-press, pinch, orbit, pitch, CAS pan, scrolling/fling and cancellation rules. Keep a stable snapshot of context, tool token, game size and layout epoch for each gesture.
3. **World-target chooser:** expose the native target query/confirmation API and build the UIKit chooser anchored near the selected targets.
4. **Mode-specific overlays:** port object preview/place/cancel, rotate and height controls, Buy/Build tool menu, photo controls, touch-size settings, text editing and cheat access. Respect iOS safe areas and avoid obscuring the scene.
5. **Archive parity:** port the APK's ZIP metadata/index and native read-only mount where practical; retain safe extraction as a fallback for unsupported archive methods. Keep saves, caches and writable game files in the app's own container.
6. **Device validation:** test on iPhone 12 in landscape, including safe-area insets, repeated taps, rapid context changes, interrupted gestures, target selection, Buy/Build placement, camera gestures, text entry, audio and thermal/frame-time behavior.

## Acceptance tests

- [ ] View-to-game mapping matches the renderer's aspect-fit rectangle at all supported resolutions and safe-area sizes.
- [ ] UI taps, world taps, pie-menu selection/dismissal and text-field input work without stuck mouse buttons.
- [ ] Overlapping world targets show the chooser and confirm the selected target only if the scene/layout snapshot is still current.
- [ ] One-finger pan and UI/object drag are distinguished by screen context and active tool.
- [ ] Pinch zoom, camera rotation/orbit, pitch, CAS pan and panel scrolling match the Android APK behavior.
- [ ] Buy/Build preview, placement, cancel, object rotation, supported height controls and room fill work.
- [ ] Interrupted gestures, app backgrounding and context/tool transitions release all held input.
- [ ] Touch overlays respect safe areas and remain usable on iPhone 12; no controls cover critical HUD content.
- [ ] Sustained gameplay input is measured on-device; no FPS or thermal target is claimed until measured.
