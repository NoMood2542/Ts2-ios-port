# Nagori 4.9.4 — Serious Sam Reference Package Audit

**Audit date:** 11 December 2026  
**Target runtime:** Nagori 4.9.4 (user-confirmed)  
**Input:** user-uploaded `serioussam-tfe-pc.port.zip`  
**Purpose:** inspect the reference PC port's package layout and host/runtime integration for the Sims 2 Nagori port.

## 1. Evidence and integrity summary

The uploaded file was inspected as a byte stream. Its size is **247,463,936 bytes** and its SHA-256 is:

`ba883f88f451d50f4cdee7f18d858fa7439f5d4fc0e9b2afba7a005c87ac382e`

The file begins with ZIP local-file headers (PK\x03\x04). The outer package is **not complete in this upload**: sequential entry parsing reaches `SeriousSamTFE/1_00c.gro`, whose header declares 201,152,043 bytes, but only 165,353,219 bytes remain. The file is short by **35,798,824 bytes**. Its outer central directory/end record is therefore not present in this upload, and a full outer-archive CRC check cannot pass.

This corrects any earlier conversational description of this exact upload as a complete, valid ZIP with a fully verified entry count. That earlier full-archive claim is not reproducible from the attached snapshot and must not be used as evidence.

The following root-level runtime files are complete and their ZIP-header CRC-32 values match their contents:

| File | Bytes | CRC-32 |
|---|---:|---|
| index.html | 62,362 | PASS |
| ufront-audio.js | 4,468 | PASS |
| ssam-tfe.wasm | 4,593,867 | PASS |
| ssam-tfe.js | 219,306 | PASS |
| ufront-glue.js | 66,448 | PASS |
| port.json | 1,041 | PASS |

The four complete embedded .gro ZIP streams inspected independently passed Python ZipFile.testzip():

| Embedded data file | ZIP entries | Uncompressed bytes |
|---|---:|---:|
| 1_00_music.gro | 74 | 71,816,218 |
| 1_00_ExtraTools.gro | 78 | 2,053,818 |
| 1_04_patch.gro | 3 | 25,290 |
| 1_00c_Logo.gro | 3 | 262,240 |

The incomplete 1_00c.gro was not validated. The required marker declared in port.json, Levels/Intro.wld, was not found in the four complete embedded archives; its presence may be in the truncated data and remains unverified.

**Handling:** the 247 MB reference archive and its game data are not copied into this public repository. This report records structural observations and hashes only.

## 2. Package layout directly observed

The beginning of the outer package contains these entries:

- index.html — HTML launcher and canvas.
- ufront-audio.js — AudioWorklet processor.
- ssam-tfe.wasm — compiled game engine.
- ssam-tfe.js — Emscripten JavaScript runtime/glue.
- ufront-glue.js — custom WasmFS / Nagori file bridge.
- port.json — port metadata and configuration.
- ini/PersistentSymbols.ini and ini/pad.ctl — configuration files.
- SeriousSamTFE/ — declared game-data root, with .gro archives and loose texture files.

The package therefore provides concrete evidence of a web/Emscripten PC-port implementation. It is not a Windows executable simply wrapped in a ZIP. The actual game engine payload is WebAssembly.

The outer package is locally stored entries with nested ZIP-based .gro game-data archives. Because this upload is cut off before the outer directory/end record, the precise complete outer archive structure and final entry count remain unverified.

## 3. port.json fields observed

The manifest contains:

| Field | Value |
|---|---|
| format | 1 |
| id | serioussam-tfe-pc |
| title | Serious Sam: The First Encounter |
| origin | pc |
| runtime | web |
| module | index.html |
| data kind | pc-folder |
| data root | SeriousSamTFE |
| required marker | Levels/Intro.wld |
| aspect | 16:9 |
| gyro | true |
| pointer | true |

The environment values include SS_FPS=30, SS_ASPECT=16:9, SS_WEBGL=1, SS_CACHE_MB=128, and gyro/sensitivity/swipe settings. The manifest lists SaveGame, Players, Controls, Scripts and Data as save-related directories.

This is the schema used by this reference package. It is not proof that every field is part of a public third-party Nagori SDK or that arbitrary user-created packages are accepted.

## 4. WebAssembly engine inspection

The extracted ssam-tfe.wasm is **4,593,867 bytes**, SHA-256:

`384618d74461d7f2d767179f7efe25214863cdea23963c4108ddf2477398fc5a`

Node.js v22.16.0 successfully constructed a WebAssembly.Module from it. Structural inspection returned:

- 385 imports: 384 functions and one memory.
- All imports use the module name "a"; the function names are minified.
- 67 exports: 66 functions and one table.
- The imported memory is shared, with a minimum of 4,096 WebAssembly pages and maximum of 16,384 pages (256 MiB to 1 GiB at 64 KiB/page).

This is **module validation and metadata inspection only**. The engine was not instantiated with the full Emscripten import environment and the game was not run in Node.js, Nagori, or iOS.

## 5. Launcher and Nagori-facing bridge observed

### HTML / WebKit bridge

The launcher creates a canvas with id `canvas` and loads ufront-glue.js. It posts application messages through:

