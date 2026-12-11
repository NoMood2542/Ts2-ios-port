# Nagori 4.9.4 — PC-Port Compatibility Gate

**Target app:** Nagori 4.9.4 (user-confirmed).  
**Last updated:** 11 December 2026.  
**Current probe result:** DEVICE SCREENSHOT EVIDENCE — the ZIP-0 diagnostic package is shown executing in Nagori's iOS WebKit runtime. The visible diagnostic results include User agent/runtime PASS, Cross-origin isolation PASS (`crossOriginIsolated=true`), and SharedArrayBuffer PASS badge. This is a host-runtime diagnostic only; no game engine is executed. See [on-device screenshot evidence](NAGORI_494_SCREENSHOT_EVIDENCE_2026-12-11.md).

## 1. Official PC-port pathway

Nagori publicly documents PC ports for Serious Sam: The First/Second Encounter and Unreal Tournament 2004:

- [Nagori PC games catalogue](https://nagori.games/games/)
- [Serious Sam port requirements](https://nagori.games/games/serious-sam/)
- [UT2004 port requirements](https://nagori.games/games/unreal-tournament-2004/)
- [Nagori support / PC games community](https://nagori.games/support/)

The guides describe game-specific Nagori builds supplied as one file; the normal Windows installation does not run in Nagori. This confirms that Nagori has a PC-port pathway, but the public guides do not provide a complete third-party SDK or stable public host ABI.

## 2. Reference package inspected

The user supplied a Serious Sam reference package. Its detailed byte-level findings are in [NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md](NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md).

The readable manifest declares format 1, origin `pc`, runtime `web`, module `index.html`, data kind `pc-folder`, data root `SeriousSamTFE`, and required marker `Levels/Intro.wld`.

The archive contains an HTML canvas launcher, Emscripten JavaScript runtime, a 4,593,867-byte WASM engine, custom WasmFS/Nagori file bridge, and AudioWorklet processor. Source inspection found hooks using `webkit.messageHandlers.xbox.postMessage`, `bridge://h/vsync`, `/disc-files/index.txt` or `nagori-files.json`, HTTP Range reads, six WasmFS JSImpl operations, gamepad/gyro/swipe input, pause and audio.

Node.js v22.16.0 structurally validated the WASM module: 385 imports (384 functions plus one shared memory) and 67 exports (66 functions plus one table). This was structural validation, not a complete game launch.

### Archive integrity caveat

The uploaded outer archive was truncated inside `SeriousSamTFE/1_00c.gro` by 35,798,824 bytes. Its central directory/end record was absent, so the complete outer archive and all game assets could not be validated. Six root runtime files passed their individual CRC checks, and four complete embedded .gro ZIPs passed their own ZIP integrity checks. The incomplete `1_00c.gro` remains unverified.

The package inspection is source-level evidence from one reference build. It does not establish that these hooks are a public third-party API or that a separate game-folder import flow is supported.

## 3. Gate N1 — minimal ZIP-0 probe

### Device result

**SCREENSHOT-EVIDENCED PASS.** Three original screenshots were inspected by Gemini and the user's structured extraction was supplied in this conversation. The package appears on the Nagori shelf (IMG_2815.PNG), its Play action menu is shown (IMG_2816.PNG), and the launched diagnostic HTML page is visible in the iOS WebKit runtime via `http://127.0.0.1:47380/port/index.html` (IMG_2817.PNG).

The visible diagnostic cards report:
- User agent / runtime: PASS.
- Cross-origin isolation: PASS, with `crossOriginIsolated=true`.
- SharedArrayBuffer: PASS badge visible; supporting detail line is cropped.

The page explicitly says it checks web-port facilities used by the supplied Serious Sam reference package and **does not execute a game engine or modify game data**.

The earlier compressed probe was rejected with Nagori's message requiring `zip -0`. The seven-entry replacement used ZIP STORE (method 0) for all entries, passed local CRC verification, and is the package subsequently shown executing in IMG_2817.PNG. This supports ZIP-0 acceptance for the tested package path, not every archive format edge case.

The Gemini-produced JSON was reported as successfully parsed with Python `json.load()`. This repository update records the user's supplied extraction; the PNG bytes were not independently re-downloaded and visually checked in this audit session.

### Gate N1 status

| Check | Status |
|---|---|
| Nagori rejects the initial compressed probe | CONFIRMED on device; explicit rejection message |
| ZIP-0 replacement package | PASS; all 7 entries STORE, CRC verified |
| ZIP-0 diagnostic page launched in Nagori 4.9.4 | PASS; shown in IMG_2817.PNG |
| User-agent / runtime check | PASS; visible diagnostic card |
| Cross-origin isolation | PASS; visible card and `crossOriginIsolated=true` |
| SharedArrayBuffer | PASS badge visible; supporting detail cropped |
| Remaining capability checks | UNKNOWN; not visible in captured viewport |
| Serious Sam reference package complete integrity | INCOMPLETE — source upload truncated |
| Serious Sam reference game launch on device | NOT CONFIRMED by this probe |
| Public third-party PC-port SDK / build process | UNKNOWN |
| Separate post-install game-folder import | NOT DEMONSTRATED |
| Sims 2 engine integration / gameplay | NOT BUILT / NOT DEMONSTRATED |

## 4. Next engineering gate — Gate N2

1. Capture or export the remainder of the diagnostic report below the SharedArrayBuffer card. Record each test's raw value and status independently.
2. Exercise WebAssembly compile/instantiate/execute, Web Workers, Atomics, WebGL2, OffscreenCanvas, AudioWorklet, persistent filesystem read/write, and native bridge messaging.
3. Test runtime external game-folder import and save persistence separately; the current screenshots do not demonstrate either.
4. Obtain a complete, untruncated copy of the Serious Sam reference package, verify all entries, and test its actual game launch on Nagori 4.9.4.
5. Establish whether the observed Web/Emscripten/WasmFS hooks are available to third-party builds; obtain the official SDK/build process if necessary.
6. Build a minimal non-game engine integration against confirmed interfaces before integrating Sims 2.
7. Only then connect the Sims 2 Legacy-derived engine to the verified filesystem, graphics, input, audio, lifecycle and persistence contract.

## 5. Sims 2 implementation constraints

- Do not copy the Serious Sam engine; reuse only verified host-integration patterns.
- Keep original Sims 2 game data and copyrighted executables out of this public repository.
- Separate post-install game-folder import is a user requirement, but this reference package does not demonstrate it. Do not claim it works until tested on device.
- R10 remains a separate three-memory guest-memory module. The Serious Sam reference engine imports one shared memory; R10 is not a drop-in runtime.
- The full Sims 2 Legacy-derived WASM engine, host integration and gameplay in Nagori have not been demonstrated.

**Current conclusion:** Nagori 4.9.4 has accepted/passed the ZIP-0 diagnostic probe according to the user's device report. This advances package-format/runtime-probe testing. It does not yet prove the Serious Sam reference game launches, establish a public third-party port SDK, or demonstrate Sims 2 gameplay.
