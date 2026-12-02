# Android Source Deep Audit — Phase 1

Date: 2026-12-02  
Reference source: `phys-winner/pc_decomp_ts2` at `3bebe11e1067af564a3e43e3b943a6a8ed82413b`  
iOS branch audited: `work/ios-renderer-link-audit`

## Executive decision

**Do not start the full iOS engine build yet.** The Android source reveals several product-level systems that are not represented in the current iOS launcher, plus one confirmed display-initialization gap in the current native entry path. The next work should close the P0 integration questions and implement the minimum missing gameplay systems before spending the hosted macOS build cycle.

This is a source audit, not a compile or device validation. No game binaries were uploaded or used in this audit.

## 1. Original game-data import contract — important clarification

The Android source has two separate data layers:

1. **User game data** selected in the launcher.
2. **APK-owned runtime overlay/resources** installed by the app.

The pinned `android/port.json` defines the Legacy user game folder as `{storage}/game`. Its required user data is:
- `Base/TSData/`
- `EP9/TSData/`
- marker: `EP9/TSData/Res/Config/globalProps.xml`

The executable and JPEG library are not listed as user-import requirements. `android/host/main.c` calls `void_files_overlay(images/overlay)`, then initializes game modules from `game/EP9/TSBin`. The APK-owned overlay supplies the pinned `Sims2EP9.exe` and `ijl15.dll` paths over the user game root. The runtime archive also supplies the renderer shader directory.

### What the iOS app already does

- `RootViewController.m` presents a document picker for a game folder or ZIP.
- It finds a nested game root, verifies `Base/TSData`, `EP9/TSData` and the non-empty `globalProps.xml` marker, then copies the import into Application Support.
- `S2ZipImporter.swift` rejects absolute/traversal paths, NUL/colon paths, symlinks and case-insensitive duplicate paths; it checks CRC32 and applies entry-count / expanded-size limits.
- `S2RuntimeAssets.m` separately verifies the bundled runtime archive SHA-256, extracts it transactionally, and checks the overlay executable and DLL.

This is already the right broad user flow: import the user's game data in the app, then start the game from the app sandbox. The user does not need to upload their game folder to the development workflow.

### Discrepancies / work required

- Android's launcher has a full import/install pipeline in `LauncherActivity.java` and `Install.java`: folder discovery, archive inspection, free-space preflight, copy/move, staging, CRC verification, atomic commit and interrupted-import recovery. The iOS path is a simpler copy/extract implementation.
- Android can optionally mount a single game ZIP without expanding all stored entries: it writes a `.zmi` index, extracts compressed entries to a sidecar and passes an open archive descriptor to the native ZIP mount layer. iOS currently extracts the entire archive; no equivalent mount/index path is wired.
- iOS currently has no preflight free-space check, progress reporting/cancel, or startup recovery for a process killed between moving `Game` to `Game.previous` and moving the staging directory into place. A leftover `Game.previous` can be stranded.
- ZIP compatibility is not yet proven against the Android importer corpus. Android's custom reader explicitly accepts STORED, DEFLATE and DEFLATE64, understands ZIP64 and checks entry CRCs. iOS uses ZIPFoundation; test actual game archives before claiming parity.
- Folder import currently copies the selected root as a whole. Symlink handling for folder providers needs a deliberate policy; Android's folder copy skips symlinks.
- The current iOS `README.md` says the imported folder must contain `EP9/TSBin/Sims2EP9.exe` and `ijl15.dll` and says the app does not bundle EA game files. That does not match the current code path: the importer checks the two TSData directories and marker, while `codemagic_full_engine_build.sh` extracts the executable and DLL from the upstream APK's `assets/runtime.zip`, then packages that runtime archive into the iOS app. The bundled runtime archive therefore contains those game-derived PE/DLL files. Correct the documentation and explicitly settle the runtime-resource provenance/distribution policy before producing a distributable IPA.

## 2. Confirmed P0 integration gap: actual device display size

Original Android startup:
- `GameActivity.surfaceCreated/surfaceChanged` supplies the Android surface.
- `android_main.c` implements `void_android_screen_size()` using `ANativeWindow_getWidth/Height`.
- `main.c:void_game_main()` passes those dimensions to `s2_settings_init()`.
- `sims2_settings.c` uses the physical dimensions to calculate game resolution, UI fitting, render scale and input coordinates.

Current iOS source:
- `metal_window.m` publishes the CAMetalLayer drawable size.
- `ios_patch_main.py` adapts guest ExitProcess, but does not add an iOS screen-size provider.
- `android_main.c` is excluded from the iOS host build.
- The weak `void_android_screen_size()` in `main.c` therefore remains the fallback, which sets width and height to zero.
- `sims2_settings.c` has static defaults `phys_w=2780, phys_h=1264`; with no iOS override it can initialize using those fixed dimensions rather than the current device drawable.

**Required before engine build:** add an explicit iOS screen-size bridge from the current CAMetalLayer drawable, call it from the shared engine initialization under `VOID_IOS_APP`, and verify orientation / drawable changes update the game viewport and input transform. Do not rely on the 2780×1264 fallback for iPhone 12.

