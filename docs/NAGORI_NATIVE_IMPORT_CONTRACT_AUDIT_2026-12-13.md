# Nagori Native Import / Runtime File Access Audit

**Audit date:** 13 December 2026  
**Repository:** `NoMood2542/Ts2-ios-port`  
**Target app:** Nagori 4.9.5 (user-reported)

## Executive result

**The current HTML ZIP picker is not a verified Nagori file-import path.** The current port page calls a browser `<input type="file">` after an asynchronous startup sequence. The latest code deliberately exposes the input for a direct user tap, but the user reports that tapping it inside Nagori does nothing. No documented Nagori native document-picker bridge has been found.

Do not ship another package that depends on this picker until a native import route is demonstrated on-device.

## Evidence from this repository

1. `nagori/index.html` exposes an HTML file input and calls `chooseArchive()` from the runtime's `fileIndex()` fallback.
2. `fileIndex()` first checks `nagori-files.json`, then `/disc-files/index.txt`, and only then falls back to the HTML file input.
3. The port's controller loop polls `bridge://h/vsync` and forwards controller buttons to the game engine. It has no picker-visible state, no controller focus/navigation for the HTML input, and no known native document-picker request.
4. The port's `send()` bridge posts messages to `window.webkit.messageHandlers.xbox`, but the current port source only uses this for its existing line/save notifications. No verified file-picker message type exists.
5. `nagori/port.windows.template.json` declares a `pc-folder` data root and required Sims 2 files. This is a manifest declaration, not proof that Nagori accepts a separate post-install game-folder attachment.

## Evidence from the Serious Sam reference audit

The reference package audit found a different, more complete runtime data path:

- `nagori-files.json` or `/disc-files/index.txt` supplies the game-file inventory.
- The launcher registers an Emscripten WasmFS JSImpl backend.
- Six synchronous filesystem operations are exposed: `allocFile`, `freeFile`, `read`, `write`, `getSize`, and `setSize`.
- The worker reads `/disc-files/<path>` through HTTP Range requests, with a block cache.

This is evidence of a host filesystem interface used by that reference launcher. It does **not** prove that arbitrary third-party packages can invoke a native picker, nor that Nagori exposes a public SDK for mounting an independently imported ZIP. The uploaded reference archive was also incomplete, and its live import/mount behavior was not verified on-device.

## Public Nagori documentation checked

Nagori's public PC-game pages state that PC games require a Nagori-specific build delivered as a single file; a normal Windows installation does not run as-is. The public Add Games guide documents native Files-picker import for supported PS1, GBA, and GameCube formats. It does not document a third-party PC-port SDK, a WebKit file-input bridge, or a way to attach an external PC game ZIP after a port is installed.

Sources:
- https://nagori.games/games/serious-sam/
- https://nagori.games/games/unreal-tournament-2004/
- https://nagori.games/guides/how-to-add-games/

## Decision

1. **Do not map controller A to a synthetic `input.click()` as the proposed fix.** A controller event polled asynchronously is not a trusted iOS user activation, and it cannot create a native picker API that the host does not expose.
2. **Do not claim `pc-folder` is a working external mount path yet.** It is only a manifest field in our package template.
3. Keep the `/disc-files/` + WasmFS adapter as the leading integration target, but verify the host contract before wiring it into the Sims 2 runtime.
4. Treat the current HTML picker path as **FAIL on the user's Nagori session**.
5. Treat native file-picker bridge availability, external-folder mounting, and post-install ZIP attachment as **UNVERIFIED**.
6. The next gate is to obtain or inspect a complete known-working Nagori PC-port package and its launcher/bridge source, then compare its manifest and runtime protocol with our package. If the native host contract cannot be obtained, the viable route is a Nagori-specific self-contained build, not an HTML page that expects to browse arbitrary files at runtime.

## Current status

| Item | Status |
|---|---|
| Nagori 4.9.5 installed | User-reported |
| Current Sims 2 HTML picker tap | **FAIL** |
| Controller-to-HTML-picker navigation | **NOT IMPLEMENTED** |
| Native document-picker message/API | **UNVERIFIED / NOT FOUND** |
| Serious Sam `/disc-files/` + WasmFS design | **PARTIALLY REVERSE-ENGINEERED** |
| Arbitrary external ZIP mount after port install | **UNVERIFIED** |
| Sims 2 gameplay through this Nagori package | **NOT VERIFIED** |
