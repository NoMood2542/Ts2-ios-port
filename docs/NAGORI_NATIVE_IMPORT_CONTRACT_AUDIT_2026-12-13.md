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


## 13 December 2026 — decisive public-import clarification

The official Nagori PC-port pages were re-checked after the user's manual re-zip attempt still produced “no game file found in archive.” They state explicitly:

- Serious Sam requires a game-specific Nagori build delivered as a single file; the Windows installation does not start in Nagori.
- The supported user flow is to copy that Nagori build file into Files, add it as a game, and play it without unpacking.
- Unreal Tournament 2004 documents the same single-file, game-specific build requirement and explicitly says a user's own Windows install cannot be added.
- The generic “Add Games” ZIP/RAR instructions describe supported console game files (PS1, GBA, GameCube), not arbitrary PC-folder archives or third-party PC-port bundles.

Sources checked 13 Dec 2026:
- https://nagori.games/games/serious-sam/ (sections “What you need”, “How to play”, FAQ)
- https://nagori.games/games/unreal-tournament-2004/ (same)
- https://nagori.games/guides/how-to-add-games/ (archive and supported-file guidance)

### Consequence for Sims 2

A ZIP containing only an extracted Sims2/ directory is not a Nagori PC build. Renaming it .port.zip, setting ZIP STORE, or moving the folder to the archive root cannot turn the Windows Legacy Collection into a Nagori-compatible executable. It lacks the game-specific engine/runtime integration and the complete single-file package expected by Nagori's documented PC-port path.

The repository's current nagori-port-package-fast.yml output must therefore be described accurately: it packages an engine/loader artifact plus a placeholder Sims2/Base/TSData/Control/control0.dat marker; it explicitly contains no real Sims 2 game data and reports nagori_launch_verified: false. Its schema assertions validate our own assumptions, not Nagori's acceptance contract. Do not use that artifact as a supposed playable release.

The current pc-folder manifest and /disc-files/ + WasmFS design remain reverse-engineering hypotheses based on one reference package, not a documented public third-party SDK. The ZIP-0 diagnostic package proved only that Nagori can launch the tested HTML/WebAssembly-capable diagnostic page; it did not prove a general PC-port installer or Sims 2 data import.

### Required next engineering gates (reordered)

1. Obtain a complete, known-working Nagori PC-port file and verify its exact file bytes, archive layout, and device launch. The earlier Serious Sam reference upload in this repository is truncated and is not sufficient for full-package validation.
2. Establish the actual accepted custom-port delivery/import mechanism (official SDK, developer-provided package format, or reproducible reference implementation). Do not infer it from the generic console ZIP importer.
3. Complete and validate the Sims 2 game-specific engine build for the Nagori WebKit/WASM runtime, including graphics, filesystem, input, audio, lifecycle and saves. A Windows executable plus a marker file is insufficient.
4. Only after gates 1–3 pass, assemble one self-contained Nagori build file with the user's legally owned game data included or attached through a proven host mechanism, then test import and boot on-device.

**Status:** manual folder re-zip — confirmed ineffective by user report; generic PC-folder import contract — unverified; current engine/loader artifact — not a verified playable Nagori build; Sims 2 gameplay in Nagori — not achieved.