## 3. Android gameplay UI and input inventory

Audited source:
- `TouchLayer.java`
- `WorldTargetMenu.java`
- `GameActivity.java`
- `GamepadLayer.java`
- `StylusInput.java`
- `CheatCommands.java`
- `GamePreferences.java)

Android touch semantics include:
- 450 ms long press and 8 dp movement slop; second pointer cancels a pending long press.
- Native UI hit-picking, ordinary tap, held mouse input and right-click semantics.
- One-finger pan, two-finger camera orbit/zoom/pitch, native scroll and fling.
- Live / Build / Buy / Town / Options context gating.
- World target discovery and selection menu.
- Build/Buy catalog drag, object preview, rotate, height, fill, placement and cancel.
- Time and floor swipe gestures, text-field detection/editor, cheat menu, tool menu and photo controls.
- Context, tool-token, game-size and layout-epoch snapshots prevent stale gestures from executing after the game UI changes.

### iOS status from current branch

Implemented in source:
- Shared letterbox/game-coordinate transform.
- UIKit touch overlay and two-finger camera gestures.
- World target selection menu.
- 450 ms long press / held input foundation.
- Build/Buy object preview controls, rotate, height, fill and catalog drag path.
- Native-backed cheat catalog and console.

Still missing or incomplete:
- **Text editing:** Android exposes native text read/replace/cancel calls and presents a keyboard editor. The current iOS bridge has no corresponding text-edit API or editor.
- **Game tools radial menu:** Android's optional `show_game_tools` menu has Hand, Eyedropper, Design, Sledgehammer, Day/Night, 45-degree, Top-down, Undo and Redo. No equivalent iOS menu is present.
- **Photo-mode controls:** Android exposes photo-mode state and key actions. No iOS photo-control surface is present.
- **World target radius setting:** Android exposes a persisted adjustable target radius and hint. iOS currently uses a fixed default radius.
- **Touch settings:** Android exposes UI scale, swipe controls, object-height buttons and game-tools preferences. iOS has no equivalent settings screen yet.
- **Time/floor onboarding hints and swipe settings:** the gesture engines exist in Android; the complete preference and hint lifecycle is not ported.
- **Cheat parity:** iOS has the native-backed menu foundation, but the Android `CheatCommands` layer also deduplicates rows and builds localized titles/help text. Verify exact row deduplication, help presentation and localization against that source before marking parity.

## 4. Input devices

### Controller — port candidate, high value

Android `GamepadLayer` is not just button mapping. It:
- Tracks connected devices and releases state when a device disconnects.
- Uses left stick for virtual cursor movement.
- Uses right stick for camera movement.
- Uses shoulders / triggers for rotation and zoom.
- Uses D-pad / hat for UI scrolling.
- Supports a slow movement modifier and camera tilt mode.
- Ticks while active at roughly 16 ms intervals.

No iOS GameController implementation exists in the current iOS source tree. Add a GameController.framework adapter with equivalent axis/button semantics and proper connect/disconnect/cancel handling. This is a P1 feature, not a blocker for first touch-only launch.

### Stylus — optional on iPhone 12

Android's `StylusInput.java` is Samsung S Pen-specific and supports hover, side-button right-click, delayed press, held drag and camera pan. It is not needed for iPhone 12. If iPad support is retained as a target, consider Apple Pencil support separately; do not spend first-build effort cloning Samsung-specific behavior.

### Keyboard

iOS currently maps a subset of hardware HID key usages through `S2MetalView`. Compare the full Android keyboard / gamepad dispatch contract and verify key-up delivery, modifier keys, repeat, Escape/Back and text entry.

## 5. Save safety, recovery and diagnostics

Android includes substantial data-protection systems:
- `NeighborhoodBackup.java`: generation-based neighborhood backups, manifests, a process lock, staging, rotation and restore handling.
- `NeighborhoodRecovery.java`: records a failed neighborhood load and guides recovery.
- `GameActivity.onPause/onStop/onResume`: serializes save/background state with native save activity and rearms the session after player input.
- `sims2_safe_quit.c`: coordinates safe lot quit / save completion.
- `SessionLog.java`: rotates logs and records previous process exit reason, native crash/tombstone and ANR details.

No iOS equivalents of the neighborhood backup/recovery manager or SessionLog are present in the current iOS tree. iOS currently disables relaunch in the same process after engine exit and asks the user to relaunch the app.

**Recommendation:** port neighborhood backup/recovery before public or long-session testing. At minimum, implement a crash-safe backup generation and a recovery screen. Add a persistent session log with engine exit code and renderer failure details for QA. The native safe-quit hook is already in the shared engine source but must be validated through the iOS exit boundary.

## 6. Audio, renderer and texture pipeline

### Audio

Android `audio.c` is an AAudio output service with a PCM FIFO, restart/stall handling, underrun telemetry and pause epochs. iOS has:
- `audio_unit.m` using AVAudioSession + RemoteIO AudioUnit.
- `ios_patch_audio.py` adapting the existing PCM FIFO to the iOS callback and mapping app/interruption/route changes to pause/reopen state.

This is a sensible adapter design, but remains **uncompiled and unverified**. Test sample-rate negotiation, route changes, interruption/resume, callback starvation and teardown during guest exit.

### Renderer

Android offers GLES and Vulkan renderer modes, with multiple Vulkan driver options. iOS is being routed through MoltenVK / Metal surface creation and has an EAGL compatibility context for GLES transform-feedback work. The Android Vulkan WSI replacement exists in `ios_patch_renderer.py`; no successful Apple SDK build or device render has been observed.

### Texture formats / cache

Android's `TextureCache.java` and native converter scan the game's DXT formats and can transcode DXT1/3/5 into ETC2 or ASTC, selectively extending a cache that the renderer reads. There is no iOS launcher texture-conversion UI or iOS-specific texture-cache workflow in the current tree.

Before declaring the renderer ready, verify how the iOS MoltenVK/Metal path handles every game texture format used by Legacy. If BC/DXT sampling is unavailable on the target iPhone GPU, port or adapt the conversion/cache path (ASTC is the likely iOS target) or provide a proven decode path. Do not assume the Android texture behavior maps directly to iOS.

## 7. Launcher / configuration systems not yet ported

Android's launcher is data-driven from `android/port.json` and exposes:
- Game folder/archive import, readiness checks and archive mount.
- Renderer selection and failure recovery.
- Texture-format scan/conversion and cache status.
- Game language selection (including Thai).
- UI / render scale, FPS cap, FSR, FXAA, MSAA and upscaler options.
- Mods folder guidance and scan.
- Neighborhood backup settings and restore.
- TS2 Extender enablement, ZIP import and INI editor.
- Logs, diagnostics, license/about and update information.

The current iOS launcher is a minimal import / Start panel. It does not yet expose the equivalent settings or maintenance functions. These should be ported in priority order rather than blindly cloning the Android UI.

## 8. Recommended port backlog

| Priority | System | Why |
|---|---|---|
| P0 | iOS physical drawable → `s2_settings_init` bridge | Current source falls back to 2780×1264 rather than the live iPhone drawable |
| P0 | Runtime overlay provenance + README correction | Current build script bundles APK runtime.zip containing the pinned PE executable and DLL; docs currently contradict this |
| P0 | Import crash recovery + disk-space preflight | Prevent stranded or partial game imports on a phone with limited storage |
| P0 | Full engine startup contract audit | Confirm game/data/runtime paths, language, settings, environment and shutdown all match Android |
| P0 | DXT/BC texture compatibility proof | Required for correct rendering on iPhone GPU; converter path is not yet ported |
| P1 | Text field editor | Required for native game text fields / naming workflows |
| P1 | Neighborhood backup + recovery | Protects saves and neighborhoods from failed loads or interrupted sessions |
| P1 | App background / foreground lifecycle bridge | Pause/resume engine, renderer and audio coherently |
| P1 | GameController.framework adapter | Replaces Android GamepadLayer for controller users |
| P1 | Touch settings, adjustable target radius, game-tools menu | Completes important Android touch UX |
| P1 | Session log / crash diagnostics | Makes failures diagnosable during real-device testing |
| P2 | Mods scan and folder setup | Useful content workflow, but not required for first boot |
| P2 | TS2 Extender ZIP / INI support | Optional compatibility layer; port after core game works |
| P2 | Photo controls, FPS overlay and onboarding hints | Quality-of-life and diagnostics |
| Out of scope unless requested | Castaway Stories | The current iOS target is The Sims 2 Legacy only |

## 9. Build gate

Do not start the full native build until:
1. The P0 items above have an explicit implementation decision and source-level checks.
2. The iOS runtime-resource contents and distribution policy are accurately documented.
3. The importer can recover safely after interruption and checks available storage before copying.
4. The iOS display-size provider is wired into the original engine settings initialization.
5. The DXT/BC texture path is resolved for iPhone 12.
6. A static API / source inventory confirms the native symbols and iOS adapters are included in the intended link.

After that, run the hosted macOS build as a diagnostic gate. A successful compile/link still does not prove gameplay; next gates are import test, engine boot, first frame, touch/UI, save/load, audio, background/foreground, and iPhone 12 performance.

## Files audited

Original Android:
- `android/port.json`
- `android/app/src/org/sims2/port/GameActivity.java`
- `GameAssets.java`, `GamePreferences.java`, `GamepadLayer.java`, `StylusInput.java`, `TextureCache.java`, `NeighborhoodRecovery.java`, `SessionLog.java`, `CheatCommands.java`, `TouchLayer.java`, `WorldTargetMenu.java`, `ExtenderAssets.java`, `ExtenderSettings.java`
- `android/launcher/android/src/port/launcher/LauncherActivity.java`, `Install.java`, `Zip.java`, `StoredArchive.java`, `Storage.java`, `NeighborhoodBackup.java`, `Launch.java`, `Spec.java`
- `android/host/main.c`, `android_main.c`, `sims2_settings.c`, `audio.c`, `sims2_audio.c`, `files.c`, `input.c`, `dinput8.c`, `sims2_safe_quit.c`
- `android/launcher/native/zipmount.c`

Current iOS:
- `ios/App/RootViewController.m`, `S2ZipImporter.swift`, `S2RuntimeAssets.m`, `project.yml`
- `ios/renderer/metal_window.m`, `audio_unit.m`, `ios_bridge.m`, `S2NativeTouchBridge.h/.m`, `S2TouchOverlay.m`, `S2WorldTargetMenu.m`
- `tools/ios_patch_main.py`, `ios_patch_audio.py`, `ios_patch_renderer.py`, `ios_patch_upstream.py`, `ios_build_host_objects.py`, `ios_build_renderer_objects.py`, `ios_build_generated_engine.py`, `codemagic_full_engine_build.sh`


### Follow-up: exact BC/DXT fallback confirmed in Vulkan source

A deeper read of pinned `android/render/s2r_vulkan.c` confirms the renderer only marks BC1/BC2/BC3 as native-supported when the selected Vulkan device advertises `textureCompressionBC` and the individual format passes sampled + linear-filter format checks. Its own source comment states that a missing DXT format is expected to go through the launcher's selective ETC2/ASTC cache. The current iOS renderer object list includes the texture-cache readers (`s2r_texcache.c`, `d3d9_texcache.c`) but the iOS app has no equivalent texture scan/conversion workflow or cache-generation UI. Therefore this is not merely a generic GPU compatibility question: the original renderer has a defined fallback dependency that is absent from the current iOS launcher. Before build/playability claims, either port the DXT→ETC2/ASTC conversion path and populate the cache, or implement and verify a complete direct decode fallback for all three formats.


## Phase 2 — native startup and application lifecycle audit (2 December 2026)

This section corrects and refines the initial Phase 1 startup finding. The earlier statement that there was no iOS screen-size provider was **incorrect**: `ios/App/AppDelegate.m` already defines a strong `void_android_screen_size()` implementation. The remaining issue is the source and timing of the dimensions, not a missing symbol.

### Startup path: confirmed source flow

Pinned upstream `android/host/main.c:void_game_main()` performs this order:
1. Installs guest fault handlers and opens the session log.
2. Initializes extender/statistics and reserves guest memory.
3. Initializes threads and dispatch.
4. Mounts user game files with `void_files_init(game, data)`, then standard files.
5. Mounts the APK-owned runtime overlay at `images/overlay` and shader directory at `images/shaders`.
6. Initializes registry; obtains screen dimensions from `S2_SCREEN` or `void_android_screen_size()`; calls `s2_settings_init(data, screen_w, screen_h)`.
7. Initializes game language/registry values, loads modules from `game/EP9/TSBin`, enters the guest machine and invokes the executable entry point.

The iOS `RootViewController.startGame` supplies Application Support `Game`, `Data`, and the installed runtime directory to `void_game_main`. It initializes the renderer with the Cache path before runtime extraction completes, then hides the launcher and starts the engine on a utility queue. The user-imported folder is therefore correctly separate from the runtime overlay; no user game folder is needed in the CI workspace.

### P0 — display dimensions are supplied, but not from the live renderer surface

- `AppDelegate.m` does provide `void_android_screen_size()`; it reads `UIScreen.mainScreen.bounds * UIScreen.mainScreen.scale`, then forces landscape by returning max dimension as width and min as height.
- `metal_window.m` separately tracks the actual `CAMetalLayer.drawableSize`, including view/window scale and layout changes.
- These two dimension sources are not connected. The settings initializer can therefore receive screen-level dimensions that may diverge from the actual game drawable after safe-area/layout changes, display migration, or orientation changes. The callback is sampled during startup; there is no demonstrated live update path into `s2_settings_init` or the game's logical viewport after rotation.
- Correct requirement: provide a single authoritative physical-pixel size from the active `S2MetalView`/CAMetalLayer, wait until the layer has a non-zero drawable before engine startup, and explicitly handle supported orientation/size changes. Keep renderer viewport, game logical resolution, touch letterbox transform and settings dimensions consistent. Do not simply delete the existing callback or assume its absence.
- **Status: PARTIAL / P0 integration refinement.** The symbol exists; live drawable parity and resize propagation are unverified.

### P0 — application lifecycle only pauses audio, not the game session

- `audio_unit.m` installs `UIApplicationWillResignActiveNotification` and `UIApplicationDidBecomeActiveNotification` observers. They toggle an audio pause epoch; interruption and route-change notifications request RemoteIO reopen.
- `RootViewController.m` has no corresponding app/scene lifecycle handlers. `AppDelegate.m` does not implement background/foreground callbacks beyond initial launch. The audio pause epoch is consumed by the audio service; it is not evidence that the guest simulation, render loop, input queue, or save state is paused.
- The engine runs synchronously inside a utility-queue call to `void_game_main`. There is no iOS bridge in the inspected files that asks the guest to reach a safe save/pause point before suspension, prevents input while inactive, or rearms the session on resume.
- Required before long-session/device testing: port the Android lifecycle contract as a coordinated native request/acknowledgement at an owner-thread safe point; stop accepting gameplay input while inactive; ensure save/flush completion before suspension; restore renderer/audio/input in a defined order on activation. Do not call guest VM/save functions directly from UIKit notification callbacks.
- **Status: MISSING / P0 for reliable backgrounding.** Audio interruption handling exists, game-session lifecycle handling does not.

### P0 — startup failure and teardown boundary

- `RootViewController` marks `engineRunning=YES`, then invokes `void_game_main` on a global queue. The normal engine return is marshalled to the main queue and the launcher permanently disables Start, requiring app relaunch; this is consistent with the current process-state limitation.
- The patched `void_process_exit` uses thread-local `setjmp/longjmp` to return guest ExitProcess to the engine thread and closes audio first. This is a deliberate containment boundary, but it still needs a real engine-linked run to prove every exit path leaves the machine lock, modules, renderer and audio in a safe state.
- Renderer failure notification currently flips UI state and disables Start, but there is no evidence of a complete engine-thread cancellation/join and resource teardown handshake for asynchronous renderer failure.
- **Status: SOURCE IMPLEMENTED / RUNTIME UNKNOWN.** Add explicit engine-thread completion and renderer-failure teardown tests to the first native integration suite.

### Updated gates (do not start a full build solely on this audit)

1. Replace the screen-size source with the active non-zero CAMetalLayer drawable and test portrait/landscape/resize + input transform agreement.
2. Implement a guest-owner-thread lifecycle pause/save/resume protocol; audio pause alone is insufficient.
3. Test normal return, guest ExitProcess, renderer failure and app background during startup/gameplay; prove no deadlock, orphan thread or stale input.
4. Continue the previously identified runtime provenance, importer recovery/free-space, DXT cache and 16 KiB guest-memory protection gates. These remain separate blockers.

No source implementation was changed in this phase; this is a documentation correction based on direct source inspection.


## Phase 3 — save integrity, recovery, diagnostics and texture fallback (2 December 2026)

### Android neighborhood backup is a transactional generation system, not a simple copy

Pinned Android implementation: `android/launcher/android/src/port/launcher/NeighborhoodBackup.java`, used by `android/app/src/org/sims2/port/GameActivity.java`.

Confirmed behaviors from source:
- Keeps the live Legacy neighborhood directory under the profile's Documents tree and a mirrored backup under `Backups/Neighborhoods`, plus a previous generation.
- Uses a process-wide file lock (`neighborhoods.lock`) so game and launcher backup operations cannot overlap.
- Writes a running/clean session marker. A backup refresh is held if the prior session was not clean or a neighborhood-load failure record exists.
- Builds a manifest with timestamp, file count and byte count; withdraws the old manifest before mutating the mirror; uses a pending marker so an interrupted backup cannot be mistaken for complete.
- Copies changed files through temporary files and sidecar metadata, syncs data, tracks progress/deadline, checks available space, and can resume a cleanly interrupted copy.
- Rotates the prior generation using a reverse-delta inventory so unchanged files can be shared while changed/removed files remain recoverable.
- Restore paths validate manifest and source inventory before staging/replacing the live neighborhood tree.

Android's `NeighborhoodRecovery.java` is separate: it records the exact failed profile/neighborhood and offers targeted package or whole-neighborhood recovery. It does not blindly delete the whole userdata folder.

### iOS status: no equivalent save protection found

- The inspected iOS tree has no `NeighborhoodBackup`, `NeighborhoodRecovery`, or session marker implementation, and `RootViewController.startGame` passes the Data directory directly to the engine.
- No iOS pre/post-session save-generation lock, backup manifest, recovery prompt, or failed-neighborhood record UI is wired.
- This is a genuine data-loss risk for long-session testing. The right port is a platform-neutral backup/recovery core operating on the app's Application Support/Data profile, plus a UIKit presentation layer. Do not copy Android Activity/UI classes or use a blanket userdata restore.
- Minimum before public playtesting: exclusive profile lock; clean/running marker; one verified previous neighborhood generation; atomic manifest publication; disk-space preflight; interrupted-operation recovery; explicit restore confirmation. Full reverse-delta/resumable copy can follow if needed, but should preserve the Android invariants.
- **Status: MISSING / P1 before sustained gameplay; P0 before asking users to trust valuable saves.** It is not needed to prove a first boot, but it is required before treating the port as safe for real play.

### iOS import transaction has the same interrupted-swap hole

- `performImportFromURL` creates `Game.importing`, validates it, moves existing `Game` to `Game.previous`, then moves staging to `Game` and deletes the backup.
- If the app is terminated between the two moves, the next launch does not inspect/reconcile `Game.importing` / `Game.previous`. The old import may be stranded under `Game.previous` while the launcher reports no installed game.
- ZIP import also extracts the entire archive before checking the final game root; the inspected flow has no free-space preflight, visible progress/cancel, or startup cleanup/recovery policy. Folder copy has no explicit symlink policy in this method.
- Add a deterministic startup reconciliation policy: if Game exists and verifies, keep it and clean stale staging/backup; if Game is absent but Game.previous verifies, restore it; if only staging verifies, require an explicit recovery/install policy rather than silently promoting an untrusted partial import. Add capacity estimation and progress/cancel before large copies.
- **Status: PARTIAL / P0 import reliability.** The current swap is transactional only while the process remains alive; it is not crash-recoverable.

### Texture conversion: correct priority downgrade and reuse opportunity

The previous Phase 1 note called the missing DXT cache-generation path a confirmed P0 integration dependency. That overstated the startup requirement and is corrected here.

Pinned Android sources establish:
- `TextureCache.java` wraps `android/texconv/s2texconv.cpp` / `libs2texconv.so`. It scans game DBPF TXTR/LIFO resources, converts DXT1/2/3/4/5 mip levels selectively to ETC2 or ASTC 4x4, stores a content-hash keyed `port_textures/textures.s2tc` cache, and supports progress/cancel/remove.
- `s2tc.h` defines a platform-neutral cache format and XXH64 keys; the C++ converter uses ASTC/ETC encoder dependencies already present in the upstream reference tree. This is a strong reuse candidate for iOS, not a reason to invent a new converter.
- Android renderer selects native BC/DXT formats only when the device supports the exact sampled formats. The cache accelerates missing formats. Crucially, `s2r_core.c` and `s2r_texcache.c` also have an RGBA8 decode fallback when a converted cache entry/storage is unavailable. Therefore a missing cache does not by itself prove the game cannot render; it can cost CPU time and substantially more GPU memory.
- iOS currently includes texture-cache reader source candidates but no launcher scan/conversion UI, no iOS converter build target, and no proven wiring of the converter's native cache-open/encode fallback APIs into the iOS app. The actual iOS renderer link behavior remains unverified.

Updated classification:
- **P0 correctness gate:** prove every DXT format can reach a valid renderer path on iPhone 12: native BC if supported, otherwise a working cache entry, otherwise verified RGBA8 decode. Do not require cache generation as the only route.
- **P1 performance/memory feature:** port the selective ETC2/ASTC cache pipeline by reusing upstream `s2texconv` and `s2tc.h`, then benchmark load time, memory and frame pacing on device. iPhone 12's supported formats must be queried at runtime, not assumed from marketing/spec sheets.
- Cache output must live in app Cache/Application Support, not modify imported game packages. It must be rebuildable and disposable.

### Session diagnostics: high-value, low-risk port

- Android `SessionLog.java` rotates `sims2.log` into two previous logs, records app/device/OS/ABI/session header, appends Java exceptions, and annotates previous process exit reasons including native crash, low-memory kill and ANR trace where Android exposes them. The native host appends to the same current log.
- iOS has no matching session-log manager in the app target. The shared native host logging exists, but no iOS session rotation/header, crash/termination annotation, or export/share diagnostics UI is present in the inspected files.
- Port a small platform-neutral rotating log manager and iOS crash/termination metadata capture where available; do not attempt to clone Android's ApplicationExitInfo APIs. Add a Share Diagnostics action. This is **P1 QA support**, not a first-launch blocker.

### Updated feature priority

- **P0 before first integrated engine run:** iOS import crash recovery and free-space preflight; prove DXT1/3/5 native/cache/decode fallback path; resolve 16 KiB guest-memory semantics; live drawable dimensions; engine lifecycle safe-point protocol.
- **P1 before sustained/public play:** neighborhood backup/recovery; selective ETC2/ASTC cache generation (performance/memory); session log/crash diagnostics; gamepad and missing touch settings/tools.
- **P2:** full Android-style backup generation rotation/resumable copy refinements, mods/extender management and photo-mode controls.

No implementation code changed in this phase. This is a source audit and a correction to the earlier DXT cache severity; full engine build remains held.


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


## Phase 4 — DXT fallback path verification (source-level)

Pinned upstream commit: `3bebe11e1067af564a3e43e3b943a6a8ed82413b`.

### Findings

- The upstream Direct3D format table explicitly maps DXT1, DXT2/3 and DXT4/5 to `GL_RGBA8` upload storage with `CONV_DXT1`, `CONV_DXT3`, and `CONV_DXT5` conversion. The conversion code decodes 4x4 blocks on the CPU and writes RGBA texels, including partial edge blocks. This is the non-S3TC fallback; it does not require Apple GPU BC/S3TC support.
- DXT1 uses 8-byte blocks; DXT3/5 use 16-byte blocks. DXT2 maps to DXT3 decoding and DXT4 maps to DXT5 decoding in the pinned format table.
- The native renderer path first attempts the optional S2TC ETC2/ASTC cache. If the cache is unavailable, unsupported, missing an entry, or cannot allocate compressed storage, `s2r_texcache_upload` selects `D3D_TEXCACHE_RGBA` and leaves upload to the normal RGBA decode path. Missing cache entries can also be encoded on demand when a supported compressed target is available.
- The pinned iOS renderer-object builder includes upstream `android/host/d3d9_format.c`, `android/host/d3d9_texcache.c`, and `android/render/s2r_texcache.c` in its ARM64 compile set. The full Codemagic build then passes the renderer object report into `ios_build_generated_engine.py` and force-loads the resulting `libS2Engine.a` into the app. This establishes intended source/link inclusion, not proof that the complete engine link or runtime upload has succeeded.
- The optional texture conversion cache is therefore an optimization, not a prerequisite for displaying DXT textures. It reduces upload CPU work and GPU memory; the CPU RGBA path is the compatibility baseline.

### Verification boundary

- **Source verified:** DXT1/3/5 decode implementations, DXT2/4 aliases, RGBA fallback state transitions, and source inclusion in the renderer object build script.
- **Not yet verified:** successful Codemagic full-engine link on the current branch; actual Metal/MoltenVK device format support; visual correctness for real game textures; texture load time, peak memory, frame pacing, and thermal behavior on iPhone 12.
- No claim is made that native BC texture sampling is available on iPhone 12. The implementation should rely on the RGBA fallback unless device capability checks prove otherwise.

### Next gates

1. Run the current Codemagic full-engine workflow and inspect its renderer report plus final link boundary.
2. Add a small deterministic iOS texture probe using representative DXT1, DXT3 and DXT5 blocks (including non-multiple-of-four dimensions and alpha cases), comparing GPU readback or rendered output against the upstream CPU decoder.
3. Only after correctness, benchmark cache-on/cache-off load time and memory on an iPhone 12. Do not block first playable on pre-generating the optional cache.



## Phase 5 — iOS Neighborhood session safety and backup generations

### Android source contract confirmed

- The live Legacy neighborhood path is relative to the engine data root: `Documents/EA Games/The Sims 2 Legacy/Neighborhoods`. On iOS, `void_game_main` receives the app's `Application Support/TheSims2/Data` directory as its data root, so the equivalent save path is inside that directory; the game-data import tree is separate.
- Android's `NeighborhoodBackup` acquires a process guard, inspects the previous session marker, mirrors the live save before starting the engine, and writes `running` before play. It only marks the session `clean` after a normal engine exit. A prior unclean session or neighborhood-load failure prevents refreshing the last known-good backup.
- Upstream `android/host/files.c` also writes the same `Backups/Neighborhoods.session.properties` marker when it detects neighborhood mutations. It revokes a clean marker before allowing later writes; the native file layer is therefore part of the safety contract, not just a launcher convenience.
- Android's full backup implementation is substantially more advanced than a folder copy: manifest validation, pending marker, changed-file copies, fsync, resume sidecars, timeout/low-space handling, reverse-delta previous generation, staged restore and recovery. iOS does not yet have this full parity.

### iOS implementation committed

- Added `ios/App/S2NeighborhoodBackup.h/.m` and included the implementation in `ios/App/project.yml`.
- `RootViewController.startGame` calls `prepareSessionAtDataRoot:error:` after runtime installation and before entering `void_game_main`. If the durable session marker cannot be written, the game does not start.
- Before a session, the helper inventories the existing Neighborhoods tree, rejects symlinks/non-regular files, copies it to a staging generation, compares sorted path/type/size/mtime inventories, then rotates the old current generation to `Neighborhoods.previous` and promotes the verified staging tree. Interrupted rotation recovery checks the rotating generation and then previous generation when current is absent.
- A prior `running` or invalid marker holds the existing backup rather than overwriting it. A normal engine return (exit code 0) atomically writes `clean`; nonzero exit leaves `running` so the next launch will hold the backup.
- Snapshot failures are logged and do not destroy the existing backup; inability to create the session marker is a hard launch stop.

### Verification boundary and known gaps

- **Source committed:** lifecycle wiring, atomic marker publication with fsync+rename, conservative unclean-session hold, staging copy and inventory verification, one previous generation, interrupted rotation recovery.
- **Not implemented:** Android-equivalent lock/guard, resumable/incremental copying, manifest with content hashes, low-space preflight, progress/cancel UI, neighborhood-load failure recovery record, per-neighborhood recovery UI, manual restore UI, and background clean-save/quiescence integration.
- The iOS marker integration does not yet prove that the native upstream marker code is included and correctly uses the same data-root path in the actual iOS generated engine. This must be verified in the full link and runtime log.
- No Xcode/Apple SDK compile, Codemagic run, filesystem interruption test, simulated crash test, or device save/restore test has been executed. This is **source implementation only**, not verified save protection.
- Do not advertise this as full Android backup parity or as a guarantee against all save corruption.

### Next gates

1. Run an iOS target compile and inspect the generated engine's native marker symbols/path.
2. Add deterministic filesystem tests for clean snapshot, unclean hold, corrupt marker hold, interrupted staging, interrupted rotation, failed copy and rollback.
3. Port the Android manifest/delta/resumable backup core and targeted neighborhood recovery only after the initial lifecycle integration is compiled and tested.
4. Audit the separate 4 KiB guest-page versus 16 KiB host-page protection blocker before any playable/runtime claim.


## Phase 5 correction — native save marker owns clean state

- A deeper inspection of pinned upstream `android/host/files.c` found that the engine already writes the same `Backups/Neighborhoods.session.properties` marker format (`state=running|clean`) using an fsync + rename publication.
- The native layer only publishes `clean` after its whole-save transaction succeeds with no pending writes or active shared writable mappings. Any later neighborhood mutation must first revoke `clean` back to `running`; if marker invalidation fails, the write is refused.
- The initial iOS wrapper incorrectly wrote `clean` merely because `void_game_main` returned exit code 0. That would bypass the native save tracker and could falsely certify an incomplete save.
- Corrected in commit `bc63f9a`: `finishSessionAtDataRoot:exitCode:` now reads/logs the native marker and never manufactures a clean state. Only the native save tracker can transition to `clean`; otherwise iOS leaves the session unclean so the next launch preserves the last known-good backup.
- The host source manifest is generated from upstream `host_sources()` and includes host C candidates classified `reuse` or `adapt`; `android/host/files.c` is in the host glob and is not explicitly excluded. Its actual compile/link/runtime presence still needs the full build report and symbol/path verification.
- This is a source-level correction; no Apple SDK compile or live save transaction test has run.



## Phase 6 — 4 KiB guest / 16 KiB host protection: architecture decision

### Confirmed constraints

- The guest address space uses 4 KiB Windows guest pages. Darwin iOS devices/runners can expose 16 KiB host VM pages; the current iOS patch coalesces four guest-page protection states into one host `mprotect` state.
- Lifted guest instructions currently use direct `MEM8/16/32/64/F/D` pointer dereferences through `ADDR()`. The crash handler labels/re-raises faults; it does not emulate denied guest accesses or resume an instruction. Therefore a mixed read/write/guard state inside one 16 KiB host page is not enforced by the existing hardware protection scheme.
- Merely rounding `mprotect` ranges, using `mach_vm_protect`, or changing the reservation granularity cannot restore independent 4 KiB semantics. A host page is the smallest hardware protection unit on the measured target.

### Viable approaches assessed

1. **Instrument all guest memory operations in the lifter — preferred correctness path.** Emit checked load/store helpers for every width and operation family, including scalar, stack, string/REP, SIMD, x87, bit operations, and bulk memory. Each helper validates the entire byte range and access direction against guest-page metadata, including cross-page and unaligned accesses. Keep a fast path for contiguous pages with compatible permissions, but only after correctness tests. This is invasive and performance-sensitive; it must be implemented in the pinned lifter and all special emitters, not just generic scalar `_fmt_read/_fmt_write`.
2. **Software fault emulation in a Mach exception/signal path — not selected.** Correct restart semantics require decoding ARM64 host faults back to the guest instruction, identifying load/store direction and width, handling multi-access instructions, synchronizing threads, and safely resuming. The current crash-only handler is not a foundation for this without a dedicated exception architecture and extensive concurrency proof.
3. **Require 4 KiB host-page devices — rejected as a general solution.** The target hardware/software matrix cannot be assumed to expose 4 KiB pages; iPhone 12 compatibility cannot rely on an unverified page-size exception.

### Decision and next engineering gate

- Do not attempt a partial macro-only patch. First produce a machine-checkable inventory of every generated memory access family from the pinned lifter and SSE extension, then build a small checked-access prototype covering scalar, cross-page, SIMD-width, x87-width and REP/bulk operations.
- Acceptance tests must prove read-only, no-access, guard, unaligned, cross-4-KiB-boundary, and mixed-permission behavior on a 16 KiB host. Include concurrent guest threads and a benchmark against the uninstrumented build.
- Until those tests pass, guest memory protection is a **P0 runtime blocker**. No gameplay or save-integrity claim is justified by successful compilation alone.
- No memory-access implementation change was made in this phase; the decision intentionally avoids an unsafe incomplete fix.



## Phase 7 — guest memory access emitter inventory

A detailed source-level inventory of the pinned main Legacy lifting pipeline is now in `GUEST_MEMORY_ACCESS_AUDIT.md`. It distinguishes the actual `lift_sims2.py → liftlib.CheckedLifter → pcrecomp lift32.Lifter + project sse_ext` path from the separate DOS/CPU translator. It identifies all direct access families and bypasses: scalar/MEM macros, stack/control-flow, MMX, REP MOVS/STOS/LODS, CMPS/SCAS, SSE/SSE2 vectors, x87 80-bit/environment, raw `memmove/memset/memcpy`, and project-specific overrides.

Important precision: the upstream VM already tracks 4 KiB guest metadata and dynamically queries host page size. Its 16 KiB host protection fallback intentionally unions sibling permissions; this is an exact-protection limitation, not evidence that every access crashes. No iPhone 12 measurement has been performed. A generic MEM macro rewrite is insufficient, so no partial patch was applied.