`webkit.messageHandlers.xbox.postMessage(...)`

The launcher also polls:

`bridge://h/vsync`

using POST requests. Its comments and parser describe responses carrying a tick, 14 gamepad values, and optional gyro and swipe deltas. The manifest enables gyro and pointer input for this port.

These are concrete host hooks in the supplied reference page. They are not independently verified against a live Nagori 4.9.4 session in this audit.

### WasmFS game-file bridge

The page loads either:

- `nagori-files.json`, a format-1 manifest for chunk-compressed files; or
- `/disc-files/index.txt`, whose lines contain a game-relative path, a tab, and file size.

The page creates a WasmFS JSImpl backend and registers it with the Emscripten module. The glue exposes six synchronous file operations to that backend: allocFile, freeFile, read, write, getSize and setSize.

The worker-side glue reads file data from `/disc-files/<path>` using HTTP Range requests. It requests 256 KiB blocks by default, uses an LRU cache, accepts HTTP 206 partial responses, and has a fallback path for HTTP 200 full-file responses. The optional compressed-package manifest describes raw-deflate chunks and their stored paths/lengths.

When an existing game file is modified, the bridge makes a worker-memory copy; files created by the engine are handled in WasmFS memory directories. This source code demonstrates the design of the bridge. It does not prove how Nagori persists those files outside the port process.

### Audio and lifecycle

ufront-audio.js registers an AudioWorklet processor named `ufront-audio`. Its comments and implementation show an Int16 interleaved audio ring buffer in shared WebAssembly memory, with atomic read/write counters and resampling to the Web Audio output rate.

The page defines a pause hook that updates shared pause state, neutralizes gamepad input, asks the engine worker to store pending writes, pauses worker timers/animation-frame callbacks, and suspends AudioContexts. These are source-level observations, not a live lifecycle test.

## 6. What this establishes for the Sims 2 port

**Established by this archive inspection:**

1. A real reference PC port uses an HTML launcher plus an Emscripten JavaScript runtime and a WebAssembly engine.
2. It requires more than a WASM binary: the generated JS glue, custom worker/file bridge, audio processor, manifest, and game-data layout are all part of the implementation.
3. The file bridge is designed around Nagori's `/disc-files/` server interface, WasmFS JSImpl, range reads, and a custom shared-worker message path.
4. The package declares a PC-folder root and required marker, and carries game data inside the package as .gro archives and loose files.

**Not established:**

- That an arbitrary HTML/JS/WASM ZIP can be imported or launched by Nagori.
- That this observed manifest and bridge are a public third-party SDK/API.
- That a separately imported game folder can be attached to an engine-only port after installation. The observed reference package contains game data inside the package and reads it through the host's /disc-files interface.
- That the incomplete upload contains every game asset or passes full outer-package validation.
- That the sample was launched or tested on Nagori 4.9.4 during this audit.
- That the Sims 2 engine can use this host bridge without changes.

## 7. Consequences for the Sims 2 implementation

Do not copy the Serious Sam engine. Reuse its architectural pattern only after its interfaces are independently validated:

1. Generate a Sims 2 Legacy-derived WebAssembly engine with the required Emscripten runtime/glue.
2. Implement the host filesystem contract, including the six WasmFS JSImpl operations and the Nagori range-read transport.
3. Implement input, audio, pause/resume, lifecycle and save behavior against the actual Nagori host contract.
4. Decide how the Sims 2 game folder is supplied. Keep original game data out of this public repository; support user-imported data only through a flow verified on Nagori 4.9.4.
5. Test a minimal non-game engine package on the device before integrating the full Sims 2 engine.
6. Keep the current R10 guest-memory module separate until its memory model and accessors are reconciled with the actual engine build. This reference engine imports one shared memory; R10 is a separate three-memory design and is not a drop-in engine runtime.

## 8. Next gate

**Gate N1 — complete reference package and on-device launch validation**

- Obtain a complete, untruncated copy of the reference .port.zip and verify its full outer archive, final entry count, and all file CRCs.
- Verify that Nagori 4.9.4 imports and launches this exact reference file on the iPhone.
- Capture the runtime's visible launch result and, where available, record the app's stored file path and game-data delivery mechanism.
- Only then build a minimal Sims 2-specific host shell against the proven interface.

**Current status:** reference architecture partially reverse-engineered from source files in the uploaded archive; package integrity incomplete; live Nagori launch unverified; Sims 2 engine integration not started by this audit.

## Addendum — Nagori 4.9.4 ZIP-0 probe result (11 December 2026)

After this archive audit, the first custom diagnostic package was rejected by Nagori because its ZIP entries were compressed. The package was rebuilt with ZIP STORE (compression method 0) for all seven entries. The rebuilt file passed local CRC verification; size 10,580 bytes; SHA-256 `900b8fb24429ee1d60e6b8f44e914627100393bba2ab146de52006f524af1b8f`.

The user reports that this corrected probe passed inside Nagori 4.9.4. No screenshot or per-capability output accompanied the report, so record this as a user-reported device pass, not an independently verified pass for every individual capability. It does not prove the Serious Sam reference game launches or that Sims 2 runs.

